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
import re

import oebuild.util as oebuild_util
from oebuild.m_log import logger
import oebuild.const as oebuild_const
import oebuild.hashserv as oebuild_hashserv
from oebuild.configure import Configure
from oebuild.struct import CompileParam


class BaseLocalConf(ValueError):
    """
    basic error about parse_template
    """


class NativesdkNotExist(BaseLocalConf):
    """
    nativesdk directory not exist
    """


class NativesdkNotValid(BaseLocalConf):
    """
    nativesdk directory not valid
    """


def get_nativesdk_sysroot(nativesdk_dir=oebuild_const.NATIVESDK_DIR):
    """
    return nativesdk sysroot path, if nativesdk directory is not exists
    or can not find any sysroots directory, return None so callers can
    skip nativesdk initialization
    """
    sysroot_dir = os.path.join(nativesdk_dir, 'sysroots')
    if not os.path.isdir(nativesdk_dir):
        logger.info(
            'the %s is not exists, skip nativesdk sysroot', nativesdk_dir
        )
        return None
    if not os.path.isdir(sysroot_dir):
        logger.info(
            'the %s is not valid, skip nativesdk sysroot', nativesdk_dir
        )
        return None
    # list items in nativesdk to find environment shell
    list_items = os.listdir(sysroot_dir)
    for item in list_items:
        ret = re.match('^(x86_64-)[a-zA-Z0-9]{1,}(-linux)$', item)
        if ret is not None:
            abs_path = os.path.join(sysroot_dir, item)
            if os.path.isdir(abs_path):
                return os.path.join('sysroots', item)
    logger.info('can not find any sysroots directory, skip nativesdk sysroot')
    return None


def match_and_add(new_str: str, content: str):
    """
    math line in content when the new_str not exist and added
    """
    for line in content.split('\n'):
        if new_str.strip() != line.strip():
            continue
        return content

    content = content + '\n'
    content = content + new_str
    content = content + '\n'
    return content


def match_and_replace(pre: str, new_str: str, content: str):
    """
    math line in content when the new_str exist and replace
    """
    for line in content.split('\n'):
        ret = re.match(f'^({pre})', line)
        if ret is None:
            continue
        return content.replace(line, new_str)

    content = content + '\n'
    content = content + new_str
    content = content + '\n'
    return content


class LocalConf:
    """
    LocalConf corresponds to the local.conf configuration
    file, which can be modified by specifying parameters
    """

    def __init__(self, local_conf_path: str):
        self.local_path = local_conf_path
        if not os.path.exists(local_conf_path):
            raise ValueError(f'{local_conf_path} not exists')

        with open(local_conf_path, 'r', encoding='utf-8') as r_f:
            self.content = r_f.read()

    def __del__(self):
        # The local file specifies that each line cannot start with a space.
        # Therefore, after each modification to the local file, the spaces at
        # the beginning of lines that start with spaces are removed.
        os.system(rf"sed -i 's/^ \+//' {self.local_path}")

    def update(self, compile_param: CompileParam, src_dir=None):
        """
        update local.conf by ParseCompile
        """
        pre_content = self._deal_other_local_param(
            compile_param=compile_param, src_dir=src_dir
        )

        compile_param.local_conf = f'{pre_content}\n{compile_param.local_conf}'
        self._add_content_to_local_conf(local_conf=compile_param.local_conf)
        self._refresh_hashserv(compile_param)

    def _refresh_hashserv(self, compile_param: CompileParam):
        """
        Manage the BB_HASHSERVE line on every update, independently of
        the one-shot user-content append: existing build directories
        must pick it up, a dead server must not leave a stale socket
        pointer, and an explicit user assignment always wins.
        """
        managed = (
            f'{oebuild_const.BB_HASHSERVE} = '
            f'"unix://{oebuild_const.CONTAINER_SRC}/'
            f'{oebuild_hashserv.HASHSERVE_SOCK}"'
        )
        kept = []
        user_override = False
        for line in self.content.split('\n'):
            if line.strip() == managed:
                continue
            if re.match(r'^\s*BB_HASHSERVE\s*[:?+]*=', line):
                user_override = True
            kept.append(line)
        self.content = '\n'.join(kept)

        if (
            compile_param.build_in == oebuild_const.BUILD_IN_DOCKER
            and not user_override
            and oebuild_hashserv.socket_alive(
                oebuild_hashserv.socket_path(Configure.source_dir())
            )
        ):
            self.content += managed + '\n'

        with open(self.local_path, 'w', encoding='utf-8') as r_f:
            r_f.write(self.content)

    def _deal_llvm_toolchain_dir(self, compile_param: CompileParam):
        # replace llvm toolchain
        if compile_param.llvm_toolchain_dir is not None:
            if compile_param.build_in == oebuild_const.BUILD_IN_DOCKER:
                # check if exists TXTERNAL_TOOLCHAIN_GCC, replace it or replace TXTERNAL_TOOLCHAIN
                replace_toolchain_str = f'''
{oebuild_const.EXTERNAL_LLVM} = "{oebuild_const.NATIVE_LLVM_MAP}"'''
            else:
                replace_toolchain_str = f'''
{oebuild_const.EXTERNAL_LLVM} = "{compile_param.llvm_toolchain_dir}"'''
            return replace_toolchain_str
        return ''

    def _deal_cache_src_dir(self, compile_param: CompileParam):
        if compile_param.cache_src_dir is not None:
            if compile_param.build_in == oebuild_const.BUILD_IN_DOCKER:
                # check if exists cache_src_dir, map it to build environment
                replace_cache_src_str = f'''
{oebuild_const.CACHE_SRC_DIR} = "{oebuild_const.CACHE_SRC_DIR_MAP}"'''
            else:
                replace_cache_src_str = f'''
{oebuild_const.CACHE_SRC_DIR} = "{compile_param.cache_src_dir}"'''
            return replace_cache_src_str
        return ''

    def _deal_sstate_mirrors(self, compile_param: CompileParam):
        # replace sstate_cache
        if compile_param.sstate_mirrors is not None:
            if os.path.islink(compile_param.sstate_mirrors):
                new_str = f'file://.* {compile_param.sstate_mirrors}/PATH;downloadfilename=PATH'
            else:
                if compile_param.build_in == oebuild_const.BUILD_IN_DOCKER:
                    new_str = f'file://.* file://{oebuild_const.SSTATE_MIRRORS_MAP}/PATH'
                else:
                    new_str = (
                        f'file://.* file://{compile_param.sstate_mirrors}/PATH'
                    )
            return f'{oebuild_const.SSTATE_MIRRORS} = "{new_str}"'
        return ''

    def _deal_other_local_param(self, compile_param: CompileParam, src_dir):
        pre_content = ''
        # add MACHINE
        if compile_param.machine is not None:
            pre_content += f'MACHINE = "{compile_param.machine}"\n'

        pre_content = self._deal_toolchain_replace(compile_param, pre_content)

        pre_content += self._deal_llvm_toolchain_dir(compile_param) + '\n'

        pre_content += self._deal_cache_src_dir(compile_param) + '\n'

        pre_content += self._deal_sstate_mirrors(compile_param) + '\n'

        # OPENEULER_SP_DIR is the directory the build uses to download
        # openeuler source packages and store sstate (openeuler.bbclass
        # sets do_fetch[dirs] = ${OPENEULER_SP_DIR}/openeuler and the
        # template sets SSTATE_DIR = ${OPENEULER_SP_DIR}/sstate-cache).
        # The template default (/usr1/openeuler/src) is the container src
        # mount and does not match a host workspace, so for host builds
        # always repoint OPENEULER_SP_DIR: to cache_src_dir when the user
        # set a shared cache, otherwise to the workspace src dir.
        # MANIFEST_DIR/MAPLIST_DIR in the template follow OPENEULER_SP_DIR;
        # that resolves to the workspace layer when OPENEULER_SP_DIR is the
        # workspace src, but points into the download cache (no layer repo)
        # when cache_src_dir is set, so override them to ${TOPDIR}/../../src
        # only in that case.
        if compile_param.build_in == oebuild_const.BUILD_IN_HOST:
            sp_dir = (
                compile_param.cache_src_dir
                if compile_param.cache_src_dir
                else src_dir
            )
            pre_content += (
                f'{oebuild_const.OPENEULER_SP_DIR} = "{sp_dir}"\n'
            )
            if compile_param.cache_src_dir:
                pre_content += (
                    f'MANIFEST_DIR'
                    f' = "${{TOPDIR}}/../../src/yocto-meta-openeuler'
                    f'/.oebuild/manifest.yaml"\n'
                )
                pre_content += (
                    f'MAPLIST_DIR'
                    f' = "${{TOPDIR}}/../../src/yocto-meta-openeuler'
                    f'/.oebuild/maplist.yaml"\n'
                )
            if self.check_nativesdk_valid(compile_param.nativesdk_dir):
                nativesdk_sysroot = get_nativesdk_sysroot(
                    compile_param.nativesdk_dir
                )
                if nativesdk_sysroot is not None:
                    nativesdk_sys_dir = os.path.join(
                        compile_param.nativesdk_dir, nativesdk_sysroot
                    )
                    pre_content += (
                        f'{oebuild_const.NATIVESDK_DIR_NAME}'
                        f' = "{nativesdk_sys_dir}"\n'
                    )
                else:
                    logger.info(
                        'nativesdk sysroot not found,'
                        ' skip nativesdk sysroot substitution'
                    )
            else:
                logger.info(
                    'nativesdk not available,'
                    ' skip nativesdk sysroot substitution'
                )

        # replace sstate_dir
        if compile_param.sstate_dir is not None:
            pre_content += (
                f'{oebuild_const.SSTATE_DIR} = "{compile_param.sstate_dir}"\n'
            )

        # replace tmpdir
        if compile_param.tmp_dir is not None:
            pre_content += (
                f'{oebuild_const.TMP_DIR} = "{compile_param.tmp_dir}"\n'
            )

        return pre_content

    def _deal_toolchain_replace(
        self, compile_param: CompileParam, pre_content
    ):
        # The newly added external compiler chain is named EXTERNAL_TOOLCHAIN_GCC, however,
        # the old version still uses EXTERNAL_TOOLCHAIN. Therefore, to maintain compatibility
        # with both new and old versions, we have made the following adjustment:
        # If EXTERNAL_TOOLCHAIN_GCC exists in the original configuration file, replace
        # EXTERNAL_TOOLCHAIN with EXTERNAL_TOOLCHAIN_GCC.
        if compile_param.toolchain_dir is not None:
            if compile_param.build_in == oebuild_const.BUILD_IN_DOCKER:
                # check if exists TXTERNAL_TOOLCHAIN_GCC, replace it or replace TXTERNAL_TOOLCHAIN
                if (
                    len(
                        re.findall(
                            f'^({oebuild_const.EXTERNAL_GCC})*', self.content
                        )
                    )
                    > 0
                ):
                    toolchain_type = compile_param.toolchain_type.replace(
                        oebuild_const.EXTERNAL, oebuild_const.EXTERNAL_GCC
                    )
                    replace_toolchain_str = f'''
{toolchain_type} = "{oebuild_const.NATIVE_GCC_MAP}"'''
                else:
                    replace_toolchain_str = f'''
{compile_param.toolchain_type} = "{oebuild_const.NATIVE_GCC_MAP}"'''
            else:
                if (
                    len(
                        re.findall(
                            f'^({oebuild_const.EXTERNAL_GCC})*', self.content
                        )
                    )
                    > 0
                ):
                    toolchain_type = compile_param.toolchain_type.replace(
                        oebuild_const.EXTERNAL, oebuild_const.EXTERNAL_GCC
                    )
                    replace_toolchain_str = f'''
{toolchain_type} = "{compile_param.toolchain_dir}"'''
                else:
                    replace_toolchain_str = f'''
{compile_param.toolchain_type} = "{compile_param.toolchain_dir}"'''
            pre_content += replace_toolchain_str + '\n'

        return pre_content

    def _add_content_to_local_conf(self, local_conf):
        user_content_flag = (
            '#===========the content is user added=================='
        )
        if (
            user_content_flag not in self.content
            and local_conf is not None
            and local_conf != ''
        ):
            # check if exists remark sysmbol, if exists and replace it
            self.content += f'\n{user_content_flag}\n'
            for line in local_conf.split('\n'):
                if line.startswith('#'):
                    r_line = line.lstrip('#').strip(' ')
                    self.content = self.content.replace(r_line, line)
                if line.strip(' ') == 'None':
                    continue
                self.content += line + '\n'

        with open(self.local_path, 'w', encoding='utf-8') as r_f:
            r_f.write(self.content)

    def check_nativesdk_valid(self, nativesdk_dir):
        """
        Check whether the set nativesdk is valid, check whether
        the path exists, and then check whether the internal
        OECORE_NATIVE_SYSROOT variables are consistent with the set nativesdk

        Returns True when nativesdk is present and valid, otherwise False
        so callers can skip nativesdk initialization gracefully.
        """
        if not nativesdk_dir or not os.path.exists(nativesdk_dir):
            logger.info(
                'nativesdk directory: %s not exist, skip nativesdk',
                nativesdk_dir,
            )
            return False

        nativesdk_env = oebuild_util.get_nativesdk_environment(nativesdk_dir)
        if nativesdk_env is None:
            logger.info(
                'nativesdk environment initialization shell not found in'
                ' %s, skip nativesdk',
                nativesdk_dir,
            )
            return False

        nativesdk_environment_path = os.path.join(
            nativesdk_dir,
            nativesdk_env,
        )

        try:
            with open(
                nativesdk_environment_path, 'r', encoding='utf-8'
            ) as r_f:
                for line in r_f.readlines():
                    line = line.strip('\n')
                    if not line.startswith('export OECORE_NATIVE_SYSROOT='):
                        continue
                    oecore_sysroot_dir = line.lstrip(
                        'export OECORE_NATIVE_SYSROOT='
                    ).strip('"')
                    if not oecore_sysroot_dir.startswith(nativesdk_dir):
                        logger.info(
                            'nativesdk directory: %s is not valid,'
                            ' skip nativesdk',
                            nativesdk_dir,
                        )
                        return False
                    return True
        except OSError as o_e:
            logger.info(
                'cannot read nativesdk env file %s: %s, skip nativesdk',
                nativesdk_environment_path,
                o_e,
            )
            return False
        return True
