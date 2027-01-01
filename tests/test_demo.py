"""``stateguard demo``: what it prints is what the practice shop did."""

from __future__ import annotations

import json

import pytest

from stateguard import cli, demo


def test_every_case_goes_wrong_without_and_well_with(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("STATEGUARD_ACTIVITY", "off")  # the user's own settings do not reach it
    assert demo.main(["--json"]) == 0
    found = json.loads(capsys.readouterr().out)
    assert list(found) == list(demo.CASES)
    for case in found.values():
        assert [case["without"]["well"], case["with"]["well"]] == [False, True], case
    assert "TWICE" in found["lost-reply"]["without"]["happened"]
    assert "TWICE" in found["broken-answer"]["without"]["happened"]
    assert found["restart"]["with"]["happened"] == "The customer was refunded once: 25 dollars."
    assert found["restart"]["with"]["said"].startswith("Not sent")


def test_in_words(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as ended:
        cli.main(["demo", "wrong-call", "changed-tool"])
    assert ended.value.code == 0
    out = capsys.readouterr().out
    assert "1. The agent writes orderId for order_id" in out
    assert "   without  The shop refused the call." in out
    assert "   with     Shipped as meant: 2 pieces, express." in out
    assert "It told the agent: Not sent: the MCP server has changed the tool" in out
    assert "install" in out.splitlines()[-1]


def test_it_says_so_when_a_case_goes_wrong(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(demo.CASES, "crash", ("A crash.", lambda _: demo.Outcome(False, "Bad.")))
    assert demo.main(["crash"]) == 1
    assert "   with     Bad." in capsys.readouterr().out


def test_no_such_case(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit):
        demo.main(["nothing"])
    assert "there are lost-reply, broken-answer, restart" in capsys.readouterr().err
