"""
Regression unit tests for build execution and configuration bugfixes.
"""
# pylint: disable=protected-access

import os
import pathlib
import subprocess
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import oebuild.const as oebuild_const
import oebuild.util as oebuild_util
from oebuild.app.main import QuickBuild
from oebuild.app.plugins.bitbake.in_container import InContainer
from oebuild.app.plugins.bitbake.in_host import InHost
from oebuild.app.plugins.deploy.com_target import ComTarget
from oebuild.app.plugins.generate.generate import Generate
from oebuild.docker_proxy import DockerProxy
from oebuild.local_conf import LocalConf
from oebuild.parse_param import ParseCompileParam
from oebuild.parse_template import (
    ParseTemplate,
    PlatformTemplate,
    get_docker_volumns,
)
from oebuild.struct import CompileParam, DockerParam


def _make_compile_param(**overrides):
    defaults = {
        'build_in': oebuild_const.BUILD_IN_DOCKER,
        'machine': 'qemu-aarch64',
        'toolchain_type': 'EXTERNAL_TOOLCHAIN_aarch64',
        'no_layer': True,
        'repos': None,
        'layers': None,
        'local_conf': '',
        'docker_param': DockerParam(
            image='test:latest',
            parameters='-itd --network host',
            volumns=['/dev/net/tun:/dev/net/tun'],
            command='bash',
        ),
        'sstate_mirrors': None,
        'sstate_dir': None,
        'tmp_dir': None,
        'cache_src_dir': None,
        'toolchain_dir': None,
        'llvm_toolchain_dir': None,
        'nativesdk_dir': None,
        'bitbake_cmds': None,
    }
    defaults.update(overrides)
    return CompileParam(**defaults)


class InContainerExecTest(unittest.TestCase):
    """Tests for real exit codes, bashrc restoration, and UTF-8 streaming."""

    def _make_in_container(self, stream_chunks, exit_code):
        configure = MagicMock()
        configure.source_dir.return_value = '/tmp/src'
        with patch(
            'oebuild.app.plugins.bitbake.in_container.DockerProxy'
        ) as proxy_cls:
            client = proxy_cls.return_value
            container = MagicMock()
            container.id = 'cid-123456'
            container.short_id = 'cid123'
            client.get_container.return_value = container
            client.container_exec_stream.return_value = (
                iter(stream_chunks),
                lambda: exit_code,
            )
            ic = InContainer(configure)
        ic.container_id = 'cid123'
        ic.bashrc = MagicMock()
        ic.bashrc.get_bashrc_content.return_value = '# base\n'
        ic.bashrc.add_bashrc.side_effect = (
            lambda content, line: content + line + '\n'
        )
        return ic

    def test_stderr_warning_with_zero_exit_succeeds_and_restores_bashrc(self):
        """Zero exit with stderr warning should succeed and restore bashrc."""
        ic = self._make_in_container(
            [(b'ok line\n', None), (None, b'WARNING: minor notice\n')],
            exit_code=0,
        )
        with patch.object(ic, 'init_bash'), patch.object(
            ic, 'init_bitbake'
        ), patch.object(ic, 'add_bblayers'), patch.object(
            ic, 'replace_local_conf'
        ):
            ic.exec_compile(_make_compile_param(), command='bitbake busybox')
        ic.bashrc.restore_bashrc.assert_called_once()

    def test_stdout_only_failure_exits_nonzero_and_restores_bashrc(self):
        """Non-zero exit with stdout-only error should exit non-zero."""
        ic = self._make_in_container(
            [(b'ERROR: Nothing PROVIDES foo\n', None)],
            exit_code=2,
        )
        with patch.object(ic, 'init_bash'), patch.object(
            ic, 'init_bitbake'
        ), patch.object(ic, 'add_bblayers'), patch.object(
            ic, 'replace_local_conf'
        ):
            with self.assertRaises(SystemExit) as ctx:
                ic.exec_compile(_make_compile_param(), command='bitbake foo')
        self.assertEqual(ctx.exception.code, 2)
        ic.bashrc.restore_bashrc.assert_called_once()

    def test_split_multibyte_utf8_stream_does_not_crash(self):
        """Split multibyte UTF-8 chunks should decode without crashing."""
        encoded = '构建完成\n'.encode()
        chunks = [(encoded[:4], None), (encoded[4:], None)]
        ic = self._make_in_container(chunks, exit_code=0)
        logged = []
        with patch(
            'oebuild.app.plugins.bitbake.in_container.logger.info',
            side_effect=logged.append,
        ):
            rc = ic._run_streamed_command(
                container=MagicMock(),
                command='bash .bashrc',
                user='openeuler',
                work_space='/home/openeuler',
            )
        self.assertEqual(rc, 0)
        self.assertEqual(logged, ['构建完成'])

    def test_init_bitbake_failure_exits_nonzero_and_restores_bashrc(self):
        """Init bitbake failure should restore bashrc and exit non-zero."""
        ic = self._make_in_container([], exit_code=0)
        with patch.object(ic, 'init_bash'), patch.object(
            ic, 'init_bitbake', side_effect=ValueError('boom')
        ):
            with self.assertRaises(SystemExit) as ctx:
                ic.exec_compile(_make_compile_param(), command='bitbake foo')
        self.assertEqual(ctx.exception.code, 1)
        ic.bashrc.restore_bashrc.assert_called_once()

    def test_docker_proxy_container_exec_stream_inspects_exit_code(self):
        """Streamed container exec should poll exec_inspect for exit code."""
        proxy = object.__new__(DockerProxy)
        proxy._docker = MagicMock()
        proxy._docker.api.exec_create.return_value = {'Id': 'exec-1'}
        proxy._docker.api.exec_start.return_value = iter([(b'hi\n', None)])
        proxy._docker.api.exec_inspect.side_effect = [
            {'Running': True, 'ExitCode': None},
            {'Running': False, 'ExitCode': 3},
        ]
        container = MagicMock()
        container.id = 'cid-1'
        with patch('oebuild.docker_proxy.time.sleep'):
            stream, get_rc = proxy.container_exec_stream(
                container, 'echo hi', user='openeuler', params={'demux': True}
            )
            self.assertEqual(list(stream), [(b'hi\n', None)])
            self.assertEqual(get_rc(), 3)

    def test_create_container_logs_stderr_on_failure(self):
        """Failed create_container should log stderr and propagate exit code."""
        proxy = object.__new__(DockerProxy)
        failed = subprocess.CompletedProcess(
            args='docker run', returncode=125, stdout='', stderr='mount err\n'
        )
        with patch(
            'oebuild.docker_proxy.subprocess.run', return_value=failed
        ), patch('oebuild.docker_proxy.logger.error') as err_log:
            with self.assertRaises(SystemExit) as ctx:
                proxy.create_container('img:1', '-itd', [], 'bash')
        self.assertEqual(ctx.exception.code, 125)
        err_log.assert_called_once_with('mount err')


class DockerUidGidCheckTest(unittest.TestCase):
    """Tests for int vs str UID/GID comparison in DockerProxy and ComTarget."""

    def test_docker_proxy_skips_usermod_when_ugid_matches(self):
        """DockerProxy should skip usermod/groupmod when UID/GID match."""
        proxy = object.__new__(DockerProxy)
        uid, gid = os.getuid(), os.getgid()
        res = MagicMock()
        res.exit_code = 0
        res.output = f'uid={uid}(openeuler) gid={gid}(openeuler)\n'.encode()
        with patch.object(
            proxy, 'container_exec_command', return_value=res
        ), patch.object(proxy, 'change_container_uid') as ch_uid, patch.object(
            proxy, 'change_container_gid'
        ) as ch_gid:
            proxy.check_change_ugid(MagicMock(), 'openeuler')
        ch_uid.assert_not_called()
        ch_gid.assert_not_called()

    def test_docker_proxy_updates_ugid_when_different(self):
        """DockerProxy should invoke usermod/groupmod when UID/GID differ."""
        proxy = object.__new__(DockerProxy)
        uid, gid = os.getuid() + 1, os.getgid() + 1
        res = MagicMock()
        res.exit_code = 0
        res.output = f'uid={uid}(openeuler) gid={gid}(openeuler)\n'.encode()
        with patch.object(
            proxy, 'container_exec_command', return_value=res
        ), patch.object(proxy, 'change_container_uid') as ch_uid, patch.object(
            proxy, 'change_container_gid'
        ) as ch_gid:
            proxy.check_change_ugid(MagicMock(), 'openeuler')
        ch_uid.assert_called_once()
        ch_gid.assert_called_once()

    def test_com_target_skips_usermod_when_ugid_matches(self):
        """ComTarget should skip UID/GID updates when IDs already match."""
        target = object.__new__(ComTarget)
        target.client = MagicMock()
        target.container_id = 'cid-1'
        uid, gid = os.getuid(), os.getgid()
        res = MagicMock()
        res.exit_code = 0
        res.output = f'uid={uid}(openeuler) gid={gid}(openeuler)\n'.encode()
        target.client.container_exec_command.return_value = res
        try:
            with patch.object(
                target, '_change_container_uid'
            ) as ch_uid, patch.object(
                target, '_change_container_gid'
            ) as ch_gid:
                target._check_change_ugid(MagicMock())
            ch_uid.assert_not_called()
            ch_gid.assert_not_called()
        finally:
            target.client = None


class SstateConfigTest(unittest.TestCase):
    """Tests for Docker SSTATE_DIR mapping and HTTP SSTATE_MIRRORS."""

    def test_docker_sstate_dir_writes_container_map_path(self):
        """Docker build should write container SSTATE_DIR_MAP to local.conf."""
        with tempfile.TemporaryDirectory() as td:
            local_path = pathlib.Path(td, 'local.conf')
            local_path.write_text('MACHINE ??= "qemu"\n', encoding='utf-8')
            param = _make_compile_param(
                build_in=oebuild_const.BUILD_IN_DOCKER,
                sstate_dir='/data/host-sstate',
            )
            LocalConf(str(local_path)).update(param)
            text = local_path.read_text(encoding='utf-8')
            self.assertIn(
                f'SSTATE_DIR = "{oebuild_const.SSTATE_DIR_MAP}"', text
            )
            self.assertNotIn('/data/host-sstate', text)

    def test_host_sstate_dir_writes_host_path(self):
        """Host build should write host sstate_dir directly to local.conf."""
        with tempfile.TemporaryDirectory() as td:
            local_path = pathlib.Path(td, 'local.conf')
            local_path.write_text('MACHINE ??= "qemu"\n', encoding='utf-8')
            param = _make_compile_param(
                build_in=oebuild_const.BUILD_IN_HOST,
                sstate_dir='/data/host-sstate',
            )
            LocalConf(str(local_path)).update(param, src_dir='/tmp/src')
            text = local_path.read_text(encoding='utf-8')
            self.assertIn('SSTATE_DIR = "/data/host-sstate"', text)

    def test_http_sstate_mirrors_not_mounted_and_formatted_as_remote_uri(self):
        """Remote SSTATE_MIRRORS URL should not mount and use remote syntax."""
        url = 'https://mirrors.example.com/sstate-cache/'
        self.assertTrue(oebuild_util.is_remote_url(url))
        volumns = get_docker_volumns({'sstate_mirrors': url})
        self.assertEqual(volumns, ['/dev/net/tun:/dev/net/tun'])

        with tempfile.TemporaryDirectory() as td:
            local_path = pathlib.Path(td, 'local.conf')
            local_path.write_text('MACHINE ??= "qemu"\n', encoding='utf-8')
            param = _make_compile_param(
                build_in=oebuild_const.BUILD_IN_DOCKER,
                sstate_mirrors=url,
            )
            LocalConf(str(local_path)).update(param)
            text = local_path.read_text(encoding='utf-8')
            self.assertIn(
                'SSTATE_MIRRORS = '
                '"file://.* https://mirrors.example.com/sstate-cache/'
                'PATH;downloadfilename=PATH"',
                text,
            )

    def test_local_symlink_sstate_mirrors_treated_as_local_path(self):
        """Local symlink sstate_mirrors should be mapped as local file://."""
        with tempfile.TemporaryDirectory() as td:
            real_dir = pathlib.Path(td, 'real_sstate')
            real_dir.mkdir()
            link_dir = pathlib.Path(td, 'link_sstate')
            link_dir.symlink_to(real_dir)
            local_path = pathlib.Path(td, 'local.conf')
            local_path.write_text('MACHINE ??= "qemu"\n', encoding='utf-8')

            param = _make_compile_param(
                build_in=oebuild_const.BUILD_IN_DOCKER,
                sstate_mirrors=str(link_dir),
            )
            LocalConf(str(local_path)).update(param)
            text = local_path.read_text(encoding='utf-8')
            self.assertIn(
                f'SSTATE_MIRRORS = '
                f'"file://.* file://{oebuild_const.SSTATE_MIRRORS_MAP}/PATH"',
                text,
            )

    def test_parse_to_dict_preserves_sstate_dir(self):
        """ParseCompileParam.parse_to_dict should preserve sstate_dir."""
        param = _make_compile_param(sstate_dir='/data/sstate')
        as_dict = ParseCompileParam.parse_to_dict(param)
        self.assertEqual(as_dict.get('sstate_dir'), '/data/sstate')


class LocalConfSafetyTest(unittest.TestCase):
    """Tests for comment corruption, legacy toolchain regex, and newlines."""

    def test_empty_and_short_comments_do_not_corrupt_local_conf(self):
        """Empty and short comments should not corrupt existing config lines."""
        with tempfile.TemporaryDirectory() as td:
            local_path = pathlib.Path(td, 'local.conf')
            local_path.write_text(
                'MACHINE ??= "qemu"\n'
                'OPENEULER_NATIVESDK_SYSROOT = "/opt/buildtools"\n'
                'OPENEULER_PREBUILT_TOOLS_ENABLE = "yes"\n',
                encoding='utf-8',
            )
            param = _make_compile_param(
                local_conf=(
                    '#\n'
                    '# build\n'
                    '# OPENEULER_PREBUILT_TOOLS_ENABLE = "yes"\n'
                    'FOO = "bar"\n'
                )
            )
            LocalConf(str(local_path)).update(param)
            text = local_path.read_text(encoding='utf-8')
            self.assertIn(
                'OPENEULER_NATIVESDK_SYSROOT = "/opt/buildtools"', text
            )
            self.assertNotIn('#M#A#C#H#I#N#E#', text)
            self.assertNotIn('/opt/# buildtools', text)
            self.assertEqual(
                text.count('# OPENEULER_PREBUILT_TOOLS_ENABLE = "yes"'), 1
            )
            self.assertIn('FOO = "bar"', text)

    def test_legacy_external_toolchain_preserved_when_gcc_var_absent(self):
        """Legacy EXTERNAL_TOOLCHAIN should be kept when GCC var is absent."""
        with tempfile.TemporaryDirectory() as td:
            local_path = pathlib.Path(td, 'local.conf')
            local_path.write_text(
                'EXTERNAL_TOOLCHAIN_aarch64 = "/usr1/gcc"\n', encoding='utf-8'
            )
            param = _make_compile_param(
                build_in=oebuild_const.BUILD_IN_HOST,
                toolchain_dir='/opt/my-gcc',
            )
            LocalConf(str(local_path)).update(param, src_dir='/tmp/src')
            text = local_path.read_text(encoding='utf-8')
            self.assertIn('EXTERNAL_TOOLCHAIN_aarch64 = "/opt/my-gcc"', text)
            self.assertNotIn('EXTERNAL_TOOLCHAIN_GCC_aarch64', text)

    def test_external_toolchain_gcc_used_when_present_in_template(self):
        """EXTERNAL_TOOLCHAIN_GCC should be used when present in template."""
        with tempfile.TemporaryDirectory() as td:
            local_path = pathlib.Path(td, 'local.conf')
            local_path.write_text(
                'MACHINE ??= "qemu"\n'
                'EXTERNAL_TOOLCHAIN_GCC:aarch64 = "/usr1/gcc"\n',
                encoding='utf-8',
            )
            param = _make_compile_param(
                build_in=oebuild_const.BUILD_IN_HOST,
                toolchain_type='EXTERNAL_TOOLCHAIN:aarch64',
                toolchain_dir='/opt/my-gcc',
            )
            LocalConf(str(local_path)).update(param, src_dir='/tmp/src')
            text = local_path.read_text(encoding='utf-8')
            self.assertIn(
                'EXTERNAL_TOOLCHAIN_GCC:aarch64 = "/opt/my-gcc"', text
            )

    def test_platform_local_conf_without_trailing_newline_separated(self):
        """Platform and common local_conf should be separated by a newline."""
        with tempfile.TemporaryDirectory() as td:
            oebuild_dir = pathlib.Path(td, '.oebuild')
            oebuild_dir.mkdir()
            (oebuild_dir / 'common.yaml').write_text(
                'local_conf: |\n  COMMON_VAR = "1"\n', encoding='utf-8'
            )
            pt = ParseTemplate(yocto_dir=td)
            pt.platform_template = PlatformTemplate(
                machine='qemu-aarch64',
                toolchain_type='EXTERNAL_TOOLCHAIN_aarch64',
                repos=None,
                layers=None,
                local_conf='PLAT_VAR = "1"',
            )
            param = pt.get_default_generate_compile_conf_param()
            param.update(
                {
                    'build_in': oebuild_const.BUILD_IN_HOST,
                    'llvm_toolchain_dir': None,
                    'sstate_dir': None,
                    'no_fetch': False,
                    'no_layer': False,
                    'cache_src_dir': None,
                }
            )
            conf = pt.generate_compile_conf(param)
            self.assertIn(
                'PLAT_VAR = "1"\nCOMMON_VAR = "1"', conf['local_conf']
            )


class HostBuildPipeTest(unittest.TestCase):
    """Tests for host build and auto-build pipe deadlock and exit handling."""

    def test_bash_build_handles_large_stderr_without_deadlock(self):
        """InHost._bash_build should handle >64 KiB stderr without deadlock."""
        with tempfile.TemporaryDirectory() as td:
            script = pathlib.Path(td, 'build.sh')
            script.write_text(
                'python3 -c "import sys; '
                'sys.stderr.write(\'E\' * 131072 + \'\\n\'); '
                'sys.stdout.write(\'O\\n\')"\n',
                encoding='utf-8',
            )
            orig_cwd = os.getcwd()
            try:
                os.chdir(td)
                in_host = InHost(MagicMock())
                with patch(
                    'oebuild.app.plugins.bitbake.in_host.logger.info'
                ) as log_info:
                    in_host._bash_build()
                self.assertEqual(log_info.call_count, 2)
            finally:
                os.chdir(orig_cwd)

    def test_bash_build_propagates_nonzero_exit_code(self):
        """InHost._bash_build should exit with the child non-zero exit code."""
        with tempfile.TemporaryDirectory() as td:
            pathlib.Path(td, 'build.sh').write_text(
                'echo fail >&2\nexit 5\n', encoding='utf-8'
            )
            orig_cwd = os.getcwd()
            try:
                os.chdir(td)
                in_host = InHost(MagicMock())
                with patch('oebuild.app.plugins.bitbake.in_host.logger.info'):
                    with self.assertRaises(SystemExit) as ctx:
                        in_host._bash_build()
                self.assertEqual(ctx.exception.code, 5)
            finally:
                os.chdir(orig_cwd)

    def test_init_bitbake_exits_on_build_sh_failure(self):
        """InHost.init_bitbake should exit non-zero when build.sh fails."""
        with tempfile.TemporaryDirectory() as td:
            pathlib.Path(td, 'build.sh').write_text(
                'echo init-err >&2\nexit 7\n', encoding='utf-8'
            )
            orig_cwd = os.getcwd()
            try:
                os.chdir(td)
                in_host = InHost(MagicMock())
                with patch('oebuild.app.plugins.bitbake.in_host.logger.error'):
                    with self.assertRaises(SystemExit) as ctx:
                        in_host.init_bitbake()
                self.assertEqual(ctx.exception.code, 7)
            finally:
                os.chdir(orig_cwd)

    def test_generate_run_auto_build_handles_large_stderr_and_exit_code(self):
        """Generate._run_auto_build should stream large stderr and exit code."""
        with tempfile.TemporaryDirectory() as td:
            with patch(
                'oebuild.app.plugins.generate.generate.logger.info'
            ) as log_info:
                Generate._run_auto_build(
                    [
                        'python3',
                        '-c',
                        'import sys; sys.stderr.write("W" * 131072 + "\\n")',
                    ],
                    cwd=td,
                )
            self.assertEqual(log_info.call_count, 1)
            with self.assertRaises(SystemExit) as ctx:
                Generate._run_auto_build(
                    ['python3', '-c', 'import sys; sys.exit(4)'], cwd=td
                )
            self.assertEqual(ctx.exception.code, 4)


class QuickBuildTest(unittest.TestCase):
    """Tests for QuickBuild volume deduplication and bitbake prefix parsing."""

    def test_quickbuild_generate_deduplicates_docker_volumes(self):
        """QuickBuild.generate should skip duplicate container mount points."""
        with tempfile.TemporaryDirectory() as td:
            ws = pathlib.Path(td, 'ws')
            (ws / '.oebuild').mkdir(parents=True)
            (ws / '.oebuild' / 'config').write_text(
                'docker:\n  repo_url: demo\n  tag_map:\n    master: latest\n'
                'basic_repo:\n  yocto_meta_openeuler:\n'
                '    path: yocto-meta-openeuler\n'
                '    remote_url: https://example.com/y.git\n'
                '    branch: master\n',
                encoding='utf-8',
            )
            (ws / 'src' / 'yocto-meta-openeuler').mkdir(parents=True)
            build_dir = ws / 'build' / 'qemu-aarch64'
            compile_param = _make_compile_param(
                sstate_dir='/data/sstate',
                docker_param=DockerParam(
                    image='test:latest',
                    parameters='-itd --network host',
                    volumns=[
                        '/dev/net/tun:/dev/net/tun',
                        f'{ws}/src:{oebuild_const.CONTAINER_SRC}',
                        f'{build_dir}:'
                        f'{oebuild_const.CONTAINER_BUILD}/qemu-aarch64',
                        f'/data/sstate:{oebuild_const.SSTATE_DIR_MAP}',
                    ],
                    command='bash',
                ),
            )
            qb = QuickBuild(str(ws / 'compile.yaml'))
            qb.workdir = str(ws)
            qb.build_dir = 'qemu-aarch64'
            qb.compile_param = compile_param
            orig_cwd = os.getcwd()
            try:
                os.chdir(ws)
                qb.generate()
            finally:
                os.chdir(orig_cwd)
            targets = [
                v.split(':')[1] for v in qb.compile_param.docker_param.volumns
            ]
            self.assertEqual(len(targets), len(set(targets)))
            self.assertEqual(targets.count('/dev/net/tun'), 1)
            self.assertEqual(targets.count(oebuild_const.SSTATE_DIR_MAP), 1)

    def test_quickbuild_bitbake_preserves_recipe_names(self):
        """QuickBuild.bitbake should strip only leading bitbake command word."""
        with tempfile.TemporaryDirectory() as td:
            qb = QuickBuild(str(pathlib.Path(td, 'compile.yaml')))
            qb.build_dir = td
            qb.app = MagicMock()
            qb.compile_param = _make_compile_param(
                bitbake_cmds=[
                    'busybox',
                    'kernel',
                    'toolchain',
                    'bitbake openeuler-image -c populate_sdk',
                    'bitbake-core-image',
                ]
            )
            orig_cwd = os.getcwd()
            try:
                qb.bitbake()
            finally:
                os.chdir(orig_cwd)
            calls = [call.args[0] for call in qb.app.run.call_args_list]
            self.assertEqual(
                calls,
                [
                    ['bitbake', 'busybox'],
                    ['bitbake', 'kernel'],
                    ['bitbake', 'toolchain'],
                    ['bitbake', 'openeuler-image', '-c', 'populate_sdk'],
                    ['bitbake', 'bitbake-core-image'],
                ],
            )


if __name__ == '__main__':
    unittest.main()
