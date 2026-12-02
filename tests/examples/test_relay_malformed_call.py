"""
A ``tools/call`` whose ``params`` is not an object fails JSON-RPC validation. The stdio relay
answers it ``-32602`` itself, "not sent", and never forwards it.

This comes from S7.3's reproduction R3 of public report PFI-0001. Forwarded, the reference SDK
server stayed silent (raw), or exited behind the relay, and the client got no answer at all.
Shadow mode only logs that it would refuse. In-process (``benchmarks/runtime/harness.py``);
synthetic fixtures, not traffic.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmarks"))

from runtime.harness import RelayMode, Rig, ScriptedServer, ServerTool  # noqa: E402

pytestmark = pytest.mark.integration

STATE = "io.stateguard/executionState"
TOOL = ServerTool({"name": "search", "inputSchema": {"type": "object"}})


def _malformed(rig: Rig) -> None:
    rig.send({"jsonrpc": "2.0", "id": 77, "method": "tools/call", "params": "not-an-object"})


def _reached_server(rig: Rig) -> bool:
    return any(b'"id": 77' in line or b'"id":77' in line for line in rig.all_received)


def test_a_call_whose_params_is_not_an_object_is_refused_and_never_sent() -> None:
    rig = Rig(ScriptedServer([TOOL]), RelayMode.AUTO)
    try:
        _malformed(rig)
        answer = rig.wait_for(77, timeout=5.0)
        assert answer is not None, "the client must get an answer"
        assert answer["error"]["code"] == -32602
        assert answer["error"]["data"][STATE] == "not_sent"
        assert not _reached_server(rig)
        assert any(e.get("event") == "malformed_call_refused" for e in rig.audit)
    finally:
        rig.close()


def test_shadow_only_logs_it_and_forwards_the_call() -> None:
    rig = Rig(ScriptedServer([TOOL]), RelayMode.SHADOW)
    try:
        _malformed(rig)
        rig.wait_for(77, timeout=1.0)  # whatever the server does with it, the relay does not answer
        assert any(e.get("event") == "malformed_call_would_refuse" for e in rig.audit)
        assert not any(e.get("event") == "malformed_call_refused" for e in rig.audit)
        assert _reached_server(rig)  # forwarded unchanged
    finally:
        rig.close()
