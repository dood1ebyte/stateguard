"""``--fix-answers``: an answer that breaks the tool's promise reaches the agent all the same."""

from __future__ import annotations

import copy
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from stateguard import activity
from stateguard.answers import fitted
from stateguard.trial import _Session

SCHEMA = {
    "type": "object",
    "properties": {
        "id": {"type": "string"},
        "amount": {"type": "number"},
        "count": {"type": "integer"},
        "done": {"type": "boolean"},
        "note": {"type": "string"},
        "state": {"enum": ["open", "closed"]},
        "maybe": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "lines": {"type": "array", "items": {"$ref": "#/$defs/line"}},
    },
    "required": ["id"],
    "$defs": {
        "line": {
            "type": "object",
            "properties": {"sku": {"type": "string"}, "n": {"type": "integer"}},
            "required": ["sku"],
            "additionalProperties": False,
        }
    },
}


def answer(structured: Any = None, text: str | None = "done", **more: Any) -> dict[str, Any]:
    content = [] if text is None else [{"type": "text", "text": text}]
    given = {} if structured is None else {"structuredContent": structured}
    return {"content": content, **given, **more}


def texts(result: dict[str, Any]) -> list[str]:
    return [block["text"] for block in result["content"]]


@pytest.mark.parametrize(
    "good",
    [
        {"id": "a"},
        {"id": "a", "amount": 1, "count": 2.0, "done": False, "maybe": None, "state": "open"},
        {"id": "a", "extra": None, "lines": [{"sku": "x", "n": 1}]},
    ],
)
def test_a_good_answer_is_left_alone(good: dict[str, Any]) -> None:
    assert fitted("pay", SCHEMA, answer(good)) is None


@pytest.mark.parametrize(
    ("given", "want", "at"),
    [
        ({"id": "a", "amount": "25.00"}, {"id": "a", "amount": 25.0}, "amount"),
        ({"id": 7}, {"id": "7"}, "id"),
        ({"id": "a", "count": "3"}, {"id": "a", "count": 3}, "count"),
        ({"id": "a", "done": "True"}, {"id": "a", "done": True}, "done"),
        ({"id": "a", "note": None}, {"id": "a"}, "note"),
        ({"id": "a", "state": None}, {"id": "a"}, "state"),
        ({"id": "a", "maybe": 5}, {"id": "a", "maybe": "5"}, "maybe"),
        (
            {"id": "a", "lines": '[{"sku": "x"}]'},
            {"id": "a", "lines": [{"sku": "x"}]},
            "lines",
        ),
        (
            {"id": "a", "lines": [{"sku": "x", "n": "2", "new": 1}]},
            {"id": "a", "lines": [{"sku": "x", "n": 2}]},
            "lines[0].n",
        ),
    ],
)
def test_only_the_form_changes(given: Any, want: Any, at: str) -> None:
    result = answer(given)
    before = copy.deepcopy(result)
    found = fitted("pay", SCHEMA, result)
    assert found is not None and result == before
    assert (found.how, found.at[0]) == ("form", at)
    assert found.result["structuredContent"] == want
    assert json.loads(texts(found.result)[-1]) == given  # as the server said it
    assert "isError" not in found.result


@pytest.mark.parametrize(
    ("given", "at"),
    [
        ({"amount": 5}, "id"),
        ({"id": None}, "id"),
        ({"id": "a", "state": "lost"}, "state"),
        ({"id": "a", "amount": "a lot"}, "amount"),
        ({"id": "a", "amount": "1e999"}, "amount"),
        ({"id": "a", "count": "007"}, "count"),
        ({"id": "a", "count": 2.5}, "count"),
        ({"id": "a", "lines": [None]}, "lines[0]"),
        ([1, 2], "<root>"),
    ],
)
def test_what_cannot_be_mended_is_said_in_words(given: Any, at: str) -> None:
    found = fitted("pay", SCHEMA, answer(given))
    assert found is not None and (found.how, found.at) == ("as_error", (at,))
    assert found.result["isError"] is True and "structuredContent" not in found.result
    first, *_, last = texts(found.result)
    assert first.startswith("StateGuard: pay did run") and at in first
    assert json.loads(last) == given


def test_the_answer_that_is_only_there_as_text() -> None:
    found = fitted("pay", SCHEMA, answer(text='{"id": "a", "amount": "5"}'))
    assert found is not None and found.how == "form"
    assert found.result["structuredContent"] == {"id": "a", "amount": 5}
    for text in ("It is done.", '{"amount": 5}', "[1]", "{broken", "[" * 100_000):
        found = fitted("pay", SCHEMA, answer(text=text))
        assert found is not None and found.how == "as_error"
        assert texts(found.result)[1:] == [text]
    null = {**answer(), "structuredContent": None}
    found = fitted("pay", SCHEMA, null)
    assert found is not None and "structuredContent" not in found.result


def test_two_texts_that_could_be_it_are_not_guessed_between() -> None:
    two = [{"type": "text", "text": '{"id": "a"}'}, {"type": "text", "text": '{"id": "b"}'}]
    found = fitted("pay", SCHEMA, {"content": two})
    assert found is not None and found.how == "as_error"


def test_an_error_stays_one_and_is_not_hidden() -> None:
    assert fitted("pay", SCHEMA, answer(isError=True)) is None
    assert fitted("pay", SCHEMA, answer({"id": "a"}, isError=True)) is None
    found = fitted("pay", SCHEMA, answer({"code": "no_funds"}, "No.", isError=True))
    assert found is not None and found.how == "error" and found.result["isError"] is True
    assert texts(found.result) == ["No.", '{"code": "no_funds"}']


@pytest.mark.parametrize(
    ("result", "content"),
    [
        ({"content": "ok"}, ["ok"]),
        ({"content": {"type": "text", "text": "ok"}}, ["ok"]),
        ({"content": {"n": 1}}, ['{"n": 1}']),
        ({"status": "ok"}, ['{"status": "ok"}']),
        ({"structuredContent": {"n": 1}}, ['{"n": 1}']),
        ({}, []),
        ({"content": None, "_meta": {}}, []),
    ],
)
def test_content_is_always_a_list(result: dict[str, Any], content: list[str]) -> None:
    found = fitted("pay", None, result)
    assert found is not None and found.how == "form" and texts(found.result) == content


def test_what_is_not_an_answer_yet_is_left_alone() -> None:
    assert fitted("pay", SCHEMA, {"resultType": "input_required"}) is None
    assert fitted("pay", SCHEMA, {"task": {"taskId": "1"}}) is None
    assert fitted("pay", SCHEMA, "text") is None


@pytest.mark.parametrize(
    "rule",
    [
        {"allOf": [{"type": "string"}]},
        {"$ref": "https://example.com/other.json"},
        {"$ref": "#/$defs/none"},
        {"type": "number", "minimum": 100},
        {"type": "number", "multipleOf": 7},
        {"not": {"type": "number"}},
        {"type": "decimal"},
        {"anyOf": [{"$ref": "#/$defs/none"}, {"type": "string"}]},
        {"anyOf": [{"type": "string"}], "properties": {}},
        {"$ref": "#/properties/value"},
        {"anyOf": [{"$ref": "#/properties/value"}, {"type": "string"}]},
        True,
    ],
)
def test_a_rule_that_is_not_read_breaks_nothing(rule: Any) -> None:
    schema = {"type": "object", "properties": {"value": rule}, "$defs": {}}
    assert fitted("pay", schema, answer({"value": 5})) is None


def test_a_schema_without_end() -> None:
    schema = {"type": "object", "properties": {"in": {"$ref": "#"}, "n": {"type": "integer"}}}
    value: dict[str, Any] = {"n": "1"}
    for _ in range(200):
        value = {"in": value}
    fitted("pay", schema, answer(value))  # ends
    found = fitted("pay", schema, answer({"in": {"in": {"n": "1"}}}))
    assert found is not None and found.result["structuredContent"] == {"in": {"in": {"n": 1}}}


def test_a_schema_that_would_take_too_long_is_given_up() -> None:
    lists = {"type": "array", "items": {"$ref": "#/$defs/any"}}
    schema = {
        "type": "object",
        "properties": {"value": {"$ref": "#/$defs/any"}},
        "$defs": {"any": {"anyOf": [dict(lists), dict(lists), dict(lists), {"type": "string"}]}},
    }
    value: Any = 5
    for _ in range(30):
        value = [value]
    began = time.thread_time()  # not the clock: a busy machine makes that many times as long
    assert fitted("pay", schema, answer({"value": value})) is None
    assert time.thread_time() - began < 10


SERVER = """
import json, sys
OUT = {"type": "object", "properties": {"amount": {"type": "number"}}, "required": ["amount"]}
GIVES = {"text": {"amount": "5"}, "lost": {}, "good": {"amount": 5}}
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m:
        continue
    if m["method"] == "initialize":
        r = {"protocolVersion": "VERSION", "capabilities": {"tools": {}},
             "serverInfo": {"name": "shop", "version": "1"}}
    elif m["method"] == "tools/list":
        r = {"tools": [{"name": "pay", "inputSchema": {"type": "object"}, "outputSchema": OUT,
                        "annotations": {"readOnlyHint": False}}]}
    else:
        given = GIVES[m["params"]["arguments"]["how"]]
        r = {"content": [{"type": "text", "text": "paid"}], "structuredContent": given}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
"""


def _pay(tmp_path: Path, *options: str, version: str = "2025-06-18") -> dict[str, Any]:
    (tmp_path / "server.py").write_text(SERVER.replace("VERSION", version), encoding="utf-8")
    command = [sys.executable, "-m", "stateguard", "guard", *options, "--", sys.executable]
    session = _Session([*command, str(tmp_path / "server.py")], dict(os.environ))
    assert session.hello("test", "1", 20) is not None
    assert session.request("tools/list", {}, 20) is not None
    got = {}
    for how in ("text", "lost", "good"):
        said = session.request("tools/call", {"name": "pay", "arguments": {"how": how}}, 20)
        assert said is not None
        got[how] = said["result"]
    session.close(20)
    return got


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(name, str(tmp_path / "home"))
    monkeypatch.delenv("STATEGUARD_ACTIVITY", raising=False)


def test_through_a_guarded_server(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    got = _pay(tmp_path)
    assert got["text"]["structuredContent"] == {"amount": 5}
    assert got["lost"]["isError"] is True
    assert got["good"] == {"content": [{"type": "text", "text": "paid"}]} | {
        "structuredContent": {"amount": 5}
    }
    activity.main([])
    out = capsys.readouterr().out
    assert "pay: its answer did not have the promised form; put it in that form" in out
    assert "told the agent that the tool did run" in out


@pytest.mark.parametrize("option", ["--no-fix-answers", "--shadow"])
def test_switched_off(tmp_path: Path, option: str) -> None:
    got = _pay(tmp_path, option)
    assert got["text"]["structuredContent"] == {"amount": "5"}
    assert got["lost"]["structuredContent"] == {} and "isError" not in got["lost"]


def test_clients_from_before_the_promise_do_not_check_it(tmp_path: Path) -> None:
    assert "isError" not in _pay(tmp_path, version="2025-03-26")["lost"]
