"""
TEST-ONLY process supervisor for S6's HTTP servers: runs SERVER, writes its pid to --pidfile, and
starts it again whenever it exits (a crash point killed it), as a process manager would, until
it is itself stopped (SIGTERM or SIGINT). Each start appends a line to --log.

    supervise.py --pidfile P [--log L] -- SERVER ARGV...
"""

from __future__ import annotations

import argparse
import ctypes
import signal
import subprocess
import sys
import time
from pathlib import Path


def _die_with_parent() -> None:
    """Linux: the server is killed if the supervisor dies (never an orphan holding the port)."""
    try:
        ctypes.CDLL("libc.so.6").prctl(1, signal.SIGKILL)  # PR_SET_PDEATHSIG
    except OSError:
        pass


def main() -> int:
    split = sys.argv.index("--")
    parser = argparse.ArgumentParser()
    parser.add_argument("--pidfile", required=True)
    parser.add_argument("--log")
    args = parser.parse_args(sys.argv[1:split])
    argv = sys.argv[split + 1 :]
    pidfile = Path(args.pidfile)
    log = Path(args.log) if args.log else None
    stopping = False
    child: subprocess.Popen[bytes] | None = None

    def stop(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True
        if child is not None and child.poll() is None:
            child.kill()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    starts = 0
    while not stopping:
        starts += 1
        child = subprocess.Popen(argv, preexec_fn=_die_with_parent)
        pidfile.write_text(str(child.pid))
        if log is not None:
            with log.open("a") as out:
                out.write(f"start {starts} pid {child.pid} at {time.time():.3f}\n")
        child.wait()
        if not stopping:
            time.sleep(0.05)
    return 0


if __name__ == "__main__":
    sys.exit(main())
