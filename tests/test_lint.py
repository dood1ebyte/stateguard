"""``stateguard lint``: what a server does not say about its own tools."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import pytest

from stateguard.cli import main
from stateguard.lint import findings

SERVER = """
import json, sys
TOOLS = json.loads(sys.argv[1])
for line in sys.stdin:
    message = json.loads(line)
    if message.get("method") == "initialize":
        result = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
                  "serverInfo": {"name": "s", "version": "1"}}
    elif message.get("method") == "tools/list":
        result = {"tools": TOOLS}
    elif message.get("method") == "tools/call":
        sys.exit("lint must not call a tool")
    else:
        continue
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
"""


def tool(name: str, *arguments: str, **annotations: Any) -> dict[str, Any]:
    out: dict[str, Any] = {
        "name": name,
        "inputSchema": {"type": "object", "properties": {a: {"type": "string"} for a in arguments}},
    }
    return {**out, "annotations": annotations} if annotations else out


GOOD = [
    tool("get_page", readOnlyHint=True),
    tool("set_title", readOnlyHint=False, destructiveHint=True, idempotentHint=True),
    tool("add_comment", readOnlyHint=False, destructiveHint=False, idempotentHint=False),
]


def test_each_tool_is_sorted_by_what_it_leaves_open() -> None:
    found = findings(
        [
            *GOOD,
            tool("create_refund", "amount", "idempotency_key"),
            tool("only_a_title", title="A title says nothing"),
            tool("delete_page", destructiveHint=True),
            tool("send_mail", readOnlyHint=False),
            tool("reflect_run_test", readOnlyHint=True, idempotentHint=True),
        ]
    )
    assert found["complete"] == ["get_page", "set_title", "add_comment", "reflect_run_test"]
    assert found["change_not_said"] == ["create_refund", "only_a_title"]
    assert found["repeat_not_said"] == ["delete_page", "send_mail"]
    assert found["read_only_but_sounds_like_a_write"] == ["reflect_run_test"]
    assert found["takes_a_key"] == ["create_refund"]


def test_what_the_app_directories_ask_of_every_tool() -> None:
    three = {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True}
    described = {"description": "Adds a comment"}
    found = findings(
        [
            {**tool("both", title="Comment", **three), **described},
            {**tool("title_beside", **three), **described, "title": "Comment"},
            {**tool("no_title", **three), **described},
            {**tool("two_hints", title="T", readOnlyHint=True, destructiveHint=False), **described},
            {**tool("no_hint", title="T"), **described},
            {**tool("blank", title=" ", **three), "description": " "},
            {**tool("n" * 65, title="T", **three), **described},
        ]
    )
    assert found["lacks_for_claude"] == ["no_title", "no_hint", "blank", "n" * 65]
    assert found["lacks_for_chatgpt"] == ["two_hints", "no_hint", "blank"]


@pytest.mark.parametrize(
    ("name", "suspicious"),
    [
        ("createIssue", True),
        ("jira_create_issue", True),
        ("Stop Task", True),
        ("get_updates", False),
        ("listDeletedPages", False),
        ("search-sent-mail", False),
        ("weather", False),
        ("getURL", False),
    ],
)
def test_a_read_only_mark_is_doubted_by_the_first_verb(name: str, suspicious: bool) -> None:
    found = findings([tool(name, readOnlyHint=True)])
    assert bool(found["read_only_but_sounds_like_a_write"]) is suspicious


def lint(tmp_path: Path, tools: list[dict[str, Any]], *options: str) -> int:
    server = tmp_path / "server.py"
    server.write_text(SERVER, encoding="utf-8")
    with pytest.raises(SystemExit) as end:
        main(["lint", *options, "--", sys.executable, str(server), json.dumps(tools)])
    assert isinstance(end.value.code, int)
    return end.value.code


def test_a_server_that_says_everything_passes(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert lint(tmp_path, GOOD) == 0
    out = capsys.readouterr().out
    assert out.startswith("3 of 3 tools say whether they may be called again.\n\nThe app dir")
    assert out.count("Not yet: every tool") == 2  # which does not make it fail


def test_a_server_that_leaves_something_open_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    tools = [
        *GOOD,
        tool("create_refund", "idempotency_key"),
        tool("pay\x1b[2J", readOnlyHint=False),
    ]
    assert lint(tmp_path, tools) == 1
    out = capsys.readouterr().out
    assert out.startswith("3 of 5 tools say")
    assert "1 do not say whether they change something:\n  create_refund\n" in out
    assert "With an idempotency key: create_refund" in out
    assert "\x1b" not in out
    assert lint(tmp_path, tools, "--json") == 1
    found = json.loads(capsys.readouterr().out)
    assert found["tools"] == 5 and found["change_not_said"] == ["create_refund"]


def test_a_server_that_does_not_answer_is_not_a_pass(capsys: pytest.CaptureFixture[str]) -> None:
    for options in ([], ["--json"]):
        with pytest.raises(SystemExit) as end:
            main(["lint", *options, "--", sys.executable, "-c", "pass"])
        assert end.value.code == 2
    said = capsys.readouterr()
    assert "stateguard lint: it" in said.err and '{"error": "it' in said.out


@pytest.mark.parametrize("argv", [[], ["--"], ["--yaml", "--", "x"], ["server"]])
def test_a_wrong_command_line_shows_how(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as end:
        main(["lint", *argv])
    assert end.value.code == 2
    assert capsys.readouterr().err.startswith("usage: stateguard lint")
