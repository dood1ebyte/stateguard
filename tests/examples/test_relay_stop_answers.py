"""
The stdio relay never stops with a client request unanswered (S6 run 23, a safety violation,
fixed): when its last restart fails, a request it had not answered -- written, or waiting
between attempts after an UNKNOWN one -- is answered UNKNOWN, and one never written is "not
sent", instead of the client's "Connection closed" on a call that may have run.

In-process (``benchmarks/runtime/harness.py``'s ``Rig``), with the ledger states set directly:
the race that left them (a resend between attempts when the server is lost for good) is
timing-dependent; S6's runs found it. Synthetic fixtures, not traffic.
"""

from __future__ import annotations

import queue
import sys
import time
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmarks"))

from runtime.harness import RelayMode, Rig, ScriptedServer, ServerTool  # noqa: E402

pytestmark = pytest.mark.integration

STATE = "io.stateguard/executionState"
WRITE = ServerTool({"name": "write", "inputSchema": {"type": "object"}})


def _answers(rig: Rig, wait: float = 1.0) -> dict[str, dict[str, Any]]:
    """Every answer the client receives within *wait* seconds, by id."""
    out: dict[str, dict[str, Any]] = {}
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        try:
            message = rig._responses.get(timeout=0.05)
        except queue.Empty:
            continue
        if isinstance(message, dict) and "id" in message:
            out[str(message["id"])] = message
    return out


def test_requests_left_unanswered_when_the_relay_stops_get_their_one_answer() -> None:
    rig = Rig(ScriptedServer([WRITE]), RelayMode.AUTO)
    try:
        ledger = rig.relay.ledger
        ledger.received("between", "tools/call", "write")  # UNKNOWN, its resend not yet sent
        ledger.sent("between")
        ledger.unknown("between", "transport_closed")
        ledger.received("written", "tools/call", "write")  # written, never answered
        ledger.sent("written")
        ledger.received("never", "tools/call", "write")  # never written
        ledger.received("answered", "tools/call", "write")  # its answer already went out
        ledger.sent("answered")
        ledger.mark_recorded("answered")
        ledger.received("stateguard-retry:7", "tools/call", "write")  # the relay's own resend
        ledger.sent("stateguard-retry:7")
        rig.relay._answer_unanswered()
        answers = _answers(rig)
        # "answered": never two answers; the relay's own resend id: no client sent it.
        assert set(answers) == {"between", "written", "never"}
        for identifier in ("between", "written"):
            assert answers[identifier]["error"]["data"][STATE] == "unknown", answers[identifier]
        assert answers["never"]["error"]["data"][STATE] == "not_sent", answers["never"]
        rig.relay._answer_unanswered()  # a second pass answers nothing again
        assert _answers(rig, wait=0.3) == {}
    finally:
        rig.close()
