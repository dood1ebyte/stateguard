"""The server ends when its client is done with it, also when it ignores the end of its input."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from stateguard.relay import ending
from stateguard.relay.ending import Ending

#: Reads one line, answers it, and then ignores that its input was closed.
STUBBORN = """
import json, os, signal, sys, time
if "deaf" in sys.argv:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
if "child" in sys.argv:
    import subprocess
    subprocess.Popen([sys.executable, "-c", "import time; time.sleep(8)"])
message = json.loads(sys.stdin.readline())
answer = {"jsonrpc": "2.0", "id": message["id"], "result": {"pid": os.getpid()}}
print(json.dumps(answer), flush=True)
time.sleep(60)
"""

posix = pytest.mark.skipif(os.name != "posix", reason="signals")


@pytest.fixture(autouse=True)
def signals_arrive() -> Iterator[None]:
    """A shell's `&` and nohup make a program ignore some signals. The relay respects that."""
    names = ("SIGINT", "SIGTERM", "SIGHUP")  # no SIGHUP on Windows
    ignored = [n for n in names if hasattr(signal, n) and _handler(n) is signal.SIG_IGN]
    for name in ignored:
        signal.signal(getattr(signal, name), signal.SIG_DFL)
    yield
    for name in ignored:
        signal.signal(getattr(signal, name), signal.SIG_IGN)


def _handler(name: str) -> Any:
    return signal.getsignal(getattr(signal, name))


@pytest.fixture
def script(tmp_path: Path) -> Path:
    path = tmp_path / "server.py"
    path.write_text(STUBBORN)
    return path


def relay(script: Path, *how: str) -> tuple[subprocess.Popen[bytes], int]:
    command = [sys.executable, "-m", "stateguard", "relay", "stdio", "--no-audit", "--"]
    process = subprocess.Popen(
        [*command, sys.executable, str(script), *how], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    assert process.stdin is not None and process.stdout is not None
    process.stdin.write(b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n')
    process.stdin.flush()
    return process, json.loads(process.stdout.readline())["result"]["pid"]


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@posix
@pytest.mark.parametrize("name", ["SIGTERM", "SIGINT", "SIGHUP"])  # no SIGHUP on Windows
def test_a_signal_to_the_relay_ends_the_server(script: Path, name: str) -> None:
    process, server = relay(script)
    assert process.stdin is not None
    process.stdin.close()
    process.send_signal(getattr(signal, name))
    assert process.wait(timeout=10) == 128 + signal.SIGTERM
    assert not alive(server)


#: A relay whose main thread waits for the server's output and does not notice the signal.
UNNOTICED = """
import signal, subprocess, sys, threading, time
from stateguard.relay.ending import Ending
server = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(8)"],
                          stdout=subprocess.PIPE)
def by_another_thread():
    time.sleep(0.3)
    signal.pthread_kill(threading.get_ident(), signal.SIGTERM)
ending = Ending(lambda: server, left=lambda: None, busy=lambda: False, log=lambda *a, **k: None)
with ending.signals():
    threading.Thread(target=by_another_thread).start()
    server.stdout.read()
print(server.wait())
"""


@posix
def test_a_signal_the_main_thread_does_not_notice() -> None:
    """
    It may come just before the relay waits for the server's next line, and Python would only handle
    it after that line. A signal that another thread receives is the same case, every time.
    """
    began = time.monotonic()
    ran = subprocess.run([sys.executable, "-c", UNNOTICED], capture_output=True, text=True)
    assert time.monotonic() - began < 6
    assert (ran.stdout, ran.returncode) in (
        (f"{-signal.SIGTERM}\n", 0),
        ("", 128 + signal.SIGTERM),  # a slow machine: the relay gave up on its main thread
    )


@posix
@pytest.mark.parametrize("how", ["deaf", "child"])
def test_it_ends_in_time_whatever_the_server_does(script: Path, how: str) -> None:
    """Clients kill the relay about two seconds after SIGTERM, and that cannot be passed on."""
    process, server = relay(script, how)
    began = time.monotonic()
    process.send_signal(signal.SIGINT)
    time.sleep(0.1)
    process.send_signal(signal.SIGTERM)
    process.wait(timeout=10)
    assert time.monotonic() - began < ending.KILL_AFTER + 1.5
    assert not alive(server)


@posix
def test_a_client_that_closes_and_signals_at_once(script: Path) -> None:
    """The official TypeScript SDK, with a process it only started to see what the server speaks."""
    process, server = relay(script, "deaf")
    assert process.stdin is not None
    process.stdin.close()
    process.send_signal(signal.SIGTERM)
    time.sleep(1.0)
    process.kill()
    process.wait(timeout=10)
    assert not alive(server)


@pytest.fixture
def server(script: Path) -> Iterator[subprocess.Popen[bytes]]:
    process = subprocess.Popen(
        [sys.executable, str(script)], stdin=subprocess.PIPE, stdout=subprocess.PIPE
    )
    yield process
    process.kill()
    process.wait()


def test_a_client_that_only_closed_its_side(
    server: subprocess.Popen[bytes], monkeypatch: pytest.MonkeyPatch
) -> None:
    """It gets time to end by itself, and a call that is still running is waited for."""
    monkeypatch.setattr(ending, "IDLE_GRACE", 0.3)
    logged: list[Any] = []
    until = time.monotonic() + 1

    def busy() -> bool:
        assert server.poll() is None
        return time.monotonic() < until

    Ending(
        lambda: server, left=lambda: None, busy=busy, log=lambda *a, **k: logged.append((a, k))
    ).client_closed()
    assert server.poll() is not None
    assert time.monotonic() >= until + 0.3
    assert [a for a, _ in logged] == [("server_stopped",)]


def test_a_server_that_ends_by_itself_is_left_alone(tmp_path: Path) -> None:
    process = subprocess.Popen([sys.executable, "-c", "pass"])
    logged: list[Any] = []
    Ending(
        lambda: process, left=lambda: None, busy=lambda: False, log=lambda *a, **k: logged.append(a)
    ).client_closed()
    assert process.returncode == 0 and logged == []
