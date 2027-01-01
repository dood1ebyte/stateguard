"""
What StateGuard did on this machine, for the person using it: ``stateguard summary``.

A guarded server (``stateguard guard``) writes one short line for each tool call to
``~/.stateguard/activity/<month>.jsonl``: when, the names of the server, the tool and the agent's
program, how the call ended and how long it took, and whether its arguments were wrong; and a line
when StateGuard stepped in or the server crashed. Never an argument, a result or an error's text.

* **It stays here.** Nothing in this folder is ever sent anywhere (``stateguard.usage`` sends counts
  of its own, and never reads these files).
* **Off** with ``STATEGUARD_ACTIVITY=off``. Months before the last one are deleted, and a month's
  file stops growing at ``LIMIT``.
* **It cannot affect a tool call.** Every failure is ignored.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import time
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from stateguard import changes, stateless
from stateguard.adapters.mcp.incidence import INVOCATION_EVENT, failed, unresolved

__all__ = ["Activity", "main", "one_line", "read", "totals"]

#: A month's file takes no more ordinary calls after this many bytes; what matters still goes in.
LIMIT = 10_000_000

#: Relay audit events that are a line of their own -> the word for it here.
_STEPS = {
    "resend_keyed": "repeat_keyed",
    "resend_same_id": "repeat_same_id",
    "reply_lost_upstream": "reply_lost",
    "server_crashed": "crashed",
    "server_restarted": "restarted",
}

#: What the relay would do with a call's arguments -> how the agent wrote them.
_WROTE = {"repair": "repaired", "refuse": "wrong", "escalate": "wrong"}

#: Why an answer never came (the relay's own words) -> for a person.
_WHY = {
    "transport_closed": "the server stopped before it answered",
    "connection_lost": "the connection broke before the answer",
    "deadline": "no answer in time",
    "answer_timeout": "no answer in time",
    "nonconformant": "the answer could not be read",
    "resent": "it answered with an error",
    "relay_stopping": "the client closed before the answer",
}
#: How the first of two identical calls stood when the second came -> for a person.
_FIRST = {
    "running": "the first is still running",
    "answered": "the first had already run",
}


def is_off() -> bool:
    """``STATEGUARD_ACTIVITY=off``: keep nothing about this machine's calls on it."""
    return os.environ.get("STATEGUARD_ACTIVITY", "").strip().lower() in ("0", "off", "false", "no")


def _folder() -> Path:
    return Path.home() / ".stateguard" / "activity"


class Activity:
    """One relay's lines. Never raises."""

    def __init__(self, command: list[str] | None = None) -> None:
        self.server = "unnamed server"
        self._command = command  # what starts the server; None once its tools were looked at
        self._stopped: dict[str, Any] = {}  # request id -> how the first of the two calls stood
        self._paused: dict[str, Any] = {}  # request id -> what changed about the tool it calls
        self._about: dict[str, dict[str, Any]] = {}  # request id -> more for its line
        self._client: dict[str, str] = {}
        self._off = is_off()
        if not self._off:
            with contextlib.suppress(Exception):
                self._forget_old_months()

    @staticmethod
    def _forget_old_months() -> None:
        first = datetime.now().replace(day=1)
        keep = {first.strftime("%Y-%m"), (first - timedelta(days=1)).strftime("%Y-%m")}
        for path in _folder().glob("????-??.jsonl"):
            if path.stem not in keep:
                path.unlink(missing_ok=True)

    def named(self, answer: Mapping[str, Any]) -> None:
        """Learn the server's name from its answer to ``initialize``, or, without one, to any."""
        self.server = stateless.server_name(answer) or self.server

    def client(self, info: Any) -> None:
        """The agent's program, from what it says of itself."""
        name = info.get("name") if isinstance(info, Mapping) else None
        if isinstance(name, str) and name.strip():
            self._client = {"client": name.strip()[:80]}

    def note(self, event: str, fields: Mapping[str, Any]) -> None:
        """An audit event of the relay, if it is one a person would want to know about."""
        if event == "resend_held":  # its invocation record follows, and says only "not sent"
            self._stopped[repr(fields.get("id"))] = (
                fields.get("earlier"),
                fields.get("differs") is not None,
            )
        elif event == "instructions_changed":
            self._write(what="instructions_changed")
        elif event == "tool_paused":
            self._paused[repr(fields.get("id"))] = {
                "changed": fields.get("changed"),
                **({"locked": True} if fields.get("locked") else {}),
            }
        elif event == "call" and fields.get("proposal") in _WROTE:
            self._about[repr(fields.get("id"))] = {"wrote": _WROTE[fields["proposal"]]}
        elif event == "repair_fallback":  # the server did not take the repaired call either
            self._about[repr(fields.get("id"))] = {"wrote": "wrong"}
        elif event == INVOCATION_EVENT and fields.get("tool") is not None:
            about = self._about.pop(repr(fields["id"]), {})
            how = str(fields.get("resolution"))
            changed = self._paused.pop(repr(fields["id"]), None)
            if changed is not None:
                self._write(tool=fields["tool"], how="paused", **changed)
                return
            first, near = self._stopped.pop(repr(fields["id"]), (None, False))
            if first is not None:
                more = {"near": True} if near else {}
                self._write(tool=fields["tool"], how="repeat_stopped", first=first, **more)
                return
            faults = fields.get("faults") or []
            if faults:
                about["why"] = str(faults[0])
            if fields.get("tool_error"):
                about["error"] = True
            self._write(tool=fields["tool"], how=how, ms=fields.get("ms"), **about)
        elif event == "answer_fixed":
            what = "answer_in_words" if fields.get("how") == "as_error" else "answer_fixed"
            self._write(what=what, tool=fields.get("tool"))
        elif event in _STEPS:
            if event == "reply_lost_upstream":
                self._about.setdefault(repr(fields.get("id")), {})["lost"] = True
            about = {"tool": fields.get("tool"), "first": fields.get("earlier")}
            self._write(what=_STEPS[event], **{k: v for k, v in about.items() if v is not None})

    def listed(self, tools: list[Any]) -> None:
        """The server's tools. Only the first list counts: some servers add tools as they run."""
        command, self._command = self._command, None
        if self._off or command is None:
            return
        with contextlib.suppress(Exception):
            found = changes.since_last_time(command, self.server, tools)
            if found is not None:
                self._write(what="tools_changed", **found)

    def _write(self, **fields: Any) -> None:
        if self._off:
            return
        with contextlib.suppress(Exception):
            now = datetime.now().astimezone()
            path = _folder() / f"{now:%Y-%m}.jsonl"
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            full = path.exists() and path.stat().st_size > LIMIT
            if full and fields.get("how") in ("answered", "answered_error"):
                return
            who = self._client if "how" in fields else {}
            line = {"t": now.isoformat(timespec="seconds"), "server": self.server, **who, **fields}
            # One write, so that relays writing at once do not mix their lines.
            with open(path, "ab", buffering=0) as out:
                out.write(json.dumps(line).encode() + b"\n")


# -- reading it --------------------------------------------------------------------------------


def read(days: float, *, every_call: bool = False) -> Iterator[dict[str, Any]]:
    """
    The lines of the last *days*, oldest first. *every_call*: only as long as each call left one,
    to work out a share (of a full month's file, what was written before it was full).
    """
    since = time.time() - days * 86400
    for path in sorted(_folder().glob("????-??.jsonl")):
        size = 0
        with contextlib.suppress(OSError), open(path, encoding="utf-8") as lines:
            for raw in lines:
                size += len(raw)
                if every_call and size > LIMIT:
                    break
                with contextlib.suppress(ValueError, KeyError, TypeError):
                    line = json.loads(raw)
                    when = datetime.fromisoformat(line["t"])
                    if when.timestamp() >= since:
                        yield {**line, "server": str(line["server"])}


def _kind(line: Mapping[str, Any]) -> str:
    """Which column of the summary a line counts in."""
    if "what" in line:
        return str(line["what"])
    how = str(line.get("how"))
    if how in ("answered", "answered_error"):
        return "answered"
    if how.startswith("recovered"):
        again = line.get("why") == "resent" and (line.get("error") or how != "recovered")
        return "answered" if again else "recovered"  # the same error twice recovered nothing
    if how == "paused" and line.get("locked"):
        return "not_locked"
    if how in ("repeat_stopped", "paused"):
        return how
    if unresolved(how):
        return "outcome_unknown"
    return "not_run" if failed(how) else "answered"


def totals(days: float) -> dict[str, Counter[str]]:
    """Counts per server: ``calls`` and each kind of line."""
    out: dict[str, Counter[str]] = defaultdict(Counter)
    for line in read(days):
        out[line["server"]][_kind(line)] += 1
        out[line["server"]]["off_form"] += str(line.get("what")).startswith("answer_")
        if "how" in line:
            out[line["server"]]["calls"] += 1
            out[line["server"]]["repaired"] += line.get("wrote") == "repaired"
    return dict(out)


def _told(line: Mapping[str, Any]) -> str | None:
    """What StateGuard did or saw, in a sentence; None for an ordinary answered call."""
    kind = _kind(line)
    if kind == "tools_changed":
        return changes.told(line)
    if kind == "paused":
        what = ", and ".join(map(str, line.get("changed") or ["changed"]))
        return f"paused, because the server changed the tool: it {what} ('stateguard approve')"
    if kind == "not_locked":
        what = ", and ".join(map(str, line.get("changed") or ["is not in stateguard.lock"]))
        return f"not sent, because the tool {what} ('stateguard lock')"
    if kind == "answered":
        return "repaired a call that was written wrong" if line.get("wrote") == "repaired" else None
    why = _WHY.get(str(line.get("why")), "no answer came")
    first = _FIRST.get(str(line.get("first")), "the first may have run")
    repeat = "a repeat in other words" if line.get("near") else "an identical repeat"
    return {
        "repeat_stopped": f"stopped {repeat}, because {first}",
        "reply_lost": "its error left open whether it ran; told the agent that it may have run",
        "repeat_keyed": "sent a repeat on with the first call's key, so the provider runs it once",
        "repeat_same_id": "let a repeat through, because it has the first call's id and the tool "
        "says that it does an id only once",
        "outcome_unknown": f"{why}; told the agent that it may have run",
        "not_run": "it never reached the server; told the agent that it did not run",
        "recovered": f"{why}; asked again safely and got the answer",
        "answer_fixed": "its answer did not have the promised form; put it in that form",
        "answer_in_words": "its answer did not have the promised form; passed it on as text and "
        "told the agent that the tool did run",
        "instructions_changed": "the server changed its general instructions; the agent goes on "
        "seeing the approved ones ('stateguard approve')",
        "crashed": "the server crashed",
        "restarted": "started the server again",
    }.get(kind)


def one_line(days: int = 7) -> str | None:
    """The last days in a line, or None when nothing ran."""
    total: Counter[str] = Counter()
    for counts in totals(days).values():
        total += counts
    if not total:
        return None
    seen = [
        f"{total[kind]} {words}"
        for kind, words in (
            ("repeat_stopped", "repeat(s) stopped"),
            ("repeat_keyed", "repeat(s) made safe with a key"),
            ("paused", "to a changed tool paused ('stateguard approve' shows it)"),
            ("not_locked", "not as in stateguard.lock and not sent ('stateguard lock' shows why)"),
            ("outcome_unknown", "with an unknown outcome"),
            ("reply_lost", "answered with an error that hid a lost reply"),
            ("recovered", "recovered"),
            ("repaired", "written wrong and repaired"),
            ("off_form", "with an answer that was not as promised"),
            ("crashed", "server crash(es)"),
            (
                "instructions_changed",
                "start(s) with changed general instructions, kept from the "
                "agent ('stateguard approve' shows them)",
            ),
            ("tools_changed", "change(s) to a server's tools ('stateguard changes' shows them)"),
        )
        if total[kind]
    ]
    return f"Last {days} days here: " + ", ".join([f"{total['calls']} tool calls", *seen]) + "."


_COLUMNS = (
    ("calls", "calls"),
    ("answered", "answered"),
    ("repaired", "repaired"),
    ("recovered", "recovered"),
    ("outcome_unknown", "unknown"),
    ("not_run", "not run"),
    ("reply_lost", "replies lost"),
    ("repeat_stopped", "repeats stopped"),
    ("repeat_keyed", "repeats keyed"),
    ("paused", "paused"),
    ("off_form", "answers fixed"),
    ("crashed", "crashes"),
)


def _plain(text: object, width: int) -> str:
    return "".join(c for c in str(text) if c.isprintable())[:width]


def main(argv: list[str]) -> int:
    """``stateguard summary [--days N] [--json]``."""
    parser = argparse.ArgumentParser(
        prog="stateguard summary",
        description="What StateGuard did for the servers it guards on this machine. Read from "
        "~/.stateguard/activity, which holds names, times and outcomes, and never leaves here.",
        allow_abbrev=False,
    )
    parser.add_argument("--days", type=int, default=7, help="How far back (default: 7).")
    parser.add_argument("--last", type=int, default=20, help="How many events (default: 20).")
    parser.add_argument("--json", action="store_true", help="Machine-readable output.")
    args = parser.parse_args(argv)
    counts = totals(args.days)
    events = [(line, told) for line in read(args.days) if (told := _told(line)) is not None]
    shown = events[-args.last :] if args.last > 0 else []
    if args.json:
        happened = [{**line, "told": told} for line, told in shown]
        report = {"days": args.days, "servers": counts, "events": happened}
        print(json.dumps(report, indent=1))
        return 0
    if not counts:
        print(f"No tool calls through StateGuard on this machine in the last {args.days} days.")
        print("'stateguard install' guards this project's servers; 'stateguard status' lists them.")
        return 0
    print(f"The last {args.days} days on this machine\n")
    print(f"  {'server':24s}" + "".join(f"{title:>{len(title) + 2}s}" for _, title in _COLUMNS))
    for server, count in sorted(counts.items(), key=lambda one: -one[1]["calls"]):
        count = Counter(count) + Counter(paused=count["not_locked"])
        cells = "".join(f"{count[kind]:>{len(title) + 2}d}" for kind, title in _COLUMNS)
        print(f"  {_plain(server, 24):24s}{cells}")
    if not events:
        print("\nEvery call was answered, so StateGuard only watched.")
        return 0
    more = f", the last {len(shown)} of {len(events)}" if len(shown) < len(events) else ""
    print(f"\nWhere it mattered{more}:\n")
    for line, told in shown:
        when = datetime.fromisoformat(line["t"]).strftime("%d %b %H:%M")
        what = f"{_plain(line['server'], 24)} {_plain(line.get('tool') or '', 40)}".strip()
        print(f"  {when}  {what}: {_plain(told, 600)}")
    return 0
