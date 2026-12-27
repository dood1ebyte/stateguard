"""
Anonymous usage reports: how many people use StateGuard, on what, and whether it does anything.

What is sent is ``FIELDS`` below and nothing else: a random id made on this machine, versions, and
counts. Never a tool's name, an argument, a result, a server's name or command, a file path, or
anything that identifies a person or a project. ``record`` drops any field not listed.

* **Nothing is sent before the notice.** Commands a person or their agent runs (``install``,
  ``status``) print it once per machine; a relay started by a client never sends anything on a
  machine where nobody has seen it.
* **Off** with ``stateguard telemetry off``, ``STATEGUARD_TELEMETRY=off`` or ``DO_NOT_TRACK=1``.
  Always off in CI.
* **It cannot affect a tool call.** Reports are files in ``~/.stateguard/usage`` that a background
  thread posts with a short timeout; every failure is ignored, and nothing is printed.

``stateguard telemetry show`` prints the reports waiting to be sent, exactly as they would go.
A build with no destination (``PROJECT_KEY`` empty) records and sends nothing.
"""

from __future__ import annotations

import contextlib
import json
import os
import platform
import sys
import threading
import time
import urllib.request
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import stateguard

__all__ = ["FIELDS", "main", "notice", "off_because", "record", "send_soon"]

#: Where reports go: a PostHog project (its key only allows writing events). Empty: nowhere.
PROJECT_KEY = "phc_ppjWBRKMP2FuuhC4toTufj2xQSqoeTu9garMGj4HWYQc"
HOST = "https://eu.i.posthog.com"

#: Every event and every field that may be in it, besides the ones ``record`` adds itself.
FIELDS: dict[str, frozenset[str]] = {
    "installed": frozenset(
        {"servers_guarded", "servers_remote", "servers_unguarded", "in_code", "clients"}
    ),
    "uninstalled": frozenset({"servers"}),
    "relay_started": frozenset({"transport"}),
    "relay_stopped": frozenset(
        {"transport", "minutes", "calls", "held", "keyed", "outcome_unknown", "server_restarts"}
    ),
}

NOTICE = (
    "StateGuard sends anonymous usage counts (its version, your operating system, how many "
    "servers and calls it guards), so we know whether it helps. It never sends tool names, "
    "arguments, results, server names or file paths. See them: stateguard telemetry show. "
    "Turn it off: stateguard telemetry off (or DO_NOT_TRACK=1)."
)

_QUEUE_LIMIT = 200


def _folder() -> Path:
    return Path.home() / ".stateguard"


def _destination() -> tuple[str, str]:
    env = os.environ
    return env.get("STATEGUARD_TELEMETRY_HOST", HOST), env.get(
        "STATEGUARD_TELEMETRY_KEY", PROJECT_KEY
    )


def _state() -> dict[str, Any]:
    try:
        data = json.loads((_folder() / "telemetry.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, RuntimeError):
        return {}
    return data if isinstance(data, dict) else {}


def _save_state(state: dict[str, Any]) -> None:
    folder = _folder()
    folder.mkdir(parents=True, exist_ok=True)
    temporary = folder / f"telemetry.{uuid.uuid4().hex}"
    temporary.write_text(json.dumps(state), encoding="utf-8")
    os.replace(temporary, folder / "telemetry.json")


def off_because() -> str | None:
    """Why nothing is recorded or sent, or None when it is on."""
    env = os.environ
    if env.get("DO_NOT_TRACK", "").strip().lower() not in ("", "0", "false"):
        return "DO_NOT_TRACK is set"
    if env.get("STATEGUARD_TELEMETRY", "").strip().lower() in ("0", "off", "false", "no"):
        return "STATEGUARD_TELEMETRY is off"
    if env.get("CI", "").strip().lower() not in ("", "0", "false"):
        return "this is a CI run"
    if _state().get("off") is True:
        return "you turned it off"
    if not _destination()[1]:
        return "this build has nowhere to send it"
    return None


def notice() -> str | None:
    """The notice, the first time on this machine (reports start from here); else None."""
    with contextlib.suppress(Exception):
        state = _state()
        if off_because() is None and "id" not in state:
            _save_state({**state, "id": str(uuid.uuid4())})
            return NOTICE
    return None


def record(event: str, fields: Mapping[str, Any]) -> None:
    """Keep one report for the next ``send_soon``. Never raises."""
    with contextlib.suppress(Exception):
        identity = _state().get("id")
        if identity is None or off_because() is not None:
            return
        report = {
            "event": event,
            "distinct_id": identity,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "properties": {
                **{k: v for k, v in fields.items() if k in FIELDS[event]},
                "version": stateguard.__version__,
                "python": f"{sys.version_info.major}.{sys.version_info.minor}",
                "os": platform.system(),
                # PostHog: no person record, no place looked up from the address.
                "$process_person_profile": False,
                "$geoip_disable": True,
            },
        }
        queue = _folder() / "usage"
        queue.mkdir(parents=True, exist_ok=True)
        if len(list(queue.iterdir())) >= _QUEUE_LIMIT:
            return
        name = uuid.uuid4().hex
        (queue / f"{name}.part").write_text(json.dumps(report), encoding="utf-8")
        os.replace(queue / f"{name}.part", queue / f"{name}.json")


def _waiting() -> list[Path]:
    try:
        return sorted((_folder() / "usage").glob("*.json"))
    except (OSError, RuntimeError):
        return []


def _send() -> None:
    """Post what is waiting. A report is claimed by renaming it, so two relays never send one."""
    host, key = _destination()
    for path in (_folder() / "usage").glob("*.sending"):
        with contextlib.suppress(OSError):  # its process ended while it was sending
            if time.time() - path.stat().st_ctime > 60:
                os.replace(path, path.with_suffix(".json"))
    claimed: list[Path] = []
    reports = []
    for path in _waiting():
        mine = path.with_suffix(".sending")
        try:
            os.replace(path, mine)
            claimed.append(mine)
            reports.append(json.loads(mine.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    if not reports:
        return
    try:
        body = json.dumps({"api_key": key, "batch": reports}).encode()
        request = urllib.request.Request(
            f"{host}/batch/", data=body, headers={"Content-Type": "application/json"}
        )
        with urllib.request.urlopen(request, timeout=3) as answer:
            answer.read()
    except Exception:  # noqa: BLE001 -- offline, blocked, refused: they wait for the next time
        for mine in claimed:
            with contextlib.suppress(OSError):
                os.replace(mine, mine.with_suffix(".json"))
        return
    for mine in claimed:
        with contextlib.suppress(OSError):
            mine.unlink()


def _send_quietly() -> None:
    with contextlib.suppress(Exception):
        _send()


def send_soon(*, wait: float = 0) -> None:
    """Send what is waiting on a background thread, giving it at most *wait* seconds here."""
    with contextlib.suppress(Exception):
        if "id" not in _state() or off_because() is not None or not _waiting():
            return
        thread = threading.Thread(target=_send_quietly, daemon=True)
        thread.start()
        thread.join(timeout=wait)


def relay_started(transport: str) -> None:
    record("relay_started", {"transport": transport})
    send_soon()


def relay_stopped(transport: str, seconds: float, tally: Mapping[str, int]) -> None:
    """Counts of what one relay did; sent by whatever StateGuard process runs next."""
    record(
        "relay_stopped",
        {
            "transport": transport,
            "minutes": round(seconds / 60),
            "calls": tally.get("tool_call", 0),
            "held": tally.get("resend_held", 0),
            "keyed": tally.get("resend_keyed", 0),
            "outcome_unknown": tally.get("outcome_unknown", 0),
            "server_restarts": tally.get("server_restarted", 0),
        },
    )


def main(argv: list[str]) -> int:
    """``stateguard telemetry [status|show|on|off]``."""
    what = argv[0] if argv else "status"
    if len(argv) > 1 or what not in ("status", "show", "on", "off"):
        print("usage: stateguard telemetry [status|show|on|off]", file=sys.stderr)
        return 0 if what in ("-h", "--help") else 2
    try:
        if what in ("on", "off"):
            state = {k: v for k, v in _state().items() if k != "off"}
            if what == "off":
                state["off"] = True
                for path in _waiting():
                    path.unlink(missing_ok=True)
            _save_state(state)
    except OSError as exc:
        print(f"stateguard telemetry: {exc}", file=sys.stderr)
        return 2
    if what == "show":
        for path in _waiting():
            with contextlib.suppress(OSError, ValueError):
                print(json.dumps(json.loads(path.read_text(encoding="utf-8")), indent=1))
        print(f"{len(_waiting())} report(s) waiting to be sent", file=sys.stderr)
        return 0
    first = notice()
    why_not = off_because()
    print(f"telemetry: off ({why_not})" if why_not else "telemetry: on")
    if first:
        print(first)
    return 0
