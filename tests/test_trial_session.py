"""The client that ``stateguard trial`` and ``stateguard demo`` use."""

from __future__ import annotations

import os
import sys
import time

from stateguard.trial import _Session


def test_after_a_server_has_ended_no_request_waits() -> None:
    # It closes its output but still takes input for a while, so writing to it works.
    slow = "import os, sys, time; sys.stdin.readline(); os.close(1); time.sleep(3)"
    session = _Session([sys.executable, "-c", slow], dict(os.environ))
    began = time.monotonic()
    for _ in range(3):
        assert session.request("ping", {}, timeout=20) is None
    assert time.monotonic() - began < 10
    session.proc.kill()
    session.close(timeout=5)
