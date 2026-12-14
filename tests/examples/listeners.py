"""
Wait until a test's own process listens on its port (TEST-ONLY).

A test picks a free port, releases it, and starts a process that binds it a second or two later.
Another process on the machine (a second test run, for example) can bind that port in between.
The test's process then fails to bind and exits, but a connection to the port still succeeds,
and the test's traffic reaches the other process. Two suites run side by side on one machine
showed it on 2026-12-02: one keyed-write test saw a note too many and the other one too few.

``wait_listening`` therefore accepts a listener only when it is *proc* itself, as ``lsof``
reports it. Where ``lsof`` is missing or reports no listener on an open port, it falls back to
the check the rigs used before: something listens, and *proc* has not exited.
"""

from __future__ import annotations

import socket
import subprocess
import time


def _open(port: int) -> bool:
    with socket.socket() as sock:
        return sock.connect_ex(("127.0.0.1", port)) == 0


def listeners(port: int) -> set[int] | None:
    """The processes listening on TCP *port*, or None when ``lsof`` cannot tell."""
    try:
        done = subprocess.run(
            ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    pids = {int(word) for word in done.stdout.split() if word.isdigit()}
    return pids or None  # an open port no listener is shown for: lsof cannot see it


def wait_listening(proc: subprocess.Popen[bytes], port: int, timeout: float = 15.0) -> None:
    """
    Return once *proc* listens on *port*. Raise RuntimeError if *proc* exits first (another
    process took the port, say) and TimeoutError if neither happens within *timeout*.
    """
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise RuntimeError(f"exited ({proc.returncode}) instead of listening on {port}")
        if _open(port):
            pids = listeners(port)
            if pids is None:  # cannot tell whose: the earlier check
                time.sleep(0.05)
                if proc.poll() is None:
                    return
            elif proc.pid in pids:
                return
        time.sleep(0.05)
    raise TimeoutError(f"process {proc.pid} is not listening on {port}")
