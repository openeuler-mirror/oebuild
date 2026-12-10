"""
Copyright (c) 2023 openEuler Embedded
oebuild is licensed under Mulan PSL v2.
You can use this software according to the terms and conditions of the Mulan PSL v2.
You may obtain a copy of Mulan PSL v2 at:
         http://license.coscl.org.cn/MulanPSL2
THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND,
EITHER EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO NON-INFRINGEMENT,
MERCHANTABILITY OR FIT FOR A PARTICULAR PURPOSE.
See the Mulan PSL v2 for more details.
"""

import os
import subprocess
import pty
import sys

from oebuild.configure import Configure
from oebuild.parse_param import CompileParam
from oebuild.m_log import logger
from oebuild.app.plugins.bitbake.base_build import BaseBuild
from oebuild.bashrc import Bashrc
import oebuild.util as oebuild_util
import oebuild.const as oebuild_const


class InHost(BaseBuild):
    """
    bitbake command execute in host
    """

    def __init__(self, configure: Configure):
        self.configure = configure
        self.container_id = None
        self.bashrc = Bashrc()

    def exec(self, compile_param: CompileParam, command):
        """
        execute bitbake commands
        """
        # check nativesdk_dir, if not set, use default value
        if compile_param.nativesdk_dir is None:
            compile_param.nativesdk_dir = oebuild_const.NATIVESDK_DIR
        self._init_build_sh(build_dir=os.getcwd())
        self._mk_build_sh(
            nativesdk_dir=compile_param.nativesdk_dir, build_dir=os.getcwd()
        )
        self.init_bitbake()

        # add bblayers, this action must before replace local_conf
        bblayers_dir = os.path.join(os.getcwd(), 'conf', 'bblayers.conf')
        self.add_bblayers(
            bblayers_dir=bblayers_dir,
            pre_dir=self.configure.source_dir(),
            base_dir=self.configure.source_dir(),
            layers=compile_param.layers,
        )

        local_path = os.path.join(os.getcwd(), 'conf', 'local.conf')
        self.replace_local_conf(
            compile_param=compile_param,
            local_path=local_path,
            src_dir=self.configure.source_dir(),
        )

        if command is not None and command != '':
            self._append_build_sh(str_list=[command], build_dir=os.getcwd())
            self._bash_build()
        else:
            # run in Interactive mode
            banner_list = []
            for b_s in oebuild_const.BASH_BANNER.split('\n'):
                b_s = f'echo {b_s}{oebuild_const.BASH_END_FLAG}'
                banner_list.append(b_s)
            self._append_build_sh(str_list=banner_list, build_dir=os.getcwd())
            append_str = (
                f"sed -i '/{oebuild_const.BASH_END_FLAG}/d' $HOME/.bashrc"
            )
            self._append_build_sh(str_list=[append_str], build_dir=os.getcwd())

            build_sh_dir = os.path.join(os.getcwd(), 'build.sh')
            source_build_str = f'source {build_sh_dir}'
            # content = self.bashrc.get_bashrc_content()
            content = self.bashrc.get_bashrc_content()
            content = self.bashrc.restore_bashrc_content(old_content=content)
            new_content = self.bashrc.add_bashrc(
                content, line=source_build_str
            )
            self.bashrc.update_bashrc(content=new_content)
            pty.spawn('bash')

    def _bash_build(
        self,
    ):
        with subprocess.Popen(
            ['bash', 'build.sh'],
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            encoding='utf-8',
            errors='replace',
            text=True,
        ) as s_p:
            if s_p.stdout is not None:
                for line in s_p.stdout:
                    logger.info(line.rstrip('\n'))
            returncode = s_p.wait()
        if returncode != 0:
            sys.exit(returncode)

    def _mk_build_sh(self, nativesdk_dir, build_dir):
        # get nativesdk environment path automatic for next step
        sdk_env_path = oebuild_util.get_nativesdk_environment(nativesdk_dir)
        # get template dir for initialize yocto build environment
        template_dir = (
            f'{self.configure.source_dir()}/yocto-meta-openeuler/.oebuild'
        )
        set_template = f'export TEMPLATECONF="{template_dir}"'
        init_oe_command = (
            f'. {self.configure.source_dir()}/yocto-poky/oe-init-build-env \
            {build_dir}'
        )
        ps1_command = 'PS1="\\u\\h:\\W> "'

        str_list = []
        if sdk_env_path is not None:
            init_sdk_command = f'. {nativesdk_dir}/{sdk_env_path}'
            str_list.append(init_sdk_command)
        str_list.extend([set_template, init_oe_command, ps1_command])

        self._append_build_sh(
            str_list=str_list,
            build_dir=build_dir,
        )

    def _init_build_sh(self, build_dir):
        build_sh_dir = os.path.join(build_dir, 'build.sh')
        if os.path.exists(build_sh_dir):
            os.remove(build_sh_dir)
        os.mknod(build_sh_dir)

    def _append_build_sh(self, str_list: list, build_dir):
        build_sh_dir = os.path.join(build_dir, 'build.sh')
        if not os.path.exists(build_sh_dir):
            raise ValueError('build.sh not exists')

        with open(build_sh_dir, 'a', encoding='utf-8') as w_f:
            w_f.write('\n')
            w_f.write('\n'.join(str_list))

    def init_bitbake(
        self,
    ):
        """
        Bitbake will initialize the compilation environment by running
        build.sh and verifying that initialization succeeds.
        """
        res = subprocess.run(
            ['bash', 'build.sh'],
            capture_output=True,
            encoding='utf-8',
            errors='replace',
            text=True,
            check=False,
        )
        if res.returncode != 0:
            err_output = (res.stderr or res.stdout or '').strip()
            logger.error(
                'bitbake init failed with exit code %s: %s',
                res.returncode,
                err_output,
            )
            sys.exit(res.returncode)
