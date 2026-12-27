"""Rewriting one server entry and nothing else: JSON with comments, TOML, ``~/.claude.json``."""

from __future__ import annotations

import json
import threading
import time
import tomllib
from pathlib import Path
from typing import Any

import pytest

from stateguard import configs, install
from stateguard.configs import ConfigError

COMMENTED = """{
  // the team's servers
  "inputs": [],
  "servers": {
    "shop": {
      "command": "npx", // pinned below
      "args": [
        "-y",
        "shop@1.2", /* do not move */
      ],
    },
    /* one line */
    "one": { "command": "serve" },
    "far": {"type": "http", "url": "https://x.example/mcp", "headers": {"A": "b"}},
  },
}
"""

CODEX = """# mine
model = "gpt-5"

[mcp_servers.shop]
command = "npx"  # runs it
args = [
  "-y",
  "shop", # the package
]
startup_timeout_sec = 20

[mcp_servers.shop.env]
TOKEN = "a = [b] # c"

[mcp_servers."with.dot"]
command = 'serve'

[mcp_servers.far]
url = "https://x.example/mcp"
http_headers = { "Authorization" = "Bearer x" }

[mcp_servers.token]
url = "https://y.example/mcp"
bearer_token_env_var = "Y"

[[other]]
text = \"\"\"
[mcp_servers.shop]
command = "not this"
\"\"\"
"""


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.delenv("APPDATA", raising=False)
    return home


@pytest.fixture
def project(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    (project / ".git").mkdir(parents=True)
    return project


def put(path: Path, content: str | dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content if isinstance(content, str) else json.dumps(content, indent=2) + "\n")
    return path


def run(command: str, project: Path, *options: str) -> int:
    more = ["--runner", "installed"] if command == "install" else []
    return install.main(command, ["--dir", str(project), *more, *options])


def test_comments_and_layout_stay(project: Path, home: Path) -> None:
    path = put(project / ".vscode/mcp.json", COMMENTED)
    assert run("install", project) == 0
    text = path.read_text()
    for kept in ("// the team's servers", "// pinned below", "/* one line */", '"inputs": []'):
        assert kept in text
    servers = configs.load(path)["servers"]
    assert servers["shop"]["args"][-4:] == ["--", "npx", "-y", "shop@1.2"]
    assert servers["one"]["args"] == ["guard", "--", "serve"]
    assert servers["far"]["args"] == ["guard", "--", "https://x.example/mcp"]
    assert run("install", project) == 0
    assert path.read_text() == text

    assert run("uninstall", project) == 0
    assert configs.load(path) == {
        "inputs": [],
        "servers": {
            "shop": {"command": "npx", "args": ["-y", "shop@1.2"]},
            "one": {"command": "serve"},
            "far": {"type": "http", "url": "https://x.example/mcp", "headers": {"A": "b"}},
        },
    }
    assert "// the team's servers" in path.read_text()


def test_codex(project: Path, home: Path, capsys: pytest.CaptureFixture[str]) -> None:
    path = put(home / ".codex/config.toml", CODEX)
    assert run("install", project, "--user", "--json") == 0
    report = json.loads(capsys.readouterr().out)
    states = {s["name"]: s["state"] for s in report["servers"]}
    assert states == {
        "shop": "guarded",
        "with.dot": "guarded",
        "far": "guarded",
        "token": "remote",
    }
    text = path.read_text()
    for kept in ("# mine", "# runs it", 'TOKEN = "a = [b] # c"', 'command = "not this"'):
        assert kept in text
    servers = tomllib.loads(text)["mcp_servers"]
    assert servers["shop"]["args"][-4:] == ["--", "npx", "-y", "shop"]
    assert servers["shop"]["startup_timeout_sec"] == 20
    assert servers["with.dot"]["args"][-2:] == ["--", "serve"]
    assert servers["far"]["env"] == {"STATEGUARD_HEADERS": "Authorization: Bearer x"}
    assert run("tools", project, "--user", "--server", "shop", "--writes", "pay") == 0
    assert "pay" in tomllib.loads(path.read_text())["mcp_servers"]["shop"]["args"]
    assert run("uninstall", project, "--user") == 0
    assert tomllib.loads(path.read_text()) == tomllib.loads(CODEX)


@pytest.mark.parametrize(
    "text",
    [
        'mcp_servers.x = { command = "serve" }\n',
        '[mcp_servers]\nx = { command = "serve" }\n',
        '[mcp_servers]\nx.command = "serve"\n',
    ],
)
def test_toml_written_another_way_is_left_alone(
    project: Path, home: Path, text: str, capsys: pytest.CaptureFixture[str]
) -> None:
    path = put(project / ".codex/config.toml", text)
    put(project / ".mcp.json", {"mcpServers": {"ok": {"command": "serve"}}})
    assert run("install", project, "--json") == 0
    report = json.loads(capsys.readouterr().out)
    assert path.read_text() == text
    assert report["changed"] == [".mcp.json: ok"]
    assert [i["file"] for i in report["not_rewritten"]] == [".codex/config.toml"]


def test_claude_codes_own_file(
    project: Path, home: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    entry = {"type": "stdio", "command": "serve", "args": [], "env": {}}
    before = {
        "numStartups": 5,
        "mcpServers": {"everywhere": entry},
        "projects": {
            str(project): {"mcpServers": {"here": entry}, "history": ["é"]},
            "/another": {"mcpServers": {"there": entry}},
        },
    }
    path = put(home / ".claude.json", before)
    sub = project / "packages" / "a"
    sub.mkdir(parents=True)

    assert run("install", sub, "--json") == 0
    report = json.loads(capsys.readouterr().out)
    assert [s["name"] for s in report["yours"]] == ["everywhere", "here"]
    assert "install --user --json" in " ".join(report["next"])
    assert json.loads(path.read_text()) == before
    assert run("status", sub) == 0
    assert "in your own client settings, NOT guarded: everywhere" in capsys.readouterr().out

    assert run("install", sub, "--user") == 0
    after = json.loads(path.read_text())
    assert after["mcpServers"]["everywhere"]["args"][-2:] == ["--", "serve"]
    assert after["projects"][str(project)]["mcpServers"]["here"]["args"][-2:] == ["--", "serve"]
    assert after["projects"]["/another"] == before["projects"]["/another"]  # type: ignore[index]
    assert after["numStartups"] == 5
    assert not (home / ".claude.json.lock").exists()


def test_it_waits_for_claude_code_to_finish_writing(project: Path, home: Path) -> None:
    path = put(home / ".claude.json", {"mcpServers": {"a": {"command": "serve"}}})
    lock = home / ".claude.json.lock"
    lock.mkdir()

    def finish() -> None:
        time.sleep(0.4)
        put(path, {"mcpServers": {"a": {"command": "serve"}}, "new": 1})
        lock.rmdir()

    writer = threading.Thread(target=finish)
    writer.start()
    configs.save(path, [(("mcpServers",), "a", {"command": "x"})])
    writer.join()
    assert json.loads(path.read_text()) == {"mcpServers": {"a": {"command": "x"}}, "new": 1}


@pytest.mark.parametrize(
    "text",
    ["{", '{"a" 1}', '{"a": 1 "b": 2}', "{a: 1}", '{"a": 1} x', "[1]", '{"a": tru}', "", "/* x"],
)
def test_text_that_is_not_json_is_refused(tmp_path: Path, text: str) -> None:
    with pytest.raises(ConfigError):
        configs.load(put(tmp_path / "mcp.json", text))


def test_comment_marks_inside_strings_are_text(tmp_path: Path) -> None:
    text = '{"a": "http://x /* y */", // z\n "b": ["//", -1.5e3, null, true,], "c": {},}'
    want = {"a": "http://x /* y */", "b": ["//", -1500.0, None, True], "c": {}}
    assert configs.load(put(tmp_path / "mcp.json", text)) == want


def test_other_agents_configs_are_found(project: Path, home: Path) -> None:
    for place in (".roo/mcp.json", ".kiro/settings/mcp.json", ".amazonq/mcp.json"):
        put(project / place, {"mcpServers": {"a": {"command": "serve"}}})
    found = install.scan(project).servers
    assert {s.client for s in found} == {"Roo Code", "Kiro", "Amazon Q"}
    assert {s.folder for s in found} == {project}
    assert run("install", project) == 0
    assert {s.state for s in install.scan(project).servers} == {"guarded"}


@pytest.mark.parametrize("name", ["mcp.json", "with-comments.json", "config.toml"])
def test_line_ends_and_a_byte_order_mark_stay(tmp_path: Path, name: str) -> None:
    text = {
        "mcp.json": '{\n  "servers": {\n    "a": {\n      "command": "é"\n    }\n  }\n}\n',
        "with-comments.json": '{\n  // é\n  "servers": {"a": {"command": "é"}},\n}\n',
        "config.toml": '# é\n[servers.a]\ncommand = "é"\n',
    }[name]
    mark = b"" if name == "config.toml" else b"\xef\xbb\xbf"
    raw = mark + text.replace("\n", "\r\n").encode()
    path = tmp_path / name
    path.write_bytes(raw)
    configs.save(path, [(("servers",), "a", {"command": "x"})])
    assert path.read_bytes() == raw.replace('command": "é'.encode(), b'command": "x').replace(
        'command = "é'.encode(), b'command = "x'
    )
