"""
The file behind ``--hold-record``: guarded calls that outlive the relay that saw them.

``ResendGuard`` keeps its calls in memory, so a relay that is killed or restarted forgets them, and
the client's next identical call goes through: a refund that already ran can run again. With
``--hold-record FILE`` every guarded call is also a row in an SQLite file, committed *before* the
call is sent. Any relay on the same file counts it: the one started after a crash, or another one
running at the same time.

What a row says
---------------
``running``    the call was let through and its relay has seen no end. The relay refreshes the
               row's time every second while it is alive, so a row that stops being refreshed
               belongs to a relay that stopped: the call counts as *interrupted*, outcome unknown,
               from the last refresh on. No process ids and no start-up recovery are involved. The
               refreshes are a second apart, so that the next relay finds this out within seconds;
               they are written only while a call runs.
``answered``, ``failed``, ``unknown``, ``cancelled``  how it ended, and when. ``failed``: answered
               with an error.
``settled``    another session has looked at what it did since: it holds back nothing undeclared.

A call the relay answered itself (refused, never sent) ran nothing, and its row is deleted.

Every error is on the side of holding. The row is written before the send, so a relay killed
between the two leaves a hold for a call that never ran; one killed before it could write an end
leaves the call *interrupted*.

What is stored
--------------
The tool's name, a SHA-256 of the compared arguments (never the arguments), with ``--hold-near``
one more of those that say what the call does (``stateguard.near``), the request's id, the
state, times, and for a keyed tool the idempotency key it was sent with. A hash does not hide
arguments that can be guessed, so the file is created readable by its owner only.

Limits
------
* One file per MCP server: rows are matched by tool and arguments, and two servers can have a tool
  of the same name.
* Local disks: SQLite's locking is not reliable on network file systems.
* Times are wall-clock times. A clock set forward ends a hold early; after one set back, a
  hold lasts at most a full window from the next identical call.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

__all__ = ["HoldRecord", "HoldRecordError", "RecordedCall", "TurnLostError"]

#: SQLite's ``application_id`` of a hold record ("SGhr"): another program's database is refused.
APPLICATION_ID = 0x53476872
VERSION = 1

#: Rows are kept at least this long after their last change (and ten windows, if longer).
KEEP_SECONDS = 24 * 3600.0

#: States in which it is known what the call did.
_KNOWN = ("answered", "failed", "settled")

_SCHEMA = (
    "CREATE TABLE calls (id INTEGER PRIMARY KEY, fingerprint TEXT NOT NULL, tool TEXT NOT NULL,"
    " request_id TEXT NOT NULL, owner TEXT NOT NULL, state TEXT NOT NULL, at REAL NOT NULL,"
    " provider_key TEXT)",
    "CREATE INDEX calls_fingerprint ON calls (fingerprint, at)",
    "CREATE INDEX calls_at ON calls (at)",
)
#: Added to files made before it, too: a StateGuard that does not know it is not disturbed by it.
_KEY_INDEX = (
    "CREATE INDEX IF NOT EXISTS calls_key ON calls (provider_key) WHERE provider_key IS NOT NULL"
)
#: As well: the hash of what the call does (``stateguard.near``), for ``--hold-near``.
_NEAR_COLUMN = "ALTER TABLE calls ADD COLUMN near TEXT"
_NEAR_INDEX = "CREATE INDEX IF NOT EXISTS calls_near ON calls (near, at) WHERE near IS NOT NULL"


class HoldRecordError(Exception):
    """The file cannot be used as a hold record."""


class TurnLostError(HoldRecordError):
    """The turn to look and record ended too early: nothing was written. Look again."""


@dataclass(frozen=True)
class RecordedCall:
    """An earlier identical call, let through by another relay process on the same file."""

    request_id: Any
    #: "running", "interrupted" (its relay stopped), "answered", "unknown" or "cancelled".
    state: str
    #: Seconds since it ended, or since its relay last said it was running.
    ago: float
    provider_key: str | None


class HoldRecord:
    """The rows above, for one relay process. Thread-safe. Raises ``sqlite3.Error`` on failure."""

    def __init__(
        self,
        path: str | Path,
        window: float,
        *,
        clock: Callable[[], float] = time.time,
        timeout: float = 1.0,
        beat: float | None = None,
    ) -> None:
        self.path = str(path)
        self.window = window
        #: How often a running call's row is refreshed; well inside the window.
        self.beat = min(1.0, window / 4) if beat is None else beat
        self.owner = uuid.uuid4().hex
        self._clock = clock
        self._lock = threading.RLock()
        self._running: set[int] = set()
        self._stop = threading.Event()
        self._beater: threading.Thread | None = None
        #: Called with an error of the background refresh, which has no caller to raise to.
        self.on_error: Callable[[Exception], None] = lambda _: None
        try:
            os.close(os.open(self.path, os.O_RDWR | os.O_CREAT, 0o600))
            self._db = sqlite3.connect(
                self.path, timeout=timeout, isolation_level=None, check_same_thread=False
            )
        except (OSError, sqlite3.Error) as exc:
            raise HoldRecordError(f"{self.path}: {exc}") from exc
        try:
            self._prepare()
        except sqlite3.Error as exc:
            self._db.close()
            raise HoldRecordError(f"{self.path}: {exc}") from exc
        except HoldRecordError:
            self._db.close()
            raise

    def _prepare(self) -> None:
        with self.transaction():
            found = self._db.execute("PRAGMA application_id").fetchone()[0]
            version = self._db.execute("PRAGMA user_version").fetchone()[0]
            tables = self._db.execute("SELECT count(*) FROM sqlite_master").fetchone()[0]
            if found == 0 and version == 0 and tables == 0:
                for statement in _SCHEMA:
                    self._db.execute(statement)
                self._db.execute(f"PRAGMA application_id = {APPLICATION_ID}")
                self._db.execute(f"PRAGMA user_version = {VERSION}")
            elif found != APPLICATION_ID:
                raise HoldRecordError(f"{self.path}: a database, but not a StateGuard hold record")
            elif version != VERSION:
                raise HoldRecordError(
                    f"{self.path}: hold record version {version}; this StateGuard reads {VERSION}"
                )
            self._db.execute(_KEY_INDEX)
            if "near" not in {row[1] for row in self._db.execute("PRAGMA table_info(calls)")}:
                self._db.execute(_NEAR_COLUMN)
            self._db.execute(_NEAR_INDEX)
        # One flush per write instead of several. Another relay that is opening the file can make
        # this fail; any journal mode is correct, so the file's current one is then kept.
        with contextlib.suppress(sqlite3.OperationalError):
            self._db.execute("PRAGMA journal_mode = WAL")
        self._db.execute("PRAGMA synchronous = FULL")  # a commit survives a power cut

    @contextlib.contextmanager
    def transaction(self, _: str = "") -> Iterator[None]:
        """Look and record in one step: no other relay on this file can claim in between."""
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                with contextlib.suppress(sqlite3.Error):
                    self._db.execute("ROLLBACK")
                raise
            self._db.execute("COMMIT")

    @staticmethod
    def _digest(fingerprint: str) -> str:
        return hashlib.sha256(fingerprint.encode("utf-8", "surrogatepass")).hexdigest()

    def earlier(
        self,
        fingerprint: str,
        *,
        keyed: bool = False,
        window: float | None = None,
        ignore: tuple[str, ...] = (),
        near: str | None = None,
    ) -> RecordedCall | None:
        """
        The latest identical call of *another* relay process inside the window (this one's own
        are the guard's, in memory). *keyed*: only one that was sent with a provider key.
        *window*: for one nobody knows the outcome of, if longer. *ignore*: states that do not
        count. *near*: what the call does; then the latest that did the same, but is not identical.
        Inside ``transaction``.
        """
        now = self._clock()
        identical, digest = self._digest(fingerprint), self._digest(near or fingerprint)
        column = "fingerprint" if near is None else "near"
        # The clock was set back: without this, the row would hold until the old time comes again.
        self._db.execute(
            f"UPDATE calls SET at = ? WHERE {column} = ? AND at > ?", (now, digest, now)
        )
        rows = self._db.execute(
            f"SELECT request_id, state, at, provider_key FROM calls WHERE {column} = ?"
            " AND owner != ? AND at > ?"
            + (" AND provider_key IS NOT NULL" if keyed else "")
            + (" AND fingerprint != ?" if near is not None else "")
            + " ORDER BY at DESC",
            (
                digest,
                self.owner,
                now - max(self.window, window or 0.0),
                *([identical] if near is not None else []),
            ),
        ).fetchall()
        found = None
        for request_id, state, at, provider_key in rows:
            ago = max(0.0, now - at)
            if state in ignore or (state in _KNOWN and ago >= self.window):
                continue
            if state == "running" and ago > 3 * self.beat:
                state = "interrupted"
            if found is None or state == "running":
                found = RecordedCall(json.loads(request_id), state, ago, provider_key)
            if state == "running":
                break  # the one the client can wait for
        return found

    def settle(self, fingerprint: str, near: str | None = None) -> None:
        """
        What the other relays' identical calls did is known now; with *near*, what those did that
        do the same. Inside ``transaction``.
        """
        column = "fingerprint" if near is None else "near"
        self._db.execute(
            f"UPDATE calls SET state = 'settled' WHERE {column} = ? AND owner != ?",
            (self._digest(near or fingerprint), self.owner),
        )

    def add(
        self,
        fingerprint: str,
        tool: str,
        request_id: Any,
        provider_key: str | None = None,
        near: str | None = None,
    ) -> int:
        """Record a call about to be sent, and return its row. Inside ``transaction``."""
        now = self._clock()
        self._db.execute(
            "DELETE FROM calls WHERE at < ?", (now - max(KEEP_SECONDS, 10 * self.window),)
        )
        cursor = self._db.execute(
            "INSERT INTO calls (fingerprint, tool, request_id, owner, state, at, provider_key,"
            " near) VALUES (?, ?, ?, ?, 'running', ?, ?, ?)",
            (
                self._digest(fingerprint),
                tool,
                json.dumps(request_id, default=repr),
                self.owner,
                now,
                provider_key,
                None if near is None else self._digest(near),
            ),
        )
        row = cursor.lastrowid
        assert row is not None
        return row

    def watch(self, row: int) -> None:
        """Keep *row*, now committed, refreshed until ``ended`` or ``never_ran``."""
        with self._lock:
            self._running.add(row)
            if self._beater is None and not self._stop.is_set():
                self._beater = threading.Thread(target=self._refresh, daemon=True)
                self._beater.start()

    def ended(self, row: int, state: str) -> None:
        with self._lock:
            self._running.discard(row)
            self._db.execute(
                "UPDATE calls SET state = ?, at = ? WHERE id = ?", (state, self._clock(), row)
            )
            if state == "answered":  # the provider's answer for a key is that of every call with it
                self._db.execute(
                    "UPDATE calls SET state = 'answered' WHERE provider_key ="
                    " (SELECT provider_key FROM calls WHERE id = ?)",
                    (row,),
                )

    def never_ran(self, row: int) -> None:
        with self._lock:
            self._running.discard(row)
            self._db.execute("DELETE FROM calls WHERE id = ?", (row,))

    def refresh(self) -> None:
        """Say that this relay is alive and its running calls still are."""
        with self._lock:
            if self._running:
                self._db.execute(
                    "UPDATE calls SET at = ? WHERE owner = ? AND state = 'running'",
                    (self._clock(), self.owner),
                )

    def _refresh(self) -> None:
        while not self._stop.wait(self.beat):
            try:
                self.refresh()
            except sqlite3.Error as exc:
                self.on_error(exc)

    def close(self) -> None:
        self._stop.set()
        if self._beater is not None:
            self._beater.join(timeout=5)
        with self._lock:
            self._db.close()
