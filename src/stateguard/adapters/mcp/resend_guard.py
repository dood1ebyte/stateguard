"""
Holding a client's own re-send of a write that may already have run (``--hold-resends``).

The relay never re-sends an uncertain write on its own. A client can: it times out, or is told
"failed" by a toolkit that gave up waiting, and sends the same call again as a new request. To the
relay that is a new request, so without this guard it is forwarded, and a refund or a payment can
run twice. In layer 1 of the double-take harness (benchmarks/double-take) every duplicate was of
this kind.

With ``--hold-resends SECONDS`` the relay keeps, for each tool the operator declared
``non_idempotent`` in ``--effects``, the calls it let through. A new call identical to one of them
is **not sent** while that earlier call:

* is still running (pending or sent, no answer yet), or
* finished less than SECONDS ago, in any way that may have run it: answered (success or error:
  a toolkit's "failed" can come back for a refund that went through) or resolved "outcome
  unknown".

An earlier call the relay answered itself (refused, not sent) never ran, and holds nothing back.
Neither does one the server answered with a question to the user (``resultType:
"input_required"``): the client goes on with it by sending the same call again, now with the
user's reply. That call is then the one that counts; a keyed tool gets the same key for both.
A call the client cancelled (``notifications/cancelled``) counts as ended at the cancellation, its
outcome unknown: the client has given up on it, so the window starts then. Without that, a call
whose answer never arrives would hold identical calls for as long as the relay runs
(benchmarks/lost-response).

The held call is answered at once, marked ``not_sent``: it certainly did not execute, and the
message names the earlier request. What the client does next is its own decision, made knowing that
the first one may have run. By default the answer is a JSON-RPC error, which no client can take for
a success. Some clients raise that as an exception and stop (oncecall's check does,
benchmarks/oncecall); with ``--held-as tool-error`` it is a tool result with ``isError: true``
instead, which the model reads like any other tool error. Its ``_meta`` carries the same fields.

Identical means the same tool and the same arguments, compared as canonical JSON. An entry in the
effects file may list argument paths to leave out of the comparison, for a field that a client
changes on every try without changing the action (Square's ``idempotency_key``, a request id)::

    {"tools": [{"name": "make_api_request", "effect": "non_idempotent",
                "resend_ignore": ["request.idempotency_key"]}]}

A tool whose provider deduplicates on an argument can name it, and is then **keyed** instead of
held::

    {"tools": [{"name": "issue_refund", "effect": "non_idempotent",
                "resend_key": "idempotency_key"}]}

An identical call inside the window is not held: it is sent on with the same value in that
argument as the earlier call (the relay mints one, a UUID, for a first call that carries
none, and keeps a client's own). The provider then decides once: a call that ran is answered
with its original result, one that never ran is made now. If the repeat came with a value of its
own, the answer says which one was sent instead (``with_note``). A relay cannot tell those two apart
(a lost answer and a call that never arrived look the same from here); the provider can. In
agent-crashtest (benchmarks/agent-crashtest), holding lost every refund whose first call never
ran.

The guard's calls are kept in memory, so a relay that restarts forgets them. With ``--hold-record
FILE`` they are also kept in a file, and count for the relay started next, and for others running
on the same file (``stateguard.adapters.mcp.hold_record``). If the file fails while the relay runs,
the guard goes on in memory and says so in the audit log. This is what stops the most common double
of all (benchmarks/restarted-job): a job is stopped after its refund went out and started again, and
the new agent has no way to know of the first.

With ``--hold-hinted`` the guard also covers tools the operator declared nothing for, when the
server itself annotates them as writes (``hinted_write``). A hint is weaker than a declaration, so
the rule is narrower: an identical call is held only while nobody can know what the earlier one
did. That is while it has **no answer** (still running, cancelled by the client, or resolved
"outcome unknown"), or when its answer is an error that leaves it open: the service's own reply was
lost, or no reason is given (``lost_reply``). Once the earlier call has ended, looking settles it:
when the client has called a tool that shows what the call did, and got an answer, the repeat goes
through (``looked``). A look that names another thing (order 43, where the call was about 42) does
not count: agents that work beside each other share one relay. Any other answer settles it too, so
an agent that clicks "Next" twice is not stopped. A client that gave up silently and re-sends after
the late answer arrived is not caught; declaring the tool catches it. ``--hold-named`` adds the
tools that nobody says anything about, but whose name says that they make something
(``stateguard.names``), under the same rule.

For the calls of other relay processes (``--hold-record``) the rule differs in two points. A job is
often started again after minutes, so where looking settles it, a call nobody saw answered counts
for ``LOOK_WINDOW``. And the new session does not know what the last one was told, so an answered
call counts too, if the tool is on record as one that does the same thing again (``repeats``) and
the answer was not an error.
With ``--known`` such a tool may also be known to take a key (``stateguard.known``): a repeat is
then keyed instead of held, in the same narrower case.

A repeat of such an undeclared call is let through when it carries the same id as the first and the
tool itself says that it does an id only once ("Idempotency key", ``near.promised``): the service
then answers with the first result, and the agent can finish. An operator's declaration is stronger
than what the server says, so a declared tool needs ``resend_key`` for that.

With ``--hold-near`` a call also counts as a repeat when it is not identical but does the same as an
earlier one: another request id, another wording of the reason (``stateguard.near``). That is a
guess where "identical" is none, so the rule is the narrower one for every tool, declared or not:
only while nobody can know what the earlier call did, or for a call of another relay process. A
look ends it, for a declared tool too. The message names the fields that differ.

The cost of holding is stated plainly: a call that really is meant to run twice with the same
arguments within the window is held too (keyed, the provider answers it with the first result).
That is why the guard is off by default, applies only to declared ``non_idempotent`` tools, and
is bounded by its window.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from stateguard.adapters.mcp.hold_record import HoldRecord, RecordedCall, TurnLostError
from stateguard.adapters.mcp.jsonrpc import (
    JSONRPC_VERSION,
    PROTOCOL_VERSION_META_KEY,
    RESULT_TYPE_SINCE,
)
from stateguard.adapters.mcp.ledger import ExecutionState, Invocation

if TYPE_CHECKING:
    from stateguard.adapters.mcp.shared_record import SharedRecord

__all__ = [
    "HELD_AS",
    "Held",
    "Keyed",
    "ResendGuard",
    "held_back_response",
    "held_response",
    "hinted_write",
    "with_doubt",
    "resend_ignore_paths",
    "resend_keys",
    "safe_again",
]

#: How a held call is answered (``--held-as``); the first is the default.
HELD_AS = ("protocol-error", "tool-error")

#: What a record raises when it fails: a file, or one that computers share.
_RECORD_ERRORS = (sqlite3.Error, OSError)

#: How long a call that another relay never saw answered holds back an undeclared repeat, when the
#: client can end that by looking (or the repeat is keyed). Seconds.
LOOK_WINDOW = 3600.0

#: How many different calls are remembered before those that no longer count are looked for.
SWEEP_FROM = 256

#: The largest answer kept for a client that had given up on it.
LATE_ANSWER_BYTES = 256 * 1024
#: How long an answered call is kept in mind: a cancellation may have crossed its answer.
CROSSING_SECONDS = 10.0

_RUNNING = (ExecutionState.PENDING, ExecutionState.SENT)
_ENDED = (ExecutionState.COMPLETED, ExecutionState.UNKNOWN)


@dataclass(frozen=True)
class Held:
    """Why a call was held back: the earlier, identical call it would repeat."""

    tool: str
    earlier_id: Any
    #: "running", "answered", "unknown", "cancelled" (by the client, outcome unknown), "late"
    #: (answered after the client had cancelled it) or "interrupted" (its relay stopped before an
    #: answer, outcome unknown; ``--hold-record``).
    earlier: str
    #: Seconds since the earlier call ended; None while it is still running.
    ended_ago: float | None
    window: float
    #: Let through by another relay process, or by this one before a restart.
    other_relay: bool = False
    #: What both calls name (``stateguard.names.things``): a look at another thing settles nothing.
    names: Mapping[str, frozenset[str]] = field(default_factory=dict, repr=False)
    #: "late": the answer that the client no longer waited for (``first_answer``).
    answer: dict[str, Any] | None = field(default=None, repr=False)
    #: Not identical, but it does the same (``--hold-near``): the arguments that differ.
    differs: tuple[str, ...] | None = None
    #: When it ended, on the guard's clock: "how long ago" is older by the time it is read.
    ended_at: float | None = field(default=None, compare=False, repr=False)
    #: Not held after all: both carry this id, and the tool says that it does an id only once.
    same_id: str | None = None

    def message(self, look_with: str | None = None, *, until_looked: bool = False) -> str:
        """
        What the agent is told. *look_with* names the tool that shows what the first call did;
        *until_looked*: once the agent has looked, the call goes through (``ResendGuard.looked``).
        """
        if self.earlier == "running":
            what = "is still running"
            if self.other_relay:
                what = "was still running when its relay last reported"
        elif self.earlier == "unknown":
            what = f"ended {self.ended_ago:.0f} s ago with its outcome unknown"
        elif self.earlier == "cancelled":
            what = f"was cancelled by the client {self.ended_ago:.0f} s ago, its outcome unknown"
        elif self.earlier == "interrupted":
            what = f"was cut off {self.ended_ago:.0f} s ago before it was answered"
        elif self.earlier == "doubtful":
            ago = f"{self.ended_ago:.0f} s ago"
            what = f"was answered {ago} with an error that leaves open whether it ran"
        elif self.earlier == "late":
            what = f"was answered {self.ended_ago:.0f} s ago, after the client had given up on it"
        else:
            what = f"was answered {self.ended_ago:.0f} s ago"
        if self.differs is not None:
            return self._near_message(what, look_with, until_looked=until_looked)
        where = ", in another session or before a restart" if self.other_relay else ""
        so = "so it may already have run."
        then = "Check what the first call did before sending it again."
        if look_with:
            then = look_first(look_with, "the first call")
        elif until_looked:
            then = "Find out with a tool that only reads whether the first call ran."
        if self.earlier == "answered" and self.other_relay:
            so = "so it has most likely been done, perhaps by this same job before a restart."
            if look_with:
                then = f"To see what the first call did, use {look_with}."
        said = (
            f"Not sent: an identical call to {self.tool} (request {self.earlier_id!r}{where}) "
            f"{what}, {so} This request did not execute."
        )
        if until_looked:  # no time is named: agents took "for 60 minutes, or ..." for an hour's ban
            return (
                f"{said} {then} Once you have looked, StateGuard lets this same call through, so "
                "send it again if it is still to be done."
            )
        return (
            f"{said} StateGuard holds identical calls to this tool for {self.window:g} s so the "
            f"action does not run twice. {then}"
        )

    def _near_message(self, what: str, look_with: str | None, *, until_looked: bool) -> str:
        """What the agent is told when the two calls are not identical, but do the same."""
        but = "the two are only written differently"
        if self.differs:
            but = f"apart from {' and '.join(self.differs)}, the two are the same"
        where = ", in another session or before a restart" if self.other_relay else ""
        then = "Find out what it did"
        if look_with:
            then = f"Use {look_with} to find out what it did"
        elif until_looked:
            then = "Find out what it did with a tool that only reads"
        if until_looked:
            way = "Once you have looked, StateGuard lets this call through."
        elif self.ended_ago is None:
            way = "If this is meant as a second one, send it again once the first is answered."
        else:
            left = max(1.0, self.window - self.ended_ago)
            way = f"If this is meant as a second one, send it again in {left:.0f} s."
        return (
            f"Not sent: this call to {self.tool} does the same as an earlier one (request "
            f"{self.earlier_id!r}{where}): {but}. The earlier one {what}, so it may already have "
            f"run. This request did not execute. {then} before you send this again. {way}"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "earlier_id": self.earlier_id,
            "earlier": self.earlier,
            "ended_ago_s": None if self.ended_ago is None else round(self.ended_ago, 3),
            "window_s": self.window,
            **({"differs": list(self.differs)} if self.differs is not None else {}),
            **({"other_relay": True} if self.other_relay else {}),
            **({"same_id": self.same_id} if self.same_id is not None else {}),
        }


@dataclass
class _GivenUp:
    """A guarded call that the client no longer waits for (``notifications/cancelled``)."""

    at: float
    #: Its row in the record on disk, once it was answered.
    row: int | None = None
    answer: dict[str, Any] | None = None
    #: The repeat that was given its answer, and when: unless cancelled too, the client knows now.
    given_to: Invocation | None = None
    given_at: float = 0.0


@dataclass(frozen=True)
class Keyed:
    """A call sent on with the provider's key of the earlier, identical call it repeats."""

    tool: str
    earlier_id: Any
    #: How the earlier call stands, as ``Held.earlier``.
    earlier: str
    window: float
    other_relay: bool = False
    #: The argument, the client's own value in it, and the value sent, when those two differ.
    replaced: tuple[str, str, str] | None = None

    def to_dict(self) -> dict[str, Any]:
        return {"tool": self.tool, "earlier_id": self.earlier_id, "earlier": self.earlier,
                "window_s": self.window,
                **({"other_relay": True} if self.other_relay else {}),
                **({"replaced": self.replaced[0]} if self.replaced else {})}  # fmt: skip


def with_note(answer: dict[str, Any], keyed: Keyed) -> dict[str, Any]:
    """
    The tool result *answer* with a line that names the key the call went out with, if that is not
    the one the client gave. It may use its own to look the call up (a refund number), and would
    find nothing. An answer without content is returned as it is.
    """
    if keyed.replaced is None:
        return answer
    argument, own, sent = keyed.replaced
    text = (
        f"StateGuard: this repeats a call to {keyed.tool} that may already have run, so it was "
        f"sent with that call's {argument}, {json.dumps(sent)}, not {json.dumps(own)}. The "
        f"service can then do it only once. Use {json.dumps(sent)} from here on."
    )
    return _with_text(answer, text)


def first_answer(message: Mapping[str, Any], held: Held) -> dict[str, Any] | None:
    """
    The answer to *message* where the call it repeats was answered too late for the client: that
    same answer, with a line that says so. None: there is none to give, so the call is held.
    """
    if held.answer is None:
        return None
    text = (
        f"StateGuard: this is the answer to your earlier, identical call to {held.tool} (request "
        f"{held.earlier_id!r}). It came {held.ended_ago:.0f} s ago, when you were no longer "
        f"waiting for it. The call was not sent a second time."
    )
    return _with_text({**held.answer, "id": message.get("id")}, text)


def with_doubt(
    answer: dict[str, Any], tool: str, look_with: str | None = None, same_id: str | None = None
) -> dict[str, Any]:
    """*answer*, a ``lost_reply``, with a line that says what it leaves open."""
    then = look_first(look_with) if look_with else "Check what it did before you send it again."
    if same_id is not None:
        then = safe_again(same_id)
    text = f"StateGuard: this error leaves open whether {tool} ran. It may have. {then}"
    error = answer.get("error")
    if isinstance(error, dict):  # its message is what most clients show the model
        said = str(error.get("message") or "Error").rstrip(". ")
        return {**answer, "error": {**error, "message": f"{said}. {text}"}}
    return _with_text(answer, text)


def _with_text(answer: dict[str, Any], text: str) -> dict[str, Any]:
    result = answer.get("result")
    content = result.get("content") if isinstance(result, dict) else None
    if not isinstance(result, dict) or not isinstance(content, list):
        return answer
    return {**answer, "result": {**result, "content": [*content, {"type": "text", "text": text}]}}


def hinted_write(annotations: Mapping[str, Any] | None) -> bool:
    """
    The server's own annotations say this tool changes something and that repeating it matters:
    ``readOnlyHint: false`` or ``destructiveHint: true``, stated, and not ``idempotentHint: true``.
    A tool without annotations is not one (most are reads, and a held read helps nobody).
    """
    hints = annotations or {}
    if hints.get("readOnlyHint") is True or hints.get("idempotentHint") is True:
        return False
    return hints.get("readOnlyHint") is False or hints.get("destructiveHint") is True


def safe_again(same_id: str) -> str:
    """What to do after a lost answer when the tool does a call with the same id only once."""
    return (
        f"You can send exactly the same call again, with the same {same_id}: this tool says that "
        f"it does one {same_id} only once. Do not change it, or it counts as a new action."
    )


def look_first(tool: str, call: str = "it") -> str:
    """How to find out whether *call* ran, when the server's own *tool* shows it."""
    return (
        f"To find out whether {call} ran, use {tool}. If it shows nothing yet, look once more a "
        "little later before you send the call again."
    )


def held_response(
    message: Mapping[str, Any],
    held: Held,
    *,
    code: int,
    state_key: str,
    held_as: str = HELD_AS[0],
    look_with: str | None = None,
    until_looked: bool = False,
) -> dict[str, Any]:
    """
    The "not sent" answer to the held call *message*: a JSON-RPC error with *code*, or, for
    ``tool-error``, a tool result with ``isError: true``. Both carry *state_key* ``not_sent``
    and the earlier request's id, in ``error.data`` or in the result's ``_meta``.
    """
    facts = {state_key: "not_sent", "io.stateguard/heldFor": held.earlier_id}
    if look_with:
        facts["io.stateguard/lookWith"] = look_with.partition(" ")[0]  # not what it goes through
    text = held.message(look_with, until_looked=until_looked)
    return held_back_response(message, text, facts, code=code, held_as=held_as)


def held_back_response(
    message: Mapping[str, Any], text: str, facts: dict[str, Any], *, code: int, held_as: str
) -> dict[str, Any]:
    """The answer to a call that was not sent, as ``--held-as`` has it, with *facts* beside it."""
    answer: dict[str, Any] = {"jsonrpc": JSONRPC_VERSION, "id": message.get("id")}
    if held_as != "tool-error":
        answer["error"] = {"code": code, "message": text, "data": facts}
        return answer
    result: dict[str, Any] = {
        "content": [{"type": "text", "text": text}],
        "isError": True,
        "_meta": facts,
    }
    # As ``tool_error_response``: a revision that has resultType rejects a result without it.
    params = message.get("params")
    meta = params.get("_meta") if isinstance(params, Mapping) else None
    version = meta.get(PROTOCOL_VERSION_META_KEY) if isinstance(meta, Mapping) else None
    if isinstance(version, str) and version >= RESULT_TYPE_SINCE:
        result["resultType"] = "complete"
    answer["result"] = result
    return answer


def resend_keys(path: str | Path) -> dict[str, str]:
    """``resend_key`` per tool name, from an effects file (entries without it are omitted)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    entries = data.get("tools") if isinstance(data, dict) else None
    out: dict[str, str] = {}
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict) or "resend_key" not in entry:
            continue
        name, key_path = entry.get("name"), entry["resend_key"]
        if not isinstance(key_path, str) or not key_path:
            raise ValueError(f"{path}: 'resend_key' must be an argument path: {entry!r}")
        if isinstance(name, str):
            out[name] = key_path
    return out


def _get(value: Any, path: tuple[str, ...]) -> Any:
    for part in path:
        if not isinstance(value, dict) or part not in value:
            return None
        value = value[part]
    return value


def _with(value: Any, path: tuple[str, ...], new: Any) -> Any:
    """*value* with *new* at *path* (copies only along the path; creates missing objects)."""
    base = value if isinstance(value, dict) else {}
    if len(path) == 1:
        return {**base, path[0]: new}
    return {**base, path[0]: _with(base.get(path[0]), path[1:], new)}


def resend_ignore_paths(path: str | Path) -> dict[str, tuple[str, ...]]:
    """``resend_ignore`` per tool name, from an effects file (entries without it are omitted)."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    entries = data.get("tools") if isinstance(data, dict) else None
    out: dict[str, tuple[str, ...]] = {}
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict) or "resend_ignore" not in entry:
            continue
        name, paths = entry.get("name"), entry["resend_ignore"]
        if not isinstance(paths, list) or not all(isinstance(p, str) and p for p in paths):
            raise ValueError(f"{path}: 'resend_ignore' must be a list of paths: {entry!r}")
        if isinstance(name, str):
            out[name] = (*out.get(name, ()), *paths)
    return out


def _differing(one: Mapping[str, str], other: Mapping[str, str]) -> tuple[str, ...]:
    """The fields that are not the same in both calls."""
    return tuple(sorted(k for k in one.keys() | other.keys() if one.get(k) != other.get(k)))


def _without(value: Any, path: tuple[str, ...]) -> Any:
    """*value* with the key at *path* removed (copies only along the path)."""
    if not path or not isinstance(value, dict) or path[0] not in value:
        return value
    if len(path) == 1:
        return {k: v for k, v in value.items() if k != path[0]}
    return {**value, path[0]: _without(value[path[0]], path[1:])}


class ResendGuard:
    """
    The calls let through per guarded tool, and the rule above. Thread-safe.

    *tools* maps each guarded tool name to the argument paths left out of the comparison.
    """

    def __init__(
        self,
        tools: Mapping[str, Iterable[str]],
        window: float,
        *,
        clock: Callable[[], float] | None = None,
        keys: Mapping[str, str] | None = None,
        record: HoldRecord | SharedRecord | None = None,
        hinted: Callable[[str], bool] | None = None,
    ) -> None:
        if window <= 0:
            raise ValueError(f"the hold window must be positive, got {window}")
        #: tool -> the argument path its provider deduplicates on (keyed, never held).
        self._key_paths = {
            name: tuple(path.split(".")) for name, path in (keys or {}).items() if name in tools
        }
        self._ignore = {
            name: tuple(tuple(p.split(".")) for p in paths)
            + ((self._key_paths[name],) if name in self._key_paths else ())
            for name, paths in tools.items()
        }
        #: Whether an undeclared tool is one its server annotates as a write (``--hold-hinted``).
        self.hinted: Callable[[str], bool] = hinted if hinted is not None else lambda _: False
        #: The argument path an undeclared tool's provider deduplicates on, if known (``--known``).
        self.hinted_key: Callable[[str], str | None] = lambda _: None
        #: Whether the client has looked at what an undeclared call did, since that call ended.
        self.looked: Callable[[Held], bool] = lambda _: False
        #: Whether looking can settle what an undeclared tool's call did in another session.
        self.look_settles: Callable[[str], bool] = lambda _: False
        #: The same for a near repeat, which a look also settles for a declared tool.
        self.look_settles_near: Callable[[str], bool] = lambda _: False
        #: Whether an undeclared tool is known to do the same again when it is called again.
        self.repeats: Callable[[str], bool] = lambda _: False
        #: What a call does and the fields set aside for that (``--hold-near``), or None.
        self.near: Callable[[str, Any], tuple[str, dict[str, str]] | None] = lambda *_: None
        #: The arguments of a call that hold an id of which the tool says that it does it once.
        self.promised: Callable[[str, Any], list[str]] = lambda *_: []
        #: The digest of what a call does -> the digests of the calls that do it, each with the
        #: fields set aside. What counts of them is in ``_seen``.
        self._same: dict[bytes, dict[bytes, dict[str, str]]] = {}
        self.window = window
        self._clock = clock if clock is not None else time.monotonic
        #: The digest of a call -> its tool, and those of its invocations that may still count.
        self._seen: dict[bytes, tuple[str, list[Invocation]]] = {}
        self._sweep_at = SWEEP_FROM
        #: id(invocation) -> the provider key it was sent with (keyed tools).
        self._keys: dict[int, str] = {}
        #: id(invocation) -> what is known of a call that the client cancelled.
        self._given_up: dict[int, _GivenUp] = {}
        self._lock = threading.Lock()
        #: The calls kept across relay processes (``--hold-record``), and this one's rows in it.
        self.record = record
        self._rows: dict[int, int] = {}
        #: Told of every failure of the file; the guard then goes on from memory.
        self.on_record_error: Callable[[Exception], None] = lambda _: None
        if record is not None:
            record.on_error = self._record_failed

    @property
    def tools(self) -> list[str]:
        return sorted(self._ignore)

    def guards(self, tool: Any) -> bool:
        return isinstance(tool, str) and (tool in self._ignore or self.hinted(tool))

    def keyed(self, tool: Any) -> bool:
        """The tool's provider deduplicates on an argument: its repeats are keyed."""
        return isinstance(tool, str) and self._key_path(tool) is not None

    def _key_path(self, tool: str) -> tuple[str, ...] | None:
        if tool in self._ignore:
            return self._key_paths.get(tool)
        path = self.hinted_key(tool)
        return None if path is None else tuple(path.split("."))

    def claim_keyed(
        self, tool: str, arguments: Any, invocation: Invocation | None
    ) -> tuple[Any, Keyed | None]:
        """
        The arguments to send for a keyed tool, and the earlier call it repeats, if any. A repeat
        gets the earlier call's key; a first call keeps the client's key or gets a minted one.
        Either way the call is recorded, so a later repeat gets the same key.
        """
        path = self._key_path(tool)
        assert path is not None, tool
        fingerprint = self.fingerprint(tool, arguments)
        now = self._clock()
        with self._lock:
            kept: list[Invocation] = []
            repeat: tuple[Invocation, Held] | None = None
            asked: str | None = None
            for earlier in self._recall(fingerprint):
                if earlier.asked:
                    asked = self._keys.get(id(earlier), asked)
                    continue
                verdict = self._verdict(tool, earlier, now)
                if verdict is not None:
                    kept.append(earlier)
                    if repeat is None and id(earlier) in self._keys:
                        repeat = (earlier, verdict)
            near = self._near(tool, arguments)
            if repeat is None:
                repeat = self._claim_near(fingerprint, tool, near, now, keyed=True)
            own = _get(arguments, path)
            key = own if isinstance(own, str) and own else asked or str(uuid.uuid4())
            if invocation is not None and key == own:
                invocation.same_id = ".".join(path)
            if repeat is not None:
                key = self._keys[id(repeat[0])]
                if repeat[1].earlier == "late" and repeat[1].differs is None:
                    self._made_up_for(repeat[0], invocation, now)  # by this repeat's own answer
            verdict = repeat[1] if repeat is not None else None
            recorded = self._claim_recorded(
                fingerprint, tool, invocation, key=key, look=repeat is None, near=near
            )
            if recorded is not None and recorded[1].provider_key is not None:
                verdict, key = recorded[0], recorded[1].provider_key
            if invocation is not None:
                kept.append(invocation)
                self._keys[id(invocation)] = key
            self._remember(fingerprint, tool, kept, now, near)
        sent = arguments if _get(arguments, path) == key else _with(arguments, path, key)
        if verdict is None:
            return sent, None
        replaced = None
        if isinstance(own, str) and own and own != key:
            replaced = (".".join(path), own, key)
        return sent, Keyed(
            tool, verdict.earlier_id, verdict.earlier, self.window, verdict.other_relay, replaced
        )

    def _ignored(self, tool: str) -> tuple[tuple[str, ...], ...]:
        ignored = self._ignore.get(tool)
        if ignored is None:
            hinted = self._key_path(tool)
            ignored = () if hinted is None else (hinted,)
        return ignored

    def fingerprint(self, tool: str, arguments: Any) -> str:
        for path in self._ignored(tool):
            arguments = _without(arguments, path)
        return json.dumps([tool, arguments], sort_keys=True, separators=(",", ":"), default=repr)

    def claim(self, tool: str, arguments: Any, invocation: Invocation | None) -> Held | None:
        """
        A ``Held`` if this call repeats one that may have run; else None, and the call is
        recorded (when *invocation*, its ledger record, is given) so later repeats see it. One with
        ``same_id`` is recorded and goes through too.
        """
        if not self.guards(tool):
            return None
        key = self.fingerprint(tool, arguments)
        now = self._clock()
        with self._lock:
            kept: list[Invocation] = []
            held: Held | None = None
            once = [] if tool in self._ignore else self.promised(tool, arguments)
            if invocation is not None and once:
                invocation.same_id = once[0]
            for earlier in self._recall(key):
                if earlier.asked:
                    continue  # this call goes on with it, or starts it over
                verdict = self._verdict(tool, earlier, now)
                if verdict is not None:
                    kept.append(earlier)
                    if held is None:
                        held = verdict
                        if verdict.answer is not None:
                            self._made_up_for(earlier, invocation, now)
            near = self._near(tool, arguments)
            if held is None:
                close = self._claim_near(key, tool, near, now)
                held = close[1] if close is not None else None
            if held is None:
                recorded = self._claim_recorded(key, tool, invocation, near=near)
                held = recorded[0] if recorded is not None else None
            if held is not None and held.answer is None:
                same = [path for path in once if path not in (held.differs or ())]
                held = replace(held, same_id=same[0]) if same else held
            if (held is None or held.same_id is not None) and invocation is not None:
                kept.append(invocation)
            self._remember(key, tool, kept, now, near)
            return held

    def _near(self, tool: str, arguments: Any) -> tuple[str, dict[str, str]] | None:
        """``near`` without the arguments that an operator or the provider's key sets aside."""
        for path in self._ignored(tool):
            arguments = _without(arguments, path)
        return self.near(tool, arguments)

    def _claim_near(
        self,
        fingerprint: str,
        tool: str,
        near: tuple[str, dict[str, str]] | None,
        now: float,
        *,
        keyed: bool = False,
    ) -> tuple[Invocation, Held] | None:
        """
        An earlier call of this relay that did the same as this one without being identical, if
        nobody can know what it did. *keyed*: only one that was sent with a provider key.
        """
        if near is None:
            return None
        this = self._digest(fingerprint)
        for other, aside in self._same.get(self._digest(near[0]), {}).items():
            if other == this:
                continue
            for earlier in self._seen.get(other, ("", []))[1]:
                if earlier.asked or (keyed and id(earlier) not in self._keys):
                    continue
                held = self._verdict(tool, earlier, now, _differing(aside, near[1]))
                if held is not None:
                    return earlier, held
        return None

    @staticmethod
    def _digest(fingerprint: str) -> bytes:
        return hashlib.sha256(fingerprint.encode("utf-8", "surrogatepass")).digest()

    def _recall(self, fingerprint: str) -> list[Invocation]:
        return self._seen.get(self._digest(fingerprint), ("", []))[1]

    def _remember(
        self,
        fingerprint: str,
        tool: str,
        kept: list[Invocation],
        now: float,
        near: tuple[str, dict[str, str]] | None = None,
    ) -> None:
        """*kept* are the invocations of this call that count from here on. Under the lock."""
        digest = self._digest(fingerprint)
        self._replace(digest, tool, kept)
        if near is not None and kept:
            self._same.setdefault(self._digest(near[0]), {})[digest] = near[1]
        if len(self._seen) >= self._sweep_at:
            # A call that is never repeated would otherwise be remembered for as long as we run.
            for other, (its_tool, calls) in list(self._seen.items()):
                if other != digest:
                    self._replace(
                        other, its_tool, [c for c in calls if self._counts(its_tool, c, now)]
                    )
            self._sweep_at = max(SWEEP_FROM, 2 * len(self._seen))
            same = {
                does: {call: aside for call, aside in calls.items() if call in self._seen}
                for does, calls in self._same.items()
            }
            self._same = {does: calls for does, calls in same.items() if calls}

    def _replace(self, digest: bytes, tool: str, kept: list[Invocation]) -> None:
        for gone in self._seen.pop(digest, (tool, []))[1]:
            if not any(gone is call for call in kept):
                self._keys.pop(id(gone), None)
                self._given_up.pop(id(gone), None)
        if kept:
            self._seen[digest] = (tool, kept)

    def _counts(self, tool: str, earlier: Invocation, now: float) -> bool:
        if earlier.asked:  # the user is being asked: the call that goes on needs its key
            return earlier.finished_at is None or now - earlier.finished_at < LOOK_WINDOW
        gone, since = self._given_up.get(id(earlier)), earlier.finished_at
        if gone is not None and gone.given_to is not None:
            since = gone.given_at
        if since is not None and self._succeeded(earlier) and now - since < CROSSING_SECONDS:
            return True
        return self._verdict(tool, earlier, now) is not None

    def client_cancelled(self, invocation: Invocation | None) -> bool:
        """
        The client sent ``notifications/cancelled`` for *invocation*: if it is a guarded call
        still running, it now counts as ended here, outcome unknown. If it was just answered, the
        two crossed: the client had stopped waiting and never saw that. True when it was either.
        """
        if invocation is None:
            return False
        with self._lock:
            for gone in self._given_up.values():
                if gone.given_to is invocation:  # nor did it see the answer it was given
                    gone.given_to = None
                    self._note_row(gone.row, "cancelled")
                    return True
            if invocation.state not in _RUNNING and not self._succeeded(invocation):
                return False
            if not any(invocation is seen for _, calls in self._seen.values() for seen in calls):
                return False
            if id(invocation) not in self._given_up:
                self._given_up[id(invocation)] = _GivenUp(self._clock())
                self._note_row(self._rows.get(id(invocation)), "cancelled")
            return True

    def _note_row(self, row: int | None, state: str) -> None:
        if self.record is not None and row is not None:
            try:
                self.record.ended(row, state)
            except _RECORD_ERRORS as exc:
                self._record_failed(exc)

    @staticmethod
    def _succeeded(call: Invocation) -> bool:
        return call.state is ExecutionState.COMPLETED and not call.doubtful and not call.failed

    def answered_late(self, invocation: Invocation | None, answer: dict[str, Any]) -> None:
        """
        The server is about to be recorded as having answered *invocation*. If the client has given
        up on it, it will not read that; a repeat then gets the *answer*, if it is not too large.
        """
        gone = self._given_up.get(id(invocation))
        if gone is not None and len(json.dumps(answer)) <= LATE_ANSWER_BYTES:
            gone.answer = answer

    def _made_up_for(self, earlier: Invocation, repeat: Invocation | None, now: float) -> None:
        """The client gets the answer to *earlier*, which it had given up on, with *repeat*."""
        gone = self._given_up.get(id(earlier))
        if gone is not None:
            gone.given_to, gone.given_at = repeat, now
            self._note_row(gone.row, "answered")

    # -- the calls of other relay processes (--hold-record) --------------------------------------

    def _claim_recorded(
        self,
        fingerprint: str,
        tool: str,
        invocation: Invocation | None,
        *,
        key: str | None = None,
        look: bool = True,
        near: tuple[str, dict[str, str]] | None = None,
    ) -> tuple[Held, RecordedCall] | None:
        """
        The identical call another relay process let through, if one counts (and *look*). The
        call at hand is recorded, before it is sent, unless it is to be held: a keyed one (*key*)
        never is. In one transaction, so two relays cannot both let a first call through.
        """
        if self.record is None:
            return None
        row: int | None = None
        found: RecordedCall | None = None
        differs: tuple[str, ...] | None = None  # found by what it does: these fields may differ
        does = None if near is None else near[0]
        declared, window = tool in self._ignore, self.window
        ignore: tuple[str, ...] = ()
        if not declared:
            ignore = (
                ("failed", "settled") if self.repeats(tool) else ("answered", "failed", "settled")
            )
            if key is not None or self.look_settles(tool):
                window = max(window, LOOK_WINDOW)
        for again in (True, False):
            try:
                with self.record.transaction(does or fingerprint):
                    row, found, differs = None, None, None
                    if look:
                        found = self.record.earlier(
                            fingerprint, keyed=key is not None, window=window, ignore=ignore
                        )
                    if (
                        found is not None
                        and key is None
                        and not declared
                        and self.looked(self._held_from(tool, found, window, invocation))
                    ):
                        self.record.settle(fingerprint)
                        found = None
                    if look and found is None and near is not None:
                        found = self.record.earlier(
                            fingerprint,
                            keyed=key is not None,
                            window=max(window, LOOK_WINDOW)
                            if self.look_settles_near(tool)
                            else window,
                            ignore=ignore or ("failed", "settled"),
                            near=does,
                        )
                        differs = tuple(near[1])
                        if (
                            found is not None
                            and key is None
                            and self.looked(
                                self._held_from(tool, found, window, invocation, differs)
                            )
                        ):
                            self.record.settle(fingerprint, does)
                            found = None
                    if invocation is not None and (found is None or key is not None):
                        used = found.provider_key if found is not None else key
                        row = self.record.add(fingerprint, tool, invocation.request_id, used, does)
                break
            except _RECORD_ERRORS as exc:
                if again and isinstance(exc, TurnLostError):
                    continue  # another relay had the turn, maybe with this call: look once more
                self._record_failed(exc)
                row = None  # what was read still counts
                break
        if row is not None and invocation is not None:
            self._rows[id(invocation)] = row
            invocation.on_finish = self._finished
            self.record.watch(row)
        if found is None:
            return None
        return self._held_from(tool, found, window, invocation, differs), found

    def _held_from(
        self,
        tool: str,
        call: RecordedCall,
        window: float,
        repeat: Invocation | None,
        differs: tuple[str, ...] | None = None,
    ) -> Held:
        names = repeat.names if repeat is not None else {}  # the same call: it names the same
        how, ago = call.state, call.ago
        if how == "running":
            return Held(tool, call.request_id, how, None, self.window, True, names, differs=differs)
        if how in ("answered", "failed", "settled"):
            how, window = "answered", self.window
        return Held(
            tool,
            call.request_id,
            how,
            ago,
            window,
            True,
            names,
            differs=differs,
            ended_at=self._clock() - ago,
        )

    def _finished(self, invocation: Invocation) -> None:
        row = self._rows.pop(id(invocation), None)
        if self.record is None or row is None:
            return
        try:
            if invocation.state is ExecutionState.ANSWERED_LOCALLY or invocation.asked:
                self.record.never_ran(row)
            else:
                how = "failed" if invocation.failed else "answered"
                if invocation.state is ExecutionState.UNKNOWN or invocation.doubtful:
                    how = "unknown"
                gone = self._given_up.get(id(invocation))
                if gone is not None and how == "answered":
                    how, gone.row = "cancelled", row  # the client does not know the answer
                self.record.ended(row, how)
        except _RECORD_ERRORS as exc:
            self._record_failed(exc)

    def _record_failed(self, exc: Exception) -> None:
        self.on_record_error(exc)

    def _verdict(
        self, tool: str, earlier: Invocation, now: float, differs: tuple[str, ...] | None = None
    ) -> Held | None:
        """
        A ``Held`` while *earlier* may have run and is recent; None once it no longer counts.
        *differs*: the call at hand is not identical to it, but does the same (``--hold-near``).
        """
        declared = tool in self._ignore and differs is None
        state, gone = earlier.state, self._given_up.get(id(earlier))
        if state in _RUNNING:
            if gone is None:
                return Held(tool, earlier.request_id, "running", None, self.window, differs=differs)
            ago = now - gone.at
            if ago < self.window:
                return Held(
                    tool,
                    earlier.request_id,
                    "cancelled",
                    ago,
                    self.window,
                    differs=differs,
                    ended_at=gone.at,
                )
            return None
        answered = state is ExecutionState.COMPLETED and not earlier.doubtful
        # Answered, but the client did not see it.
        late = gone is not None and gone.given_to is None and self._succeeded(earlier)
        if answered and not declared and not late:
            return None  # only hinted: answered, so the client is not guessing
        if state not in _ENDED or earlier.finished_at is None:
            return None  # answered locally: it never ran
        ago = now - earlier.finished_at
        if ago >= self.window:
            return None
        kind = "doubtful" if earlier.doubtful else "answered"
        if state is ExecutionState.UNKNOWN:
            kind = "unknown"
        answer = None
        if late:
            kind, answer = "late", gone.answer if gone is not None else None
        held = Held(
            tool,
            earlier.request_id,
            kind,
            ago,
            self.window,
            names=earlier.names,
            answer=answer if differs is None else None,  # it is the answer to another call
            differs=differs,
            ended_at=earlier.finished_at,
        )
        # Only hinted, and the client has looked: it is not guessing. A keyed tool's first key
        # stays the safe way to repeat it, unless this call is not quite that one.
        keyed = self.keyed(tool) and differs is None
        if not declared and not keyed and self.looked(held):
            return None
        return held
