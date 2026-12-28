"""``stateguard guard`` with many calls at once and a server that loses answers and crashes.

Twelve workers share one relay, as sub-agents do, and each sends a failed call again up to twice.
Whatever happens in between, no order may be refunded twice and every request gets one answer.
In the second storm the client also stops waiting too soon, as one with a short timeout does.
"""

from __future__ import annotations

import json
import os
import random
import subprocess
import sys
import threading
import time
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

#: Leaves its mark in a folder: a file per process, and a line for each refund that ran.
SERVER = """
import json, os, random, sys, threading, time
from pathlib import Path
folder, seed = Path(sys.argv[1]), sys.argv[2]
started = len(list(folder.glob("process-*")))
(folder / f"process-{started}").touch()
chance, writing, calls = random.Random(f"{seed}-{started}"), threading.Lock(), 0
def say(message, **what):
    with writing:
        print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": what}), flush=True)
def work(message, fate, wait):
    time.sleep(wait)
    call = message["params"]
    if call["name"] == "create_refund":
        with writing, open(folder / f"refunds-{started}", "a") as ran:
            ran.write(f"{call['arguments']['order_id']}\\n")
    if fate == "crash":
        os._exit(1)
    text = "ok" if fate == "fine" else "Error: internal server error."
    say(message, content=[{"type": "text", "text": text}], isError=fate != "fine")
for line in sys.stdin:
    message = json.loads(line)
    if message.get("method") == "initialize":
        say(message, protocolVersion="2025-06-18", capabilities={"tools": {}},
            serverInfo={"name": "storm", "version": "1"})
    elif message.get("method") == "tools/list":
        say(message, tools=[
            {"name": name, "annotations": {"readOnlyHint": reads}, "inputSchema": {"type": "object"}}
            for name, reads in (("get_order", True), ("create_refund", False))])
    elif "id" in message:
        calls += 1
        fate = "vague" if chance.random() < 0.15 else "fine"
        if calls == 60 and started < 3:
            fate = "crash"
        threading.Thread(target=work, args=(message, fate, chance.random() / 50)).start()
"""


class _Client:
    def __init__(self, folder: Path, seed: str) -> None:
        script = folder / "server.py"
        script.write_text(SERVER)
        guard = [sys.executable, "-m", "stateguard", "guard", "--", sys.executable, str(script)]
        self._process = subprocess.Popen(
            [*guard, str(folder), seed],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            env={**os.environ, "HOME": str(folder), "USERPROFILE": str(folder)},
        )
        self.answers: dict[str, list[dict[str, Any]]] = {}
        self._news = threading.Condition()
        self._writing = threading.Lock()
        self._reader = threading.Thread(target=self._read, daemon=True)
        self._reader.start()

    def _read(self) -> None:
        assert self._process.stdout is not None
        for line in self._process.stdout:
            message = json.loads(line)
            if "method" not in message:
                with self._news:
                    self.answers.setdefault(message["id"], []).append(message)
                    self._news.notify_all()

    def send(self, message: dict[str, Any]) -> None:
        assert self._process.stdin is not None
        with self._writing:
            self._process.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
            self._process.stdin.flush()

    def ask(
        self, name: str, method: str, params: dict[str, Any], patience: float = 30
    ) -> dict[str, Any]:
        self.send({"id": name, "method": method, "params": params})
        with self._news:
            answered = self._news.wait_for(lambda: name in self.answers, patience)
            if answered:
                return self.answers[name][0]
        assert patience < 30, f"no answer to {name}"
        self.send({"method": "notifications/cancelled", "params": {"requestId": name}})
        return {}

    def close(self) -> None:
        assert self._process.stdin is not None
        self._process.stdin.close()
        self._process.wait(20)
        self._reader.join(5)


@pytest.mark.parametrize(("seed", "patience"), [("1", 30.0), ("2", 30.0), ("3", 0.012)])
def test_nothing_runs_twice_and_every_request_gets_one_answer(
    tmp_path: Path, seed: str, patience: float
) -> None:
    client = _Client(tmp_path, seed)
    about = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {}}
    client.ask("hello", "initialize", about)
    client.send({"method": "notifications/initialized"})
    client.ask("tools", "tools/list", {})
    confirmed: set[int] = set()
    silent: list[str] = []

    def worker(number: int) -> None:
        chance = random.Random(f"{seed}/{number}")
        for order in range(number * 100, number * 100 + 30):
            tool = chance.choice(["get_order", "create_refund"])
            for attempt in range(3):
                name, call = f"{order}/{attempt}", {"name": tool, "arguments": {"order_id": order}}
                try:
                    wait = patience if attempt < 2 else 30
                    answer = client.ask(name, "tools/call", call, wait)
                except (AssertionError, OSError):
                    silent.append(name)
                    return
                if answer.get("result", {}).get("isError") is False:
                    if tool == "create_refund":
                        confirmed.add(order)
                    break
                time.sleep(0.03)  # an agent thinks before it tries again, and others go on

    workers = [threading.Thread(target=worker, args=(number,)) for number in range(12)]
    for thread in workers:
        thread.start()
    for thread in workers:
        thread.join()
    client.close()

    ran = Counter(
        int(line) for file in tmp_path.glob("refunds-*") for line in file.read_text().split()
    )
    assert len(list(tmp_path.glob("process-*"))) == 4  # it crashed three times
    assert silent == []
    assert {name for name, got in client.answers.items() if len(got) != 1} == set()
    assert {order: times for order, times in ran.items() if times > 1} == {}
    assert confirmed <= ran.keys()
    assert len(confirmed) > 100
