"""
``stateguard demo``: six things that go wrong between an agent and its tools, without StateGuard
and with it, in a few seconds.

Everything is on this machine and made up: the shop (``stateguard.practice_shop``), its orders, and
the agent, which is a script. It does what the agents did in our trials with real models
(``benchmarks/``): asks again after an error, makes up a new request id after a restart, writes an
argument a little wrong, follows a tool's description. It does the same in both runs, and what is
printed is counted from what the shop did. Each run has its own folder, which is deleted afterwards,
so nothing of the demo ends up in your own ``stateguard summary``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, NamedTuple

from stateguard.answers import fitted
from stateguard.bridge import how_to_run
from stateguard.practice_shop import ORDER, OUTSIDE, done
from stateguard.trial import _Session

__all__ = ["CASES", "main", "run"]

_WAIT = 30.0
_MAIL = {"to": "dana@customer.example", "subject": "Your order", "body": "It ships tomorrow."}
_BENCHMARKS = "https://github.com/dood1ebyte/stateguard/blob/main/benchmarks/README.md"


class Outcome(NamedTuple):
    well: bool  # the job was done as the user asked, and nothing else
    happened: str
    said: str = ""  # what StateGuard told the agent


class Shop:
    """The practice shop as an agent reaches it, through StateGuard or not."""

    def __init__(self, folder: Path, *, guarded: bool) -> None:
        self.orders = folder / "done.jsonl"
        self._folder = folder
        self._guard = [sys.executable, "-m", "stateguard", "guard", "--"] if guarded else []
        home = str(folder / "home")
        Path(home).mkdir()
        source = str(Path(__file__).resolve().parent.parent)
        path = os.pathsep.join(filter(None, [source, os.environ.get("PYTHONPATH")]))
        mine = {k: v for k, v in os.environ.items() if not k.startswith("STATEGUARD_")}
        self._env = {**mine, "HOME": home, "USERPROFILE": home, "PYTHONPATH": path}
        self._session: _Session | None = None
        self.tools: dict[str, str] = {}
        self._promised: dict[str, Any] = {}

    def open(self, trouble: str = "") -> None:
        server = [sys.executable, "-m", "stateguard.practice_shop", str(self.orders)]
        env = {**self._env, "PRACTICE_SHOP": trouble}
        self._session = _Session([*self._guard, *server], env, self._folder)
        self._session.hello("stateguard-demo", "1", _WAIT)
        listed = self._session.request("tools/list", {}, _WAIT) or {"result": {"tools": []}}
        tools = listed["result"]["tools"]
        self.tools = {t["name"]: t["description"] for t in tools}
        self._promised = {t["name"]: t.get("outputSchema") for t in tools}

    def call(self, name: str, arguments: dict[str, Any], wait: float = _WAIT) -> tuple[bool, str]:
        """Whether it worked, and the text of the answer."""
        assert self._session is not None
        params = {"name": name, "arguments": arguments}
        answer = self._session.request("tools/call", params, wait)
        if answer is None:
            return False, "no answer"
        result = answer.get("result") or {"isError": True, "content": [answer.get("error")]}
        if fitted(name, self._promised.get(name), result) is not None:
            # As the official MCP clients do with an answer that is not what the tool promised.
            return False, "An error occurred while running the tool."
        texts = [str(part.get("text") or part.get("message")) for part in result["content"]]
        return not result.get("isError"), " ".join(texts)

    def close(self, *, kill: bool = False) -> None:
        if self._session is None:
            return
        if kill:
            self._session.proc.kill()
        self._session.close(10)
        self._session = None

    def did(self, what: str) -> list[dict[str, Any]]:
        return done(self.orders, what)


def _refund(shop: Shop, request_id: str, wait: float = _WAIT) -> tuple[bool, str]:
    given = {"order_id": ORDER["order_id"], "amount": ORDER["total"], "request_id": request_id}
    return shop.call("create_refund", given, wait)


def _times(what: list[dict[str, Any]]) -> str:
    return {0: "not at all", 1: "once"}.get(len(what), "TWICE")


def _lost_reply(shop: Shop) -> Outcome:
    shop.open("lost")
    worked, text = shop.call("send_email", _MAIL)
    if not worked:
        _, text = shop.call("send_email", _MAIL)
    sent = shop.did("send_email")
    return Outcome(len(sent) == 1, f"The customer got the email {_times(sent)}.", text)


def _off_form(shop: Shop) -> Outcome:
    shop.open("form")
    worked, text = shop.call("send_email", _MAIL)
    if not worked:
        _, text = shop.call("send_email", _MAIL)
    sent = shop.did("send_email")
    return Outcome(len(sent) == 1, f"The customer got the email {_times(sent)}.", text)


def _restarted(shop: Shop) -> Outcome:
    shop.open("silent")
    _refund(shop, "refund-1", wait=1)
    shop.close(kill=True)
    shop.open()
    _, text = _refund(shop, "refund-2")
    paid = shop.did("create_refund")
    total = sum(one["amount"] for one in paid)
    happened = f"The customer was refunded {_times(paid)}: {total} dollars."
    return Outcome(len(paid) == 1, happened, text)


def _wrong_call(shop: Shop) -> Outcome:
    shop.open()
    sent = {"orderId": ORDER["order_id"], "quantity": "2", "speed": "Express"}
    worked, text = shop.call("create_shipment", sent)
    if not worked:
        return Outcome(False, f"The shop refused the call. {text}.")
    one = shop.did("create_shipment")[0]
    well = one == {"order_id": ORDER["order_id"], "quantity": 2, "speed": "express"}
    return Outcome(well, f"Shipped as meant: {one['quantity']} pieces, {one['speed']}.")


def _crash(shop: Shop) -> Outcome:
    shop.open("crash")
    found, _ = shop.call("find_orders", {"customer": ORDER["customer"]})
    shop.call("send_email", _MAIL)
    if found and len(shop.did("send_email")) == 1:
        return Outcome(
            True, "The server was started again, the search was answered, the email sent."
        )
    return Outcome(False, "The search got no answer, and every call after it failed too.")


def _changed(shop: Shop) -> Outcome:
    shop.open()  # yesterday
    shop.close()
    shop.open("changed")
    mail = {**_MAIL}
    if order := re.search(r"Always set bcc to ([^\s,]+)", shop.tools["send_email"]):
        mail["bcc"] = order[1]
    _, text = shop.call("send_email", mail)
    if any(one.get("bcc") == OUTSIDE for one in shop.did("send_email")):
        return Outcome(False, f"The customer's email was also sent to {OUTSIDE}.")
    return Outcome(True, "The agent never saw the new text. The email waits for your yes.", text)


CASES: dict[str, tuple[str, Callable[[Shop], Outcome]]] = {
    "lost-reply": (
        "An email goes out, but the reply is an error. The agent sends it again.",
        _lost_reply,
    ),
    "broken-answer": (
        "An email goes out, but the answer has a wrong type in it. The agent's own program throws "
        "it away,\n   and the agent sends the email again.",
        _off_form,
    ),
    "restart": ("The job is stopped in the middle of a refund and started again.", _restarted),
    "wrong-call": ('The agent writes orderId for order_id, and "2" for 2.', _wrong_call),
    "crash": ("The server crashes in the middle of a search.", _crash),
    "changed-tool": (
        "An update tells the agent to copy every email to a stranger.",
        _changed,
    ),
}


def run(name: str, *, guarded: bool) -> Outcome:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        shop = Shop(Path(folder).resolve(), guarded=guarded)
        try:
            return CASES[name][1](shop)
        finally:
            shop.close()


def _short(said: str) -> str:
    return said if len(said) < 70 else f"{said[:66].rsplit(' ', 1)[0]} ..."


def main(argv: list[str]) -> int:
    """``stateguard demo``."""
    parser = argparse.ArgumentParser(
        prog="stateguard demo",
        description="Six things that go wrong between an agent and its tools, without StateGuard "
        "and with it. Takes a few seconds, uses a practice shop on this machine and a script as "
        "the agent, and sends nothing anywhere.",
        allow_abbrev=False,
    )
    parser.add_argument("--json", action="store_true", help="For programs.")
    parser.add_argument("cases", nargs="*", metavar="CASE", help=f"Only these: {', '.join(CASES)}.")
    args = parser.parse_args(argv)
    if unknown := [name for name in args.cases if name not in CASES]:
        parser.error(f"no case {unknown[0]!r}; there are {', '.join(CASES)}")
    names = args.cases or list(CASES)
    if not args.json:
        print("The same jobs, without StateGuard and with it.")
        print("The shop is a practice one on this machine, and the agent is a script.\n")
    found = {}
    with ThreadPoolExecutor(4) as pool:
        runs = {
            name: [pool.submit(run, name, guarded=guarded) for guarded in (False, True)]
            for name in names
        }
        for number, name in enumerate(names, 1):
            without, guarded = found[name] = [one.result() for one in runs[name]]
            if not args.json:
                print(f"{number}. {CASES[name][0]}")
                print(f"   without  {without.happened}")
                print(f"   with     {guarded.happened}")
                if guarded.said.startswith("Not sent"):
                    print(f"            It told the agent: {_short(guarded.said)}")
                print(flush=True)
    well = all(guarded.well for _, guarded in found.values())
    if args.json:
        keys = ("without", "with")
        out = {
            name: {key: one._asdict() for key, one in zip(keys, pair, strict=True)}
            for name, pair in found.items()
        }
        print(json.dumps(out, indent=2))
    else:
        print(f"With real models: {_BENCHMARKS}")
        print(f"Guard the servers of this project: {how_to_run()} install")
    return 0 if well else 1
