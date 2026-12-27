"""Anonymous usage reports: what is sent, when, and above all when nothing is."""

from __future__ import annotations

import http.server
import json
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from stateguard import usage


class Receiver(http.server.BaseHTTPRequestHandler):
    bodies: list[Any] = []
    status = 200

    def do_POST(self) -> None:  # noqa: N802 -- the base class's name
        body = self.rfile.read(int(self.headers["Content-Length"]))
        type(self).bodies.append((self.path, json.loads(body)))
        self.send_response(type(self).status)
        self.end_headers()

    def log_message(self, *args: Any) -> None:
        pass


@pytest.fixture
def receiver() -> Iterator[type[Receiver]]:
    Receiver.bodies, Receiver.status = [], 200
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    Receiver.url = f"http://127.0.0.1:{server.server_port}"  # type: ignore[attr-defined]
    yield Receiver
    server.shutdown()


@pytest.fixture(autouse=True)
def on(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, receiver: Any) -> Path:
    for name in ("CI", "DO_NOT_TRACK", "STATEGUARD_TELEMETRY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("STATEGUARD_TELEMETRY_KEY", "test-key")
    monkeypatch.setenv("STATEGUARD_TELEMETRY_HOST", receiver.url)
    return tmp_path


def test_nothing_is_recorded_before_the_notice(receiver: Any, on: Path) -> None:
    usage.record("relay_started", {"transport": "stdio"})
    usage.send_soon(wait=5)
    assert receiver.bodies == [] and not (on / ".stateguard").exists()


def test_the_notice_is_shown_once(on: Path) -> None:
    assert usage.notice() == usage.NOTICE
    assert usage.notice() is None


def test_a_report_has_only_the_listed_fields(receiver: Any) -> None:
    usage.notice()
    usage.record("installed", {"servers_guarded": 2, "clients": ["Cursor"], "path": "/secret"})
    usage.send_soon(wait=5)
    ((path, body),) = receiver.bodies
    assert path == "/batch/" and body["api_key"] == "test-key"
    (event,) = body["batch"]
    assert set(event) == {"event", "distinct_id", "timestamp", "properties"}
    assert set(event["properties"]) == {
        "servers_guarded", "clients", "version", "python", "os",
        "$process_person_profile", "$geoip_disable",
    }  # fmt: skip
    usage.send_soon(wait=5)
    assert len(receiver.bodies) == 1  # sent once


def test_a_failed_send_waits_for_the_next(receiver: Any) -> None:
    usage.notice()
    usage.record("uninstalled", {"servers": 1})
    receiver.status = 503
    usage.send_soon(wait=5)
    assert len(usage._waiting()) == 1
    receiver.status = 200
    usage.send_soon(wait=5)
    assert usage._waiting() == []


@pytest.mark.parametrize(
    ("name", "value"),
    [("DO_NOT_TRACK", "1"), ("STATEGUARD_TELEMETRY", "off"), ("CI", "true"),
     ("STATEGUARD_TELEMETRY_KEY", "")],
)  # fmt: skip
def test_the_ways_it_is_off(
    receiver: Any, monkeypatch: pytest.MonkeyPatch, name: str, value: str
) -> None:
    usage.notice()
    usage.record("uninstalled", {"servers": 1})
    monkeypatch.setenv(name, value)
    assert usage.off_because() is not None
    usage.record("uninstalled", {"servers": 1})
    usage.send_soon(wait=5)
    assert receiver.bodies == [] and len(usage._waiting()) == 1


def test_off_and_on(receiver: Any, capsys: pytest.CaptureFixture[str]) -> None:
    usage.notice()
    usage.record("uninstalled", {"servers": 1})
    assert usage.main(["show"]) == 0
    assert '"servers": 1' in capsys.readouterr().out
    assert usage.main(["off"]) == 0
    assert usage._waiting() == [] and "you turned it off" in capsys.readouterr().out
    usage.record("uninstalled", {"servers": 1})
    assert usage._waiting() == []
    assert usage.main(["on"]) == 0
    assert "telemetry: on" in capsys.readouterr().out
    assert usage.main(["sideways"]) == 2


def test_an_unusable_home_breaks_nothing(on: Path) -> None:
    (on / ".stateguard").write_text("a file, not a folder")
    assert usage.notice() is None
    usage.record("uninstalled", {"servers": 1})
    usage.send_soon()


def test_the_built_in_key_can_only_write_events() -> None:
    assert usage.PROJECT_KEY.startswith("phc_")  # phx_ would be a personal key, with access
    assert usage.HOST == "https://eu.i.posthog.com"


def test_a_build_without_a_destination_is_off(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("STATEGUARD_TELEMETRY_KEY")
    monkeypatch.setattr(usage, "PROJECT_KEY", "")
    assert usage.off_because() == "this build has nowhere to send it"
    assert usage.notice() is None


def test_a_relay_reports_counts_and_no_names(receiver: Any, tmp_path: Path) -> None:
    usage.notice()
    script = tmp_path / "secret_server.py"
    script.write_text(
        "import sys, json\n"
        "for line in sys.stdin:\n"
        "    m = json.loads(line)\n"
        "    if 'id' in m: print(json.dumps({'jsonrpc': '2.0', 'id': m['id'],"
        " 'result': {'content': []}}), flush=True)\n"
    )
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "secret_tool", "arguments": {"a": "secret"}}}  # fmt: skip
    done = subprocess.run(
        [sys.executable, "-m", "stateguard", "guard", "--", sys.executable, str(script)],
        input=json.dumps(call) + "\n", capture_output=True, text=True, timeout=30,
    )  # fmt: skip
    assert done.returncode == 0, done.stderr
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        usage.send_soon(wait=5)
        sent = [e for _, body in receiver.bodies for e in body["batch"]]
        if any(e["event"] == "relay_stopped" for e in sent):
            break
        time.sleep(0.1)
    (stopped,) = [e for e in sent if e["event"] == "relay_stopped"]
    assert stopped["properties"]["calls"] == 1
    assert "secret" not in json.dumps(receiver.bodies)
