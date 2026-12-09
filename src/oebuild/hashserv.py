"""
Copyright (c) 2023 openEuler Embedded
oebuild is licensed under Mulan PSL v2.
You can use this software according to the terms and conditions of the Mulan PSL v2.
You may obtain a copy of MulanPSL2
THIS SOFTWARE IS PROVIDED ON AN "AS IS" BASIS, WITHOUT WARRANTIES OF ANY KIND,
either express or implied.
See the Mulan PSL v2 for more details.
"""

"""
Host-side hash equivalence server management.

One server per workspace, started on demand by the bitbake command and
left running afterwards: the database must outlive individual builds and
build containers. The database sits next to the shared sstate-cache so
both can be snapshotted together; the unix socket lives on the src mount
so build containers reach it without TCP or host networking.
"""

import os
import socket
import subprocess
import sys
import time

from oebuild.m_log import logger

HASHSERVE_SOCK = 'hashserve.sock'
HASHSERVE_DB = 'hashserve.db'
HASHSERVE_LOG = 'hashserv.log'


def socket_path(src_dir: str) -> str:
    return os.path.join(src_dir, HASHSERVE_SOCK)


def _socket_alive(path: str) -> bool:
    if not os.path.exists(path):
        return False
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.settimeout(1)
        return sock.connect_ex(path) == 0
    finally:
        sock.close()


def ensure_hashserv(src_dir: str) -> bool:
    """
    Reuse the workspace hash equivalence server, or start it.

    Returns True when a server is reachable at socket_path(src_dir).
    Failure is non-fatal: builds fall back to the distro default
    BB_HASHSERVE (auto, per-build private database).
    """
    script = os.path.join(
        src_dir, 'yocto-poky', 'bitbake', 'bin', 'bitbake-hashserv'
    )
    if not os.path.exists(script):
        logger.info('bitbake-hashserv not found, skip hash equivalence server')
        return False

    sock = socket_path(src_dir)
    if _socket_alive(sock):
        # the container user may differ from the host user; connecting
        # to a unix socket needs write permission on it
        try:
            os.chmod(sock, 0o666)
        except OSError:
            pass
        return True

    # a leftover socket file from a dead server would make bind fail
    if os.path.exists(sock):
        os.remove(sock)

    dbfile = os.path.join(src_dir, HASHSERVE_DB)
    logfile = os.path.join(src_dir, HASHSERVE_LOG)
    with open(logfile, 'ab') as log:
        subprocess.Popen(
            [
                sys.executable,
                script,
                '--bind',
                f'unix://{sock}',
                '--database',
                dbfile,
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )

    for _ in range(50):
        if _socket_alive(sock):
            try:
                os.chmod(sock, 0o666)
            except OSError:
                pass
            logger.info('hash equivalence server started: %s', sock)
            return True
        time.sleep(0.1)

    logger.warning('hash equivalence server did not come up, see %s', logfile)
    return False