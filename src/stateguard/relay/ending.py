"""
Ending a stdio server the way its client would have.

A client ends a stdio server in three steps (MCP, lifecycle, shutdown): it closes the server's
input, sends SIGTERM if the server is still there, and then SIGKILL. With the relay in between all
three reach the relay, so the relay has to pass them on. Closing the input is not enough: a server
that ignores it would be left running after its client and the relay are gone.

* **A signal to the relay** goes on to the server at once. The server then gets a little less time
  than the client gives the relay, because SIGKILL cannot be passed on. Clients wait two seconds;
  the official TypeScript SDK waits one where it closes the input and sends SIGTERM together (it
  does that with a process it only started to see which protocol the server speaks).
* **The client only closed its side**, or died: calls that are still running are waited for. Then
  the server gets time to end by itself before it is told to.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import threading
import time
from collections.abc import Callable, Iterator
from typing import Any

#: Between SIGTERM and SIGKILL.
KILL_AFTER = 1.5
#: The same, when the input was closed in the same moment.
KILL_SOON_AFTER = 0.7
#: Ctrl-C in a terminal reaches the server as well: let it end by itself first.
AFTER_INTERRUPT = 0.5
#: After its input was closed and its last call was answered. On Windows there is no signal to pass
#: on: clients end the relay itself after two seconds, and the server has to be gone by then.
IDLE_GRACE = 10.0 if os.name == "posix" else 1.5
#: How long calls may still run after the client is gone.
BUSY_LIMIT = 600.0


class Ending:
    """Ends the process that *server* names, once the relay's client is done with it."""

    def __init__(
        self,
        server: Callable[[], subprocess.Popen[bytes]],
        *,
        left: Callable[[], None],
        busy: Callable[[], bool],
        log: Callable[..., None],
    ) -> None:
        self._server = server
        self._left = left
        self._busy = busy
        self._log = log
        self._stopping = threading.Lock()
        self._closed_at: float | None = None
        self._done = threading.Event()

    @contextlib.contextmanager
    def signals(self) -> Iterator[None]:
        """
        Pass SIGTERM, SIGHUP and SIGINT on while the block runs (POSIX, main thread).

        Python runs a signal's handler in the main thread, between two steps of it. That thread
        reads from the server: a signal that comes just before it starts to wait would be handled
        when the server next writes something, or never. So the interpreter also writes the signal's
        number to a pipe, at once and whichever thread got it, and a thread of our own reads that.
        """
        before: dict[int, Any] = {}
        if os.name != "posix" or threading.current_thread() is not threading.main_thread():
            yield
            return
        ours, wakeup = os.pipe()
        os.set_blocking(wakeup, False)
        fd_before = signal.set_wakeup_fd(wakeup, warn_on_full_buffer=False)
        stops: tuple[int, ...] = (signal.SIGTERM, signal.SIGHUP, signal.SIGINT)
        for number in stops:
            if signal.getsignal(number) is not signal.SIG_IGN:  # nohup, a background job
                before[number] = signal.signal(number, lambda *_: None)
        threading.Thread(target=self._listen, args=(ours, frozenset(before)), daemon=True).start()
        try:
            yield
        finally:
            self._done.set()
            for number, handler in before.items():
                signal.signal(number, handler)
            signal.set_wakeup_fd(fd_before)
            os.close(wakeup)  # which ends the thread

    def _listen(self, ours: int, stops: frozenset[int]) -> None:
        with open(ours, "rb", buffering=0) as numbers:
            while number := numbers.read(1):
                if number[0] in stops:
                    self._signalled(number[0])

    def _signalled(self, number: int) -> None:
        delay = AFTER_INTERRUPT if number == signal.SIGINT else 0.0
        why = f"the relay got {signal.Signals(number).name}"
        # In a thread each: SIGTERM must not wait for the time that SIGINT gives.
        threading.Thread(target=self._stop, args=(delay, why, True), daemon=True).start()

    def client_closed(self) -> None:
        """The client closed its side and the server's input is closed: see that it ends."""
        self._closed_at = time.monotonic()
        until = self._closed_at + BUSY_LIMIT
        while self._busy() and time.monotonic() < until and self._server().poll() is None:
            time.sleep(0.2)
        self._stop(IDLE_GRACE, "the client is gone and the server did not end", False)

    def _stop(self, delay: float, why: str, signalled: bool) -> None:
        if signalled:
            self._left()
        _ended(self._server(), delay)
        with self._stopping:  # SIGINT and then SIGTERM is how some clients end a server
            while (server := self._server()).poll() is None:
                self._log("server_stopped", why=why)
                began = time.monotonic()
                server.terminate()
                if _ended(server, 0.1):
                    break
                closed = self._closed_at
                together = signalled and closed is not None and began - closed < 0.5
                if not _ended(server, (KILL_SOON_AFTER if together else KILL_AFTER) - 0.1):
                    server.kill()
                    server.wait()
        # A child of the server may still hold its output open, and the relay would read on.
        if signalled and not self._done.wait(0.4):
            os._exit(128 + signal.SIGTERM)


def _ended(server: subprocess.Popen[bytes], seconds: float) -> bool:
    try:
        server.wait(timeout=seconds)
    except subprocess.TimeoutExpired:
        return False
    return True
