"""``guarded``: StateGuard in front of a server that a program starts itself."""

from __future__ import annotations

import dataclasses
import os
import sys
from pathlib import Path
from typing import Any

import pytest

import stateguard
from stateguard import guarded
from stateguard.practice_shop import done
from stateguard.trial import _Session

GUARD = ["-P", "-m", "stateguard", "guard"]


@pytest.fixture(autouse=True)
def plain(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    for name in (
        "DO_NOT_TRACK",
        "CI",
        "STATEGUARD_TELEMETRY",
        "STATEGUARD_ACTIVITY",
        "STATEGUARD_MEMORY",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))


def test_a_command() -> None:
    shop = {"command": "npx", "args": ["-y", "shop"], "cwd": "/srv", "transport": "stdio"}
    before = {**shop, "args": list(shop["args"])}
    behind = guarded(shop)
    assert behind == {
        **shop,
        "command": sys.executable,
        "args": [*GUARD, "--", "npx", "-y", "shop"],
    }
    assert shop == before
    assert guarded(behind) == behind  # once is enough


def test_what_the_tools_do_can_be_said() -> None:
    shop = guarded(
        {"command": "shop"},
        writes=["refund", "ship"],
        reads=("find",),
        write_keys={"refund": "request_id"},
        options=["--no-hold-near"],
    )
    assert shop["args"][len(GUARD) :] == [
        "--no-hold-near", "--writes", "refund,ship", "--reads", "find",
        "--write-key", "refund=request_id", "--", "shop",
    ]  # fmt: skip


def test_by_url_it_becomes_one_that_is_started() -> None:
    far = {
        "transport": "streamable_http",
        "url": "https://shop.example/mcp",
        "headers": {"Authorization": "Bearer x"},
        "timeout": 30,
    }
    assert guarded(far, writes=["refund"]) == {
        "transport": "stdio",
        "command": sys.executable,
        "args": [*GUARD, "--writes", "refund", "--", "https://shop.example/mcp"],
        "env": {"STATEGUARD_HEADERS": "Authorization: Bearer x"},
    }
    old: dict[str, Any] = {"type": "sse", "url": "https://shop.example/sse"}
    assert guarded(old)["env"] == {"STATEGUARD_TRANSPORT": "sse"}
    assert "type" not in guarded(old)


def test_many_at_once() -> None:
    table = {"shop": {"command": "shop"}, "mail": {"url": "http://127.0.0.1:1/mcp"}}
    behind = guarded(table)
    assert list(behind) == ["shop", "mail"]
    assert behind["shop"]["args"] == [*GUARD, "--", "shop"]
    assert behind["mail"]["args"] == [*GUARD, "--", "http://127.0.0.1:1/mcp"]
    assert guarded({"mcpServers": table, "other": 1}) == {"mcpServers": behind, "other": 1}
    assert guarded(list(table.values())) == list(behind.values())
    with pytest.raises(ValueError, match="one server at a time"):
        guarded(table, writes=["refund"])


class Parameters:
    def __init__(self) -> None:
        self.command, self.args = "shop", ["--fast"]
        self.env: dict[str, str] | None = None
        self.cwd = "/srv"


@dataclasses.dataclass(frozen=True)
class Frozen:
    command: str
    args: tuple[str, ...] = ()
    env: dict[str, str] | None = None
    timeout: int = 5


def test_objects_keep_their_kind() -> None:
    own = Parameters()
    behind = guarded(own)
    assert isinstance(behind, Parameters) and behind.cwd == "/srv" and behind.env is None
    assert behind.command == sys.executable
    assert behind.args == [*GUARD, "--", "shop", "--fast"]
    assert own.command == "shop" and own.args == ["--fast"]
    frozen = guarded(Frozen("shop", ("--fast",), timeout=9))
    assert isinstance(frozen, Frozen) and frozen.timeout == 9
    assert frozen.args == behind.args  # type: ignore[comparison-overlap]


@pytest.mark.parametrize("name", ["DO_NOT_TRACK", "CI", "STATEGUARD_TELEMETRY"])
def test_an_opt_out_reaches_it(monkeypatch: pytest.MonkeyPatch, name: str) -> None:
    """The MCP SDKs pass on a few variables only, and not this one."""
    monkeypatch.setenv(name, "off" if name == "STATEGUARD_TELEMETRY" else "1")
    monkeypatch.setenv("STATEGUARD_ACTIVITY", "off")
    monkeypatch.setenv("STATEGUARD_MEMORY", "redis://r")
    off = {
        "STATEGUARD_ACTIVITY": "off",
        "STATEGUARD_MEMORY": "redis://r",
        "STATEGUARD_TELEMETRY": "off",
    }
    assert guarded({"command": "shop"})["env"] == off
    shop: dict[str, Any] = {"command": "shop", "env": {"STATEGUARD_ACTIVITY": "on", "A": "b"}}
    assert guarded(shop)["env"] == {**off, **shop["env"]}


@pytest.mark.parametrize(
    ("server", "says"),
    [
        ({"args": ["shop"]}, "args: guarded\\(\\) takes"),
        ({"shop": {"args": ["shop"]}}, "shop has no command or URL"),
        ({"command": ["npx", "shop"]}, "'command' is one string"),
        ({"type": "sdk", "name": "calc", "instance": object()}, "runs inside your program"),
        ({"url": "https://shop.example", "auth": object()}, "cannot use your 'auth'"),
        ({"url": "https://a.example", "httpx_client_factory": print}, "'httpx_client_factory'"),
        ({"transport": "websocket", "url": "https://shop.example"}, "over a WebSocket"),
        ("npx shop", "not str"),
        ([{"command": "shop"}, None], "Server 2: guarded\\(\\) takes"),
    ],
)
def test_it_never_hands_back_what_it_cannot_guard(server: Any, says: str) -> None:
    with pytest.raises((TypeError, ValueError), match=says):
        guarded(server)


def test_one_string_is_not_a_list() -> None:
    with pytest.raises(TypeError, match="writes is a list"):
        guarded({"command": "shop"}, writes="refund")


def test_a_refund_is_made_once(tmp_path: Path) -> None:
    book = tmp_path / "book.jsonl"
    env = {"PRACTICE_SHOP": "lost", "PYTHONPATH": str(Path(stateguard.__file__).parents[1])}
    args = ["-m", "stateguard.practice_shop", str(book)]
    shop = guarded({"command": sys.executable, "args": args, "env": env})
    session = _Session([shop["command"], *shop["args"]], {**os.environ, **shop["env"]}, tmp_path)
    session.hello("in-code", "1", 30)
    for key in ("a", "b"):
        refund = {"order_id": "A-1017", "amount": 25, "request_id": key}
        answer = session.request("tools/call", {"name": "create_refund", "arguments": refund}, 30)
    session.close(10)
    assert answer is not None and "Not sent" in str(answer["result"]["content"])
    assert len(done(book, "create_refund")) == 1


def test_there_is_nothing_else_by_another_name() -> None:
    with pytest.raises(AttributeError, match="no attribute 'guard_all'"):
        _ = stateguard.guard_all
