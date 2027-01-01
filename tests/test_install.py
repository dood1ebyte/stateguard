"""``stateguard install|status|tools|uninstall|guard``: every MCP server of a project, guarded."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from stateguard import install, usage
from stateguard.bridge import expand
from stateguard.inspect_tools import classify

ROOT = Path(__file__).resolve().parents[1]

#: A stdlib MCP server: its first "pay" is recorded and never answered.
SERVER = """
import json, sys
paid = 0
TOOLS = [
    {"name": "pay", "inputSchema": {"type": "object"}, "annotations": {"readOnlyHint": False}},
    {"name": "next", "inputSchema": {"type": "object"}, "annotations": {"destructiveHint": True}},
    {"name": "book", "description": "Book it.",
     "inputSchema": {"type": "object", "properties": {"idempotencyKey": {"type": "string"}}}},
]
for line in sys.stdin:
    m = json.loads(line)
    if "id" not in m or "method" not in m:
        continue
    if m["method"] == "initialize":
        r = {"protocolVersion": "2025-06-18", "capabilities": {"tools": {}},
             "serverInfo": {"name": "shop", "version": "1"}}
    elif m["method"] == "tools/list":
        r = {"tools": TOOLS}
    else:
        if m["params"]["name"] == "pay":
            paid += 1
            if paid == 1:
                continue
        r = {"content": [{"type": "text", "text": f"{m['params']['name']} ran, paid {paid}"}]}
    print(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}), flush=True)
"""


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "home"
    folder.mkdir()
    monkeypatch.setenv("HOME", str(folder))
    monkeypatch.setenv("USERPROFILE", str(folder))
    monkeypatch.setenv("STATEGUARD_TELEMETRY", "off")
    return folder


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "project"
    root.mkdir()
    (root / "server.py").write_text(SERVER)
    _write(
        root / ".mcp.json",
        {
            "mcpServers": {
                "shop": {
                    "type": "stdio",
                    "command": sys.executable,
                    "args": [str(root / "server.py"), "--", "${X:-y}"],
                    "env": {"TOKEN": "${TOKEN}"},
                },
                "far": {"type": "http", "url": "https://example.com/mcp"},
            },
            "other": [1],
        },
    )
    return root


def _write(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n")


def _read(path: Path) -> Any:
    return json.loads(path.read_text())


def _run(command: str, root: Path, *args: str) -> int:
    extra = ["--runner", "installed"] if command == "install" else []
    return install.main(command, ["--dir", str(root), *extra, *args])


def _json(capsys: pytest.CaptureFixture[str]) -> Any:
    return json.loads(capsys.readouterr().out)


def test_install_guards_and_uninstall_restores(project: Path) -> None:
    before = _read(project / ".mcp.json")
    assert _run("install", project) == 0
    after = _read(project / ".mcp.json")
    shop = after["mcpServers"]["shop"]
    parts = install.split_guard([shop["command"], *shop["args"]])
    assert parts is not None
    was = before["mcpServers"]["shop"]
    assert parts[2] == [was["command"], *was["args"]]
    assert shop["env"] == was["env"] and shop["type"] == "stdio"
    assert after["mcpServers"]["far"] == before["mcpServers"]["far"] and after["other"] == [1]
    assert _run("uninstall", project) == 0
    assert _read(project / ".mcp.json") == before


def test_a_second_install_changes_nothing(project: Path) -> None:
    _run("install", project)
    once = (project / ".mcp.json").read_bytes()
    _run("install", project)
    assert (project / ".mcp.json").read_bytes() == once


def test_a_dry_run_changes_nothing_and_says_what_it_would(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = (project / ".mcp.json").read_bytes()
    assert _run("install", project, "--dry-run", "--json") == 0
    assert _json(capsys)["changed"] == [".mcp.json: shop"]
    assert (project / ".mcp.json").read_bytes() == before


def test_an_older_pin_moves_up_and_a_newer_one_stays(
    project: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(install.stateguard, "__version__", "0.10.0")

    def after(pin: str) -> str:
        args = ["--from", pin, "stateguard", "guard", "--writes", "a", "--", "node", "s.js"]
        _write(project / ".mcp.json", {"mcpServers": {"s": {"command": "uvx", "args": args}}})
        capsys.readouterr()
        _run("status", project)
        told = capsys.readouterr().out
        assert ("runs version 0.9.1" in told) == ("Run 'install' again" in told) == ("0.9" in pin)
        _run("install", project)
        assert "runs version" not in capsys.readouterr().out
        got = _read(project / ".mcp.json")["mcpServers"]["s"]["args"]
        assert got[2:] == args[2:]
        return str(got[1])

    assert after("sguard==0.9.1") == "sguard==0.10.0"
    assert after("sguard==0.11.0") == "sguard==0.11.0"
    assert after("git+https://example.com/x") == "git+https://example.com/x"


def test_every_kind_of_place_is_found(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    entry = {"command": "npx", "args": ["-y", "x"]}
    _write(project / "apps/a/.cursor/mcp.json", {"mcpServers": {"c": entry}})
    _write(project / ".vscode/mcp.json", {"servers": {"v": entry}, "inputs": []})
    _write(project / "node_modules/x/.mcp.json", {"mcpServers": {"dep": entry}})
    _write(project / ".gemini/settings.json", {"theme": "x"})
    (project / "b/.vscode").mkdir(parents=True)
    commented = '{\n  // ours\n  "servers": {}\n}\n'
    (project / "b/.vscode/mcp.json").write_text(commented)
    (project / "b/.cursor").mkdir()
    (project / "b/.cursor/mcp.json").write_text("{ nonsense")
    (project / ".codex").mkdir()
    (project / ".codex/config.toml").write_text("[mcp_servers.x]\n")
    (project / "agent.py").write_text(
        "from mcp import StdioServerParameters\n"
        "# StdioServerParameters(command='x')\n"
        "a = StdioServerParameters(command='python')\n"
        + "\n" * 6
        + "b = StdioServerParameters(\n    command='stateguard', args=['guard'])\n"
    )
    (project / "a.ts").write_text("const t = new StreamableHTTPClientTransport(u)\n")
    (project / "b.ts").write_text("const t = new StdioClientTransport({command: 'x'})\n")
    assert _run("install", project, "--json") == 0
    report = _json(capsys)
    assert {(s["name"], s["state"]) for s in report["servers"]} == {
        ("shop", "guarded"),
        ("far", "remote"),
        ("c", "guarded"),
        ("v", "guarded"),
        ("x", "remote"),
    }
    assert [i["file"] for i in report["not_rewritten"]] == ["b/.cursor/mcp.json"]
    assert (project / "b/.vscode/mcp.json").read_text() == commented
    assert {(c["file"], c["line"], c["kind"]) for c in report["in_code"]} == {
        ("agent.py", 3, "starts"),
        ("a.ts", 1, "connects"),
        ("b.ts", 1, "starts"),
    }
    steps = " ".join(report["next"])
    assert "agent.py:3" in steps and "far" in steps and "b/.cursor/mcp.json" in steps
    python, other = (s for s in report["next"] if s.startswith("This code starts"))
    assert "agent.py:3" in python and "from stateguard import guarded" in python
    assert "b.ts:1" in other
    assert "--writes a,b --reads c,d -- <the command it runs now>" in other


def test_status_check_fails_while_something_is_open(project: Path) -> None:
    assert _run("status", project) == 0
    assert _run("status", project, "--check") == 1
    data = _read(project / ".mcp.json")
    del data["mcpServers"]["far"]
    _write(project / ".mcp.json", data)
    _run("install", project)
    assert _run("status", project, "--check") == 0


def test_user_configs_only_when_asked(project: Path, home: Path) -> None:
    mine = home / ".cursor" / "mcp.json"
    _write(mine, {"mcpServers": {"m": {"command": "node"}}})
    _run("install", project)
    assert _read(mine) == {"mcpServers": {"m": {"command": "node"}}}
    _run("install", project, "--user")
    assert "guard" in _read(mine)["mcpServers"]["m"]["args"]
    _run("uninstall", project, "--user")
    assert _read(mine) == {"mcpServers": {"m": {"command": "node"}}}


@pytest.mark.skipif(sys.platform == "win32", reason="symlinks need rights on Windows")
def test_a_symlinked_config_stays_one_and_keeps_its_mode(project: Path, tmp_path: Path) -> None:
    real = tmp_path / "real.json"
    (project / ".mcp.json").rename(real)
    real.chmod(0o600)
    (project / ".mcp.json").symlink_to(real)
    _run("install", project)
    assert (project / ".mcp.json").is_symlink()
    assert real.stat().st_mode & 0o777 == 0o600 and "guard" in real.read_text()


@pytest.mark.parametrize("text", ["[]", '{"mcpServers": []}', "\xff\xfe", ""])
def test_a_config_of_another_shape_is_reported_not_touched(project: Path, text: str) -> None:
    path = project / ".mcp.json"
    path.write_bytes(text.encode("latin-1"))
    assert _run("install", project) == 0
    assert path.read_bytes() == text.encode("latin-1")


def test_declarations_are_merged_into_the_config(project: Path) -> None:
    _run("install", project)

    def options() -> list[str]:
        shop = _read(project / ".mcp.json")["mcpServers"]["shop"]
        parts = install.split_guard([shop["command"], *shop["args"]])
        assert parts is not None
        return parts[1]

    assert _run("tools", project, "--server", "shop", "--writes", "book,x", "--reads", "find") == 0
    assert options() == ["--writes", "book,x", "--reads", "find"]
    assert _run("tools", project, "--server", "shop", "--reads", "x", "--key", "book=key") == 0
    assert options() == ["--reads", "find,x", "--write-key", "book=key"]


@pytest.mark.parametrize(
    "args",
    [
        ("--writes", "a"),
        ("--server", "nobody", "--writes", "a"),
        ("--server", "shop", "--writes", "a", "--reads", "a"),
        ("--server", "shop", "--key", "a=k", "--reads", "a"),
        ("--server", "shop", "--key", "a"),
    ],
)
def test_a_wrong_declaration_changes_nothing(project: Path, args: tuple[str, ...]) -> None:
    _run("install", project)
    before = (project / ".mcp.json").read_bytes()
    assert _run("tools", project, *args) == 2
    assert (project / ".mcp.json").read_bytes() == before


def test_tools_starts_the_server_and_sorts_its_tools(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run("install", project)
    capsys.readouterr()
    assert _run("tools", project, "--json") == 0
    (shop,) = _json(capsys)["servers"]
    assert {t["name"]: t["kind"] for t in shop["tools"]} == {
        "pay": "write",
        "next": "write",
        "book": "write",  # by its name
    }
    assert shop["tools"][2]["possible_key"] == "idempotencyKey"
    assert shop["tools"][2]["why"].startswith("its name says so")


def test_a_server_that_does_not_start_is_an_error_not_a_crash(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(project / ".mcp.json", {"mcpServers": {"s": {"command": "no-such-program-here"}}})
    _run("install", project)
    capsys.readouterr()
    assert _run("tools", project, "--json") == 1
    assert "did not start" in _json(capsys)["servers"][0]["error"]


@pytest.mark.parametrize(
    ("hints", "options", "kind"),
    [
        ({"readOnlyHint": True, "destructiveHint": True}, [], "read"),
        ({"readOnlyHint": False}, [], "write"),
        ({"destructiveHint": True}, [], "write"),
        ({"readOnlyHint": False, "idempotentHint": True}, [], "repeatable"),
        ({"destructiveHint": False}, [], "undecided"),
        ({}, [], "undecided"),
        ({"readOnlyHint": True}, ["--writes", "t"], "write"),
        ({"destructiveHint": True}, ["--reads", "t"], "read"),
        ({}, ["--write-key", "t=k"], "write"),
    ],
)
def test_classify(hints: dict[str, bool], options: list[str], kind: str) -> None:
    assert classify({"name": "t", "annotations": hints}, options)["kind"] == kind


def test_expand() -> None:
    env = {"A": "1"}
    assert expand("${A} ${env:A} ${B:-2} ${B} $A", env) == "1 1 2 ${B} $A"


class Client:
    """A guarded server, spoken to over raw stdio."""

    def __init__(self, project: Path, *options: str) -> None:
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "stateguard", "guard", *options, "--",
             sys.executable, str(project / "server.py")],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )  # fmt: skip
        self.send(1, "initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={})
        self.answer()
        self.send(None, "notifications/initialized")
        self.send(2, "tools/list")
        self.answer()

    def send(self, ident: int | None, method: str, **params: Any) -> None:
        message = {"jsonrpc": "2.0", "method": method, "params": params}
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(message | ({"id": ident} if ident else {})) + "\n")
        self.proc.stdin.flush()

    def answer(self) -> Any:
        assert self.proc.stdout is not None
        return json.loads(self.proc.stdout.readline())

    def close(self) -> str:
        return self.proc.communicate(timeout=20)[1]


def test_guard_holds_a_repeat_of_an_unanswered_write_only(project: Path) -> None:
    client = Client(project)
    client.send(3, "tools/call", name="pay", arguments={"id": 1})  # never answered
    client.send(4, "tools/call", name="pay", arguments={"id": 1})
    held = client.answer()
    assert held["id"] == 4 and held["result"]["isError"] is True
    assert "Not sent" in held["result"]["content"][0]["text"]
    client.send(5, "tools/call", name="pay", arguments={"id": 2})  # another payment goes through
    assert "paid 2" in client.answer()["result"]["content"][0]["text"]
    for ident in (6, 7):  # answered each time, so doing it again is the client's decision
        client.send(ident, "tools/call", name="next", arguments={})
        assert "next ran" in client.answer()["result"]["content"][0]["text"]
    assert client.close() == ""  # nothing on stderr: clients show it as an error


def test_guard_holds_a_declared_write_even_after_its_answer(project: Path) -> None:
    client = Client(project, "--writes", "next", "--reads", "pay")
    client.send(3, "tools/call", name="next", arguments={})
    assert "next ran" in client.answer()["result"]["content"][0]["text"]
    client.send(4, "tools/call", name="next", arguments={})
    assert client.answer()["result"]["isError"] is True
    client.close()


@pytest.mark.parametrize(
    ("args", "text"),
    [
        ((), "server's own command after --"),
        (("--",), "server's own command after --"),
        (("--writes", "a", "--reads", "a", "--", "x"), "both a read and a write: a"),
        (("--write-key", "a", "--", "x"), "TOOL=ARGUMENT"),
    ],
)
def test_guard_usage_errors(args: tuple[str, ...], text: str) -> None:
    done = subprocess.run(
        [sys.executable, "-m", "stateguard", "guard", *args], capture_output=True, text=True
    )
    assert done.returncode == 2 and text in done.stderr


@pytest.mark.parametrize(
    "program",
    ["stateguard", "/opt/bin/stateguard", r"C:\Python\Scripts\stateguard.EXE", "StateGuard.exe"],
)
def test_its_own_command_is_recognised_wherever_it_is(program: str) -> None:
    argv = [program, "guard", "--writes", "a", "--", "npx", "shop"]
    assert install.split_guard(argv) == (argv[:2], ["--writes", "a"], ["npx", "shop"])
    assert install.split_guard(["other.exe", *argv[1:]]) is None


def test_the_defaults_give_way_to_the_options_given() -> None:
    argv = install.guard_options(["--audit", "log", "--hold-resends", "5", "--", "node", "--", "x"])
    assert "--no-audit" not in argv
    assert argv[-6:-3] == ["--hold-resends", "5", "--"]
    assert Path(argv[-3]).stem == "node"  # Windows: where node.exe is, if it is installed
    assert argv[-2:] == ["--", "x"]


def test_notice_is_not_shown_when_telemetry_is_off(project: Path, home: Path) -> None:
    _run("install", project)
    assert not (home / ".stateguard").exists()
    assert usage.off_because() == "STATEGUARD_TELEMETRY is off"


def test_servers_reached_by_url(project: Path, capsys: pytest.CaptureFixture[str]) -> None:
    headers = {"Authorization": "Bearer ${TOKEN}", "X-A": "b: c"}
    claude = {
        "token": {"type": "http", "url": "https://api.example.com/mcp", "headers": headers},
        "here": {"type": "http", "url": "http://localhost:8000/mcp", "env": {"A": "1"}},
        "open": {"type": "http", "url": "https://docs.example.com/mcp"},
        "old": {"type": "sse", "url": "http://localhost:8000/sse"},
        "login": {"type": "http", "url": "https://x.example.com/mcp", "oauth": {"clientId": "i"}},
    }
    cursor = {"c": {"url": "https://c.example.com/mcp", "headers": {"K": "${env:K}"}, "x": True}}
    gemini = {
        "g": {"httpUrl": "http://127.0.0.1:1/mcp", "timeout": 5},
        "gs": {"url": "http://127.0.0.1:1/sse"},
    }
    files = {".mcp.json": claude, ".cursor/mcp.json": cursor, ".gemini/settings.json": gemini}
    before = {name: {"mcpServers": servers} for name, servers in files.items()}
    for name, data in before.items():
        _write(project / name, data)
    assert _run("install", project, "--json") == 0
    report = _json(capsys)
    guarded = {s["name"] for s in report["servers"] if s["state"] == "guarded"}
    assert guarded == {"token", "here", "old", "c", "g", "gs"}
    token = _read(project / ".mcp.json")["mcpServers"]["token"]
    assert token["args"][-2:] == ["--", "https://api.example.com/mcp"] and "url" not in token
    assert "TOKEN" not in " ".join(token["args"])  # never in the command line
    assert token["env"] == {"STATEGUARD_HEADERS": "Authorization: Bearer ${TOKEN}\nX-A: b: c"}
    old = _read(project / ".mcp.json")["mcpServers"]["old"]
    assert old["env"] == {"STATEGUARD_TRANSPORT": "sse"} and "type" not in old
    steps = " ".join(report["next"])
    assert "not guarded: open." in steps
    assert "login (its config has sign-in settings of the client's own)" in steps

    assert _run("install", project, "--url-server", "open", "--url-server", "login") == 0
    after = _read(project / ".mcp.json")["mcpServers"]
    assert "command" in after["open"] and "command" not in after["login"]
    assert _run("install", project, "--url-server", "typo") == 2

    assert _run("uninstall", project, "--server", "open") == 0
    assert "command" in _read(project / ".mcp.json")["mcpServers"]["token"]
    assert _run("uninstall", project) == 0
    assert {name: _read(project / name) for name in files} == before


def test_status_says_how_many_tools_are_declared(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _run("install", project)
    capsys.readouterr()
    _run("status", project)
    assert "(none declared by you; 'stateguard tools' shows the rest)" in capsys.readouterr().out
    _run("tools", project, "--server", "shop", "--writes", "pay,next", "--key", "book=k")
    capsys.readouterr()
    _run("status", project, "--json")
    assert next(s for s in _json(capsys)["servers"] if s["name"] == "shop")["declared"] == 3


def test_the_steps_name_the_uvx_dependency(
    project: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["--dir", str(project), "--runner", "uvx", "--package", "sguard==9", "--json"]
    assert install.main("install", args) == 0
    steps = " ".join(_json(capsys)["next"])
    assert "now need 'uvx'" in steps and "pinned to sguard==9" in steps
