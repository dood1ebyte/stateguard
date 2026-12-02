"""
``wait_listening`` accepts a port only when the test's own process listens on it.

Found in S7.4 (2026-12-02): two suites run side by side on one machine. A rig's process could not
bind its port because another suite's process had taken it. The rig's old check accepted the
other process's listener, and two keyed-write tests exchanged traffic: one saw a note too many,
and the other one too few.
"""

from __future__ import annotations

import shutil
import socket
import subprocess
import sys

import pytest

from tests.examples.listeners import wait_listening

pytestmark = pytest.mark.integration

LISTEN = (
    "import socket, sys, time\n"
    "s = socket.socket(); s.bind(('127.0.0.1', int(sys.argv[1]))); s.listen(); time.sleep(30)\n"
)


def _child(port: int) -> subprocess.Popen[bytes]:
    return subprocess.Popen([sys.executable, "-c", LISTEN, str(port)], stderr=subprocess.DEVNULL)


def test_its_own_listener_is_accepted() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    child = _child(port)
    try:
        wait_listening(child, port)
    finally:
        child.kill()
        child.wait()


@pytest.mark.skipif(shutil.which("lsof") is None, reason="needs lsof to tell listeners apart")
def test_another_processs_listener_on_the_port_is_refused() -> None:
    with socket.socket() as other:  # the other process, already listening on the port
        other.bind(("127.0.0.1", 0))
        other.listen()
        port = int(other.getsockname()[1])
        child = _child(port)  # cannot bind it
        try:
            with pytest.raises(RuntimeError, match="instead of listening"):
                wait_listening(child, port)
        finally:
            child.kill()
            child.wait()
