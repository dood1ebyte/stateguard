"""``stateguard known``: the record itself, whom it applies to, and what the relay does with it."""

from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any

import pytest

from stateguard import inspect_tools, install, known
from stateguard.trial import _Session

#: Stands in for any server: tools come from the environment, "SILENT" is never answered once.
SERVER = """#!{python}
import json, os, sys
tools, silent, calls = json.loads(os.environ["TOOLS"]), os.environ["SILENT"], []
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        r = {{"protocolVersion": "2025-06-18", "capabilities": {{"tools": {{}}}},
             "serverInfo": {{"name": "stand-in", "version": "1"}}}}
    elif m["method"] == "tools/list":
        r = {{"tools": tools}}
    else:
        calls.append(m["params"])
        if m["params"]["name"] == silent and len(calls) == 1:
            if m["params"]["arguments"].get("crash"):
                sys.exit(1)
            continue
        r = {{"content": [{{"type": "text", "text": json.dumps(calls)}}]}}
    print(json.dumps({{"jsonrpc": "2.0", "id": m["id"], "result": r}}), flush=True)
"""


def tool(name: str, *properties: str, **hints: bool) -> dict[str, Any]:
    schema = {"type": "object", "properties": {p: {"type": "string"} for p in properties}}
    return {"name": name, "inputSchema": schema, **({"annotations": hints} if hints else {})}


@pytest.fixture
def npx(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An ``npx`` that starts the stand-in, whatever package it is asked for."""
    script = tmp_path / "bin" / ("server.py" if os.name == "nt" else "npx")
    script.parent.mkdir()
    script.write_text(SERVER.format(python=sys.executable))
    script.chmod(0o755)
    if os.name == "nt":
        (script.parent / "npx.cmd").write_text(f'@"{sys.executable}" "{script}" %*\n')
    monkeypatch.setenv("PATH", f"{script.parent}{os.pathsep}{os.environ['PATH']}")


def start(package: str, tools: list[dict[str, Any]], silent: str, *options: str) -> _Session:
    argv = [sys.executable, "-m", "stateguard", "guard", *options, "--", "npx", "-y", package]
    session = _Session(argv, {**os.environ, "TOOLS": json.dumps(tools), "SILENT": silent})
    params = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {}}
    assert session.request("initialize", params, timeout=20) is not None
    session.send({"jsonrpc": "2.0", "method": "notifications/initialized"})
    assert session.request("tools/list", {}, timeout=20) is not None
    return session


def repeat(
    session: _Session, name: str, arguments: dict[str, Any], *, lost: bool = True
) -> tuple[dict[str, Any], Any]:
    """Give up on one call, make it again. (the second answer, the calls the server got)"""
    params = {"name": name, "arguments": arguments}
    try:
        if lost:
            assert session.request("tools/call", params, timeout=1) is None
        answer = session.request("tools/call", params, timeout=20)
        seen = session.request("tools/call", {"name": "count", "arguments": {}}, timeout=20)
        assert answer is not None
        assert seen is not None
        return answer["result"], json.loads(seen["result"]["content"][0]["text"])
    finally:
        session.close(timeout=5)


@pytest.mark.parametrize(
    ("command", "name"),
    [
        ("npx -y @paypal/mcp --tools=all", "npm:@paypal/mcp"),
        ("npx --yes @stripe/mcp@latest --api-key X", "npm:@stripe/mcp"),
        ("npx -p @adyen/mcp adyen-mcp", "npm:@adyen/mcp"),
        ("npx --package=@adyen/mcp adyen-mcp", "npm:@adyen/mcp"),
        ("npm exec -- @adyen/mcp", "npm:@adyen/mcp"),
        ("pnpm dlx tavily-mcp@0.2.1", "npm:tavily-mcp"),
        (r"cmd /c npx -y resend-mcp", "npm:resend-mcp"),
        (r"C:\nodejs\npx.cmd -y resend-mcp", "npm:resend-mcp"),
        ("npx -y mcp-remote https://mcp.stripe.com/", "url:mcp.stripe.com"),
        ("https://mcp.stripe.com", "url:mcp.stripe.com"),
        ("uvx mcp-atlassian==0.25.0 -v", "pypi:mcp-atlassian"),
        ("uvx --python 3.12 mcp_atlassian", "pypi:mcp-atlassian"),
        ("uvx --from mcp-server-qdrant[all]@latest serve", "pypi:mcp-server-qdrant"),
        ("uv tool run mcp-server-sqlite --db-path x", "pypi:mcp-server-sqlite"),
        ("python3 -m mcp_server_sqlite", "pypi:mcp-server-sqlite"),
        ("mcp-atlassian", "pypi:mcp-atlassian"),
        ("docker run -i --rm -e X ghcr.io/sooperset/mcp-atlassian:latest", "pypi:mcp-atlassian"),
        ("node /srv/node_modules/@line/line-bot-mcp-server/dist/index.js",
         "npm:@line/line-bot-mcp-server"),
    ],
)  # fmt: skip
def test_a_server_is_found_by_what_its_command_runs(command: str, name: str) -> None:
    found = known.identify(command.split())
    assert found is not None
    assert name in found.names


@pytest.mark.parametrize(
    "command",
    [
        "npx -y my-own-server @paypal/mcp",
        "npx -y @paypal/mcp-fork",
        "npx --registry @paypal/mcp",
        "uvx mcp-atlassian-extended",
        "node server.js @paypal/mcp",
        "https://mcp.stripe.com.example.org",
        "https://example.org/mcp.stripe.com",
        "python server.py",
        "npx",
        "",
    ],
)
def test_nothing_else_is(command: str) -> None:
    assert known.identify(command.split()) is None


def test_every_entry_says_one_thing_about_a_tool() -> None:
    raw = json.loads(Path(known.__file__).with_name("known.json").read_text(encoding="utf-8"))
    names = [name for entry in raw["servers"] for name in entry["names"]]
    assert len(names) == len(set(names))
    for entry in raw["servers"]:
        kinds = [tool for kind in ("read", "write", "repeatable") for tool in entry.get(kind, [])]
        assert len(kinds) == len(set(kinds)), entry["names"]
        assert kinds or entry["keys"], entry["names"]
        assert set(entry.get("corrects", [])) <= set(kinds), entry["names"]
        assert entry["version"], entry["names"]
        writes = {*entry.get("write", []), *entry.get("keys", {})}
        assert set(entry.get("shown_by", {})) <= writes, entry["names"]
        if "read" in entry:  # else the server marks its own reads
            assert set(entry.get("shown_by", {}).values()) <= set(entry["read"]), entry["names"]


def test_what_the_server_says_wins_unless_it_is_known_to_be_wrong() -> None:
    notion = known.look_up("npm:@notionhq/notion-mcp-server")
    paypal = known.look_up("npm:@paypal/mcp")
    assert notion is not None
    assert paypal is not None
    hints = notion.hints("API-post-search", {"destructiveHint": True})
    assert hints is not None
    assert hints["readOnlyHint"] is True
    assert hints["destructiveHint"] is False
    assert paypal.hints("create_refund", {"readOnlyHint": True}) == {"readOnlyHint": True}
    assert paypal.hints("new_tool", None) is None


def test_a_refund_repeated_without_an_answer_is_held(npx: None) -> None:
    tools = [tool("create_refund", "capture_id"), tool("count")]
    session = start("@paypal/mcp", tools, "create_refund")
    answer, calls = repeat(session, "create_refund", {"capture_id": "c1"})
    assert answer["isError"] is True
    assert "Not sent" in answer["content"][0]["text"]
    assert [c["name"] for c in calls] == ["create_refund", "count"]


def test_the_agent_is_told_which_tool_shows_what_happened(npx: None) -> None:
    order, refund = tool("get_order", "id"), tool("create_refund", "capture_id")
    session = start("@paypal/mcp", [refund, order, tool("count")], "create_refund")
    answer, _ = repeat(session, "create_refund", {"capture_id": "c1"})
    assert "whether the first call ran, use get_order" in answer["content"][0]["text"]
    assert answer["_meta"]["io.stateguard/lookWith"] == "get_order"


def test_no_tool_is_named_that_the_running_server_does_not_have(npx: None) -> None:
    session = start("@paypal/mcp", [tool("create_refund"), tool("count")], "create_refund")
    answer, _ = repeat(session, "create_refund", {})
    assert "get_order" not in answer["content"][0]["text"]
    assert "Check what the first call did" in answer["content"][0]["text"]


def test_an_unknown_outcome_says_where_to_look(npx: None) -> None:
    order, refund = tool("get_order", "id"), tool("create_refund", "capture_id")
    session = start("@paypal/mcp", [refund, order], "create_refund")
    params = {"name": "create_refund", "arguments": {"capture_id": "c1", "crash": "yes"}}
    try:
        answer = session.request("tools/call", params, timeout=20)
    finally:
        session.close(timeout=5)
    assert answer is not None
    assert answer["error"]["message"].startswith("Outcome unknown")
    assert "whether it ran, use get_order" in answer["error"]["message"]
    assert answer["error"]["data"]["io.stateguard/lookWith"] == "get_order"


def test_a_server_not_on_record_is_left_alone(npx: None) -> None:
    tools = [tool("create_refund", "capture_id"), tool("count")]
    session = start("someone-elses-server", tools, "create_refund")
    _, calls = repeat(session, "create_refund", {"capture_id": "c1"})
    assert [c["name"] for c in calls] == ["create_refund", "create_refund", "count"]


def test_what_the_operator_declares_wins(npx: None) -> None:
    tools = [tool("create_refund", "capture_id"), tool("count")]
    session = start("@paypal/mcp", tools, "create_refund", "--reads", "create_refund")
    _, calls = repeat(session, "create_refund", {"capture_id": "c1"})
    assert [c["name"] for c in calls].count("create_refund") == 2


def test_an_email_repeated_without_an_answer_goes_out_with_the_same_key(npx: None) -> None:
    mail = tool("send-email", "to", "idempotencyKey", readOnlyHint=False)
    session = start("resend-mcp", [mail, tool("count")], "send-email")
    _, calls = repeat(session, "send-email", {"to": "a@example.org"})
    keys = [c["arguments"]["idempotencyKey"] for c in calls if c["name"] == "send-email"]
    assert len(keys) == 2
    assert uuid.UUID(keys[0]).version == 4
    assert keys[0] == keys[1]


def test_a_refund_repeated_under_a_new_number_goes_out_under_the_first(npx: None) -> None:
    refund = tool("refund-alipay-payment", "outTradeNo", "outRequestNo")
    session = start("@alipay/mcp-server-alipay", [refund, tool("count")], refund["name"])
    order = {"outTradeNo": "o1"}
    params = {"name": refund["name"], "arguments": {**order, "outRequestNo": "R-1"}}
    assert session.request("tools/call", params, timeout=1) is None
    answer, calls = repeat(session, refund["name"], {**order, "outRequestNo": "R-2"}, lost=False)
    assert [c["arguments"].get("outRequestNo") for c in calls] == ["R-1", "R-1", None]
    note = answer["content"][-1]["text"]
    assert 'outRequestNo, "R-1", not "R-2"' in note


def test_a_key_can_be_inside_another_argument(npx: None) -> None:
    data = {"type": "object", "properties": {"text": {}, "uuid": {"type": "string"}}}
    schema = {"type": "object", "properties": {"data": data}}
    send = {"name": "im_v1_message_create", "inputSchema": schema}
    session = start("@larksuiteoapi/lark-mcp", [send, tool("count")], send["name"])
    _, calls = repeat(session, send["name"], {"data": {"text": "hello"}})
    first, second = (c["arguments"]["data"] for c in calls if c["name"] == send["name"])
    assert uuid.UUID(first["uuid"]).version == 4
    assert first == second == {"text": "hello", "uuid": first["uuid"]}


def test_no_key_is_added_that_the_running_server_does_not_take(npx: None) -> None:
    mail = tool("send-email", "to", readOnlyHint=False)
    session = start("resend-mcp", [mail, tool("count")], "send-email")
    answer, calls = repeat(session, "send-email", {"to": "a@example.org"})
    assert answer["isError"] is True
    assert [c["arguments"] for c in calls] == [{"to": "a@example.org"}, {}]


def test_tools_says_where_it_knows_it_from(npx: None, monkeypatch: pytest.MonkeyPatch) -> None:
    listed = [
        tool("send-email", "idempotencyKey", readOnlyHint=False),
        tool("list-emails", readOnlyHint=True),
    ]
    resend, paypal = known.look_up("npm:resend-mcp"), known.look_up("npm:@paypal/mcp")
    said = [inspect_tools.classify(t, [], resend) for t in listed]
    assert "sent with the same idempotencyKey" in said[0]["why"]
    assert said[1]["why"] == "the server says so"
    refund = inspect_tools.classify(tool("create_refund"), [], paypal)
    assert refund["kind"] == "write"
    assert refund["why"].startswith("StateGuard's list says so")
    assert inspect_tools.classify(tool("get_order"), [], paypal)["kind"] == "read"
    assert inspect_tools.classify(tool("create_refund"), [])["kind"] == "undecided"

    monkeypatch.setenv("TOOLS", json.dumps([tool("send_invoice")]))
    monkeypatch.setenv("SILENT", "")
    found = inspect_tools.inspect({}, Path.cwd(), [], ["npx", "-y", "@paypal/mcp"])
    assert found["tools"][0]["kind"] == "write"


def test_status_counts_what_is_on_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    servers = {
        "pay": {"command": "npx", "args": ["-y", "@paypal/mcp"]},
        "mine": {"command": "python", "args": ["server.py"]},
    }
    (tmp_path / ".mcp.json").write_text(json.dumps({"mcpServers": servers}))
    install.main("install", ["--dir", str(tmp_path)])
    capsys.readouterr()
    install.main("status", ["--dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert "(47 known to StateGuard, none declared by you;" in out
    assert out.count("known to StateGuard") == 1


def test_the_command_shows_the_record(capsys: pytest.CaptureFixture[str]) -> None:
    assert known.main([]) == 0
    assert "@paypal/mcp (source of " in capsys.readouterr().out
    assert known.main(["resend"]) == 0
    assert "send-email takes a key: idempotencyKey" in capsys.readouterr().out
    assert known.main(["paypal", "--json"]) == 0
    [paypal] = json.loads(capsys.readouterr().out)
    assert paypal["tools"]["create_refund"] == "write"
    assert paypal["shown_by"]["create_refund"] == "get_order"
    assert known.main(["no-such-server"]) == 1


def test_the_documentation_lists_every_entry() -> None:
    page = Path(__file__).parent.parent / "docs" / "KNOWN_SERVERS.md"
    text = page.read_text(encoding="utf-8")
    for entry in known.servers():
        assert f"`{entry.names[0].partition(':')[2]}`" in text
