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
            if "ANSWER" not in os.environ:
                continue
        name, first = m["params"]["name"], [c["name"] for c in calls].count(silent) == 1
        text = os.environ.get("ANSWER") if name == silent and first else None
        if name != silent and name != "count":
            text = os.environ.get("LOOK")
        r = {{"content": [{{"type": "text", "text": text or json.dumps(calls)}}]}}
        if name == os.environ.get("BUSY_ONCE") and [c["name"] for c in calls].count(name) == 1:
            r = {{"content": [{{"type": "text", "text": "Error: busy"}}], "isError": True}}
        if text == "crash":
            m, r = {{"id": m["id"]}}, {{"code": -32603, "message": "Internal server error"}}
    kind = "result" if "method" in m else "error"
    print(json.dumps({{"jsonrpc": "2.0", "id": m["id"], kind: r}}), flush=True)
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
    argv = [sys.executable, "-m", "stateguard", "guard", *options, "--", "npx", "-y"]
    session = _Session(
        argv + package.split(), {**os.environ, "TOOLS": json.dumps(tools), "SILENT": silent}
    )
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
        ("https://api.githubcopilot.com/mcp/", "program:github-mcp-server"),
        ("https://api.githubcopilot.com/mcp/x/issues/readonly", "program:github-mcp-server"),
        ("docker run -i --rm ghcr.io/github/github-mcp-server:2.4.2", "program:github-mcp-server"),
        ("/usr/local/bin/github-mcp-server stdio", "program:github-mcp-server"),
        ("npx mcp-remote https://mcp.razorpay.com/mcp", "docker:razorpay/mcp"),
        ("https://mcp.sentry.dev/mcp/acme/web?agent=1", "npm:@sentry/mcp-server"),
        ("https://mcp.paypal.com/http", "npm:@paypal/mcp"),
        ("https://mcp.monday.com/mcp", "npm:@mondaydotcomorg/monday-api-mcp"),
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
        "https://api.githubcopilot.com/other",
        "npx -y github-mcp-server",  # somebody else's package of that name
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
        assert set(entry.get("runners", [])) <= set(kinds), entry["names"]
        assert entry["version"], entry["names"]
        writes = {*entry.get("write", []), *entry.get("keys", {})}
        assert set(entry.get("shown_by", {})) <= writes, entry["names"]
        assert set(entry.get("lags", [])) <= set(entry.get("shown_by", {}).values()), entry["names"]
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


def test_a_server_that_marks_every_write_alike_is_corrected() -> None:
    github = known.look_up("url:api.githubcopilot.com/mcp")
    assert github is not None
    marked = {"readOnlyHint": False, "idempotentHint": False}
    title = github.hints("update_issue_title", marked)
    assert title is not None
    assert title["idempotentHint"] is True  # the same title again changes nothing
    assert github.hints("add_issue_comment", marked) == marked  # a second comment does


def test_a_razorpay_refund_goes_out_with_one_key() -> None:
    razorpay = known.look_up("docker:razorpay/mcp")
    assert razorpay is not None
    schema = tool("create_refund", "payment_id", "amount", "idempotency_key")["inputSchema"]
    assert razorpay.key("create_refund", schema) == "idempotency_key"
    assert razorpay.repeats("create_refund")


def test_a_server_that_marks_its_tools_gets_the_place_to_look(npx: None) -> None:
    marks = {"readOnlyHint": False, "destructiveHint": False}
    tools = [tool("add_issue_note", "note", **marks), tool("get_issue_activity", readOnlyHint=True)]
    session = start("@sentry/mcp-server", tools, "add_issue_note")
    answer, calls = repeat(session, "add_issue_note", {"note": "Fixed in 2.1"})
    assert [call["name"] for call in calls] == ["add_issue_note", "count"]
    assert "get_issue_activity" in answer["content"][0]["text"]


RUNNERS = [tool(name) for name in ("executeRead", "executeWrite", "executeDestructive")]


def test_the_tool_inside_a_runner_is_the_one_that_counts() -> None:
    atlassian = known.look_up("url:mcp.atlassian.com")
    assert atlassian is not None
    call = {"cloudId": "c1", "name": "createJiraIssue", "arguments": {"summary": "getJiraIssue"}}
    assert atlassian.runs("executeWrite", call) == "createJiraIssue"
    assert atlassian.runs("executeWrite", {**call, "name": "somethingNew"}) is None
    assert atlassian.runs("executeWrite", {**call, "other": "getJiraIssue"}) is None  # which one?
    assert atlassian.runs("createJiraIssue", call) is None
    assert atlassian.runs("executeWrite", None) is None


def test_a_write_inside_a_runner_is_named_and_so_is_the_place_to_look(npx: None) -> None:
    session = start("mcp-remote https://mcp.atlassian.com/v2/mcp", RUNNERS, "executeWrite")
    comment = {"name": "addOrEditJiraIssueComment", "arguments": {"issue": "A-1", "body": "Hi"}}
    answer, calls = repeat(session, "executeWrite", comment)
    assert [call["name"] for call in calls] == ["executeWrite", "count"]
    text = answer["content"][0]["text"]
    assert "an identical call to addOrEditJiraIssueComment" in text
    assert "use listJiraIssueComments (through executeRead)" in text
    assert answer["_meta"]["io.stateguard/lookWith"] == "listJiraIssueComments"


@pytest.mark.parametrize(
    ("reader", "goes_out"), [("listJiraIssueComments", True), ("getJiraIssue", False)]
)
def test_a_look_through_a_runner_counts_if_it_shows_the_write(
    npx: None, monkeypatch: pytest.MonkeyPatch, reader: str, goes_out: bool
) -> None:
    monkeypatch.setenv("ANSWER", NO_RESPONSE)
    session = start("mcp-remote https://mcp.atlassian.com/v2/mcp", RUNNERS, "executeWrite")
    comment = {"name": "addOrEditJiraIssueComment", "arguments": {"issue": "A-1", "body": "Hi"}}
    look = {"name": reader, "arguments": {"issue": "A-1"}}
    for name, arguments in (("executeWrite", comment), ("executeRead", look)):
        call = {"name": name, "arguments": arguments}
        assert session.request("tools/call", call, timeout=20) is not None
    _, calls = repeat(session, "executeWrite", comment, lost=False)
    assert [call["name"] for call in calls].count("executeWrite") == (2 if goes_out else 1)


@pytest.mark.parametrize("inside", ["editJiraIssue", "getJiraIssue"])
def test_a_harmless_call_inside_a_runner_is_not_held(npx: None, inside: str) -> None:
    session = start("mcp-remote https://mcp.atlassian.com/v2/mcp", RUNNERS, "executeWrite")
    _, calls = repeat(session, "executeWrite", {"name": inside, "arguments": {"issue": "A-1"}})
    assert [call["name"] for call in calls] == ["executeWrite", "executeWrite", "count"]


def test_a_runner_with_a_tool_nobody_knows_is_held_as_a_whole(npx: None) -> None:
    session = start("mcp-remote https://mcp.atlassian.com/v2/mcp", RUNNERS, "executeWrite")
    answer, calls = repeat(session, "executeWrite", {"name": "sendRocket", "arguments": {}})
    assert [call["name"] for call in calls] == ["executeWrite", "count"]
    assert "an identical call to executeWrite" in answer["content"][0]["text"]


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


#: What PayPal's server answers when PayPal's reply to it is lost: no ``isError``.
NO_RESPONSE = '{"ok":false,"code":"PAYPAL_API_NO_RESPONSE","message":"socket hang up"}'


def test_a_reply_lost_behind_the_server_is_not_taken_for_an_answer(
    npx: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANSWER", NO_RESPONSE)
    order, refund = tool("get_order", "id"), tool("create_refund", "capture_id")
    session = start("@paypal/mcp", [refund, order, tool("count")], "create_refund")
    params = {"name": "create_refund", "arguments": {"capture_id": "c1"}}
    first = session.request("tools/call", params, timeout=20)
    second, calls = repeat(session, "create_refund", {"capture_id": "c1"}, lost=False)
    assert first is not None
    said, added = (item["text"] for item in first["result"]["content"])
    assert said == NO_RESPONSE
    assert "leaves open whether create_refund ran" in added
    assert "use get_order" in added
    assert second["isError"] is True
    assert "with an error that leaves open whether it ran" in second["content"][0]["text"]
    assert "Once you have looked, StateGuard lets this same call" in second["content"][0]["text"]
    assert [c["name"] for c in calls] == ["create_refund", "count"]


@pytest.mark.parametrize(
    ("reader", "answered", "goes_out"),
    [
        ("get_order", '{"id":"o1"}', True),
        ("get_order", "Error: Request failed with status code 401", False),  # it saw nothing
        ("list_products", '{"products":[]}', False),  # shows no refund
        (None, "", False),
    ],
)
def test_once_the_agent_has_looked_it_may_call_again(
    npx: None, monkeypatch: pytest.MonkeyPatch, reader: str | None, answered: str, goes_out: bool
) -> None:
    monkeypatch.setenv("ANSWER", NO_RESPONSE)
    monkeypatch.setenv("LOOK", answered)
    tools = [tool(n) for n in ("create_refund", "get_order", "list_products", "count")]
    session = start("@paypal/mcp", tools, "create_refund")
    refund = {"name": "create_refund", "arguments": {}}
    # A look before the call says nothing about it.
    assert session.request("tools/call", {"name": "get_order", "arguments": {}}, timeout=20)
    assert session.request("tools/call", refund, timeout=20) is not None
    if reader is not None:
        assert session.request("tools/call", {"name": reader, "arguments": {}}, timeout=20)
    _, calls = repeat(session, "create_refund", {}, lost=False)
    assert [c["name"] for c in calls].count("create_refund") == (2 if goes_out else 1)


def test_a_look_in_a_search_index_settles_nothing(
    npx: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANSWER", NO_RESPONSE)
    tools = [tool("create_invoice"), tool("search_invoicing"), tool("count")]
    session = start("@paypal/mcp", tools, "create_invoice")
    for name in ("create_invoice", "search_invoicing"):
        assert session.request("tools/call", {"name": name, "arguments": {}}, timeout=20)
    answer, calls = repeat(session, "create_invoice", {}, lost=False)
    assert "Once you have looked" not in answer["content"][0]["text"]
    assert "for 120 s" in answer["content"][0]["text"]
    assert [c["name"] for c in calls].count("create_invoice") == 1


@pytest.mark.parametrize("look", [True, False])
def test_a_server_not_on_record_that_marks_its_own_tools(
    npx: None, monkeypatch: pytest.MonkeyPatch, look: bool
) -> None:
    monkeypatch.setenv("ANSWER", "Error: socket hang up")
    pay = tool("pay", readOnlyHint=False)
    tools = [pay, tool("payments", readOnlyHint=True), tool("count")]
    session = start("someone-elses-server", tools, "pay")
    assert session.request("tools/call", {"name": "pay", "arguments": {}}, timeout=20)
    if look:
        assert session.request("tools/call", {"name": "payments", "arguments": {}}, timeout=20)
    _, calls = repeat(session, "pay", {}, lost=False)
    assert [c["name"] for c in calls].count("pay") == (2 if look else 1)


def test_a_reply_lost_behind_a_keyed_server_is_asked_for_with_the_same_key(
    npx: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANSWER", "Error: timeout of 10000ms exceeded")
    mail = tool("send-email", "to", "idempotencyKey", readOnlyHint=False)
    session = start("resend-mcp", [mail, tool("count")], "send-email")
    params = {"name": "send-email", "arguments": {"to": "a@example.org"}}
    assert session.request("tools/call", params, timeout=20) is not None
    _, calls = repeat(session, "send-email", {"to": "a@example.org"}, lost=False)
    keys = [c["arguments"]["idempotencyKey"] for c in calls if c["name"] == "send-email"]
    assert len(keys) == 2
    assert keys[0] == keys[1]


@pytest.mark.parametrize(
    "answer", ['{"ok":false,"status":422,"message":"Card declined"}', '{"id":"r1"}']
)
def test_an_answer_that_settles_it_is_passed_on_as_it_came(
    npx: None, monkeypatch: pytest.MonkeyPatch, answer: str
) -> None:
    monkeypatch.setenv("ANSWER", answer)
    session = start("@paypal/mcp", [tool("create_refund"), tool("count")], "create_refund")
    params = {"name": "create_refund", "arguments": {}}
    first = session.request("tools/call", params, timeout=20)
    _, calls = repeat(session, "create_refund", {}, lost=False)
    assert first is not None
    assert first["result"] == {"content": [{"type": "text", "text": answer}]}
    assert [c["name"] for c in calls].count("create_refund") == 2


@pytest.mark.parametrize(
    ("name", "options", "sent"),
    [
        ("create_refund", (), 1),  # nobody says what it does, except its name
        ("create_refund", ("--no-hold-named",), 2),
        ("create_refund", ("--reads", "create_refund"), 2),
        ("update_refund", (), 2),  # a repeat of a change often changes nothing more
        ("refund_status", (), 2),
    ],
)
def test_a_tool_of_a_server_not_on_record_goes_by_its_name(
    npx: None, name: str, options: tuple[str, ...], sent: int
) -> None:
    session = start("someone-elses-server", [tool(name, "id"), tool("count")], name, *options)
    answer, calls = repeat(session, name, {"id": "c1"})
    assert [c["name"] for c in calls] == [name] * sent + ["count"]
    assert (answer.get("isError") is True) == (sent == 1)


@pytest.mark.parametrize(
    ("looks", "at", "own", "sent"),
    [
        ("get_order", {}, {}, 2),  # by its name it shows what happened
        ("get_order", {"id": "C1", "limit": 5}, {}, 2),
        ("get_order", {"id": "c2"}, {}, 1),  # another order, perhaps for another agent
        ("ping", {}, {}, 1),
        ("find_order", {}, {"readOnlyHint": False}, 1),  # the server says that it changes something
    ],
)
def test_after_a_look_at_a_server_that_marks_nothing_the_call_goes_out(
    npx: None,
    monkeypatch: pytest.MonkeyPatch,
    looks: str,
    at: dict[str, object],
    own: dict[str, bool],
    sent: int,
) -> None:
    monkeypatch.setenv("ANSWER", "Error executing tool create_refund")
    tools = [tool("create_refund", "id"), tool(looks, **own), tool("count_them")]
    session = start("someone-elses-server", tools, "create_refund")
    refund = {"name": "create_refund", "arguments": {"id": "c1"}}
    first = session.request("tools/call", refund, timeout=20)
    assert first is not None
    assert "leaves open whether create_refund ran" in first["result"]["content"][-1]["text"]
    assert session.request("tools/call", {"name": looks, "arguments": at}, timeout=20) is not None
    _, calls = repeat(session, "create_refund", {"id": "c1"}, lost=False)
    assert [c["name"] for c in calls].count("create_refund") == sent


@pytest.mark.parametrize("declared", [(), ("--writes", "create_refund")])
@pytest.mark.parametrize(
    ("again", "options", "sent"),
    [
        ({"id": "c1", "idempotency_key": "k2", "reason": "it broke"}, (), 1),
        ({"id": "c1", "idempotency_key": "k2"}, ("--no-hold-near",), 2),
        ({"id": "c2", "idempotency_key": "k2"}, (), 2),  # another order
    ],
)
def test_a_repeat_in_other_words_while_nobody_knows(
    npx: None,
    monkeypatch: pytest.MonkeyPatch,
    declared: tuple[str, ...],
    again: dict[str, str],
    options: tuple[str, ...],
    sent: int,
) -> None:
    monkeypatch.setenv("ANSWER", "Error executing tool create_refund")
    tools = [tool("create_refund", "id", "idempotency_key", "reason"), tool("get_order", "id")]
    session = start(
        "someone-elses-server", [*tools, tool("count")], "create_refund", *declared, *options
    )
    first = {"id": "c1", "idempotency_key": "k1", "reason": "broken"}
    assert session.request("tools/call", {"name": "create_refund", "arguments": first}, timeout=20)
    answer, calls = repeat(session, "create_refund", again, lost=False)
    assert [c["name"] for c in calls].count("create_refund") == sent
    if sent == 1:
        text = answer["content"][0]["text"]
        assert "apart from idempotency_key and reason, the two are the same" in text
        assert "Once you have looked, StateGuard lets this call through." in text


@pytest.mark.parametrize("declared", [(), ("--writes", "create_refund")])
def test_after_a_look_or_an_answer_a_call_with_another_key_goes_out(
    npx: None, monkeypatch: pytest.MonkeyPatch, declared: tuple[str, ...]
) -> None:
    monkeypatch.setenv("ANSWER", "Error executing tool create_refund")
    tools = [tool("create_refund", "id", "idempotency_key"), tool("get_order", "id"), tool("count")]
    session = start("someone-elses-server", tools, "create_refund", *declared)
    for name, key in (("create_refund", "k1"), ("get_order", None), ("create_refund", "k2")):
        arguments = {"id": "c1", **({"idempotency_key": key} if key else {})}
        assert session.request("tools/call", {"name": name, "arguments": arguments}, timeout=20)
    _, calls = repeat(session, "create_refund", {"id": "c1", "idempotency_key": "k3"}, lost=False)
    assert [c["name"] for c in calls].count("create_refund") == 3


@pytest.mark.parametrize(("order", "sent"), [("c1", 2), ("c2", 1)])
def test_a_look_that_the_relay_repeats_itself_is_still_a_look_at_one_thing(
    npx: None, monkeypatch: pytest.MonkeyPatch, order: str, sent: int
) -> None:
    monkeypatch.setenv("ANSWER", "Error executing tool create_refund")
    monkeypatch.setenv("BUSY_ONCE", "get_order")  # it only reads: asked again at once
    tools = [tool("create_refund"), tool("get_order", readOnlyHint=True), tool("count")]
    session = start("someone-elses-server", tools, "create_refund")
    for name, arguments in (("create_refund", {"id": "c1"}), ("get_order", {"id": order})):
        call = {"name": name, "arguments": arguments}
        assert session.request("tools/call", call, timeout=20) is not None
    _, calls = repeat(session, "create_refund", {"id": "c1"}, lost=False)
    names = [c["name"] for c in calls]
    assert names.count("get_order") == 2
    assert names.count("create_refund") == sent


def test_an_error_of_the_protocol_that_gives_no_reason_says_what_it_leaves_open(
    npx: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ANSWER", "crash")
    session = start("someone-elses-server", [tool("send_email"), tool("count")], "send_email")
    send = {"name": "send_email", "arguments": {}}
    first = session.request("tools/call", send, timeout=20)
    assert first is not None
    assert first["error"]["code"] == -32603
    said = "Internal server error. StateGuard: this error leaves open whether send_email ran."
    assert first["error"]["message"].startswith(said)
    _, calls = repeat(session, "send_email", {}, lost=False)
    assert [c["name"] for c in calls] == ["send_email", "count"]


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
    unknown = inspect_tools.classify(tool("create_refund"), [])
    assert (unknown["kind"], unknown["why"].partition(";")[0]) == ("write", "its name says so")
    assert inspect_tools.classify(tool("refund"), ["--no-hold-named"])["kind"] == "undecided"
    assert inspect_tools.classify(tool("get_refund"), [])["kind"] == "undecided"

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


@pytest.mark.parametrize(("key", "options", "sent"), [("k1", (), 2), ("k2", (), 1)])
def test_the_same_key_goes_through_where_the_tool_has_one(
    npx: None, monkeypatch: pytest.MonkeyPatch, key: str, options: tuple[str, ...], sent: int
) -> None:
    monkeypatch.setenv("ANSWER", "Error executing tool create_refund")
    tools = [tool("create_refund", "id", "idempotency_key"), tool("count")]
    session = start("someone-elses-server", tools, "create_refund", *options)
    first = {"name": "create_refund", "arguments": {"id": "c1", "idempotency_key": "k1"}}
    answer = session.request("tools/call", first, timeout=20)
    assert answer is not None
    text = answer["result"]["content"][-1]["text"]
    assert "You can send exactly the same call again, with the same idempotency_key" in text
    _, calls = repeat(session, "create_refund", {"id": "c1", "idempotency_key": key}, lost=False)
    assert [c["name"] for c in calls].count("create_refund") == sent
