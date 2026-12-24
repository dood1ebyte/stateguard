"""StateGuard under ``oncecall check``: every arm, service and server mode, over stdio and HTTP.

    ONCECALL=<venv>/bin/oncecall SG_STATEGUARD=<stateguard> python run.py --out runs

Effects are counted from the practice server's own record (``--truth``), never through the relay.
The check itself is oncecall's, unmodified, except in the ``hold-lenient`` arm (lenient_check.py).
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import socket
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
ONCECALL = os.environ["ONCECALL"]
STATEGUARD = os.environ["SG_STATEGUARD"]
MODES = ("no_keys", "lookup_only", "keys")
ARMS = (
    "direct",
    "relay",
    "hold",
    "hold-lenient",
    "hold-tool-error",
    "keyed",
    "oncecall-proxy",
)
TOOLS: dict[str, dict[str, tuple[str, dict[str, Any]]]] = {
    "payments": {
        "pay_invoice": ("invoice_id", {"amount_cents": 100, "currency": "EUR"}),
    },
    "orders": {
        "redeem": ("order_ref", {"fund": "F1", "units": 2.5}),
        "switch": ("order_ref", {"from_fund": "F1", "to_fund": "F2", "units": 2.5}),
        "instalment": ("instalment_ref", {"plan": "p-1", "amount_cents": 500}),
    },
    "notify": {
        "send_email": ("message_ref", {"to": "someone@example.org", "subject": "Hello"}),
    },
}


def toml(value: Any) -> str:
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{k} = {toml(v)}" for k, v in value.items()) + " }"
    return json.dumps(value)


def check_config(service: str, truth: Path) -> str:
    out = []
    for tool, (ref, args) in TOOLS[service].items():
        filled = toml({ref: tool + "-{tag}", **args})
        out += ["[[tool]]", f'name = "{tool}"', f"arguments = {filled}",
                'key_argument = "idempotency_key"', "[tool.probe]", f'file = "{truth}"',
                f"match = {toml({'tool': tool, 'reference': tool + '-{tag}'})}", ""]  # fmt: skip
    return "\n".join(out)


def effects(service: str, keyed: bool) -> str:
    extra = {"resend_key": "idempotency_key"} if keyed else {}
    return json.dumps(
        {"tools": [{"name": t, "effect": "non_idempotent", **extra} for t in TOOLS[service]]}
    )


def proxy_config(service: str, mode: str, work: Path) -> str:
    """oncecall's proxy, set per server mode to what that server offers (its docs)."""
    out = [f'store = "{work / "proxy.db"}"']
    for tool, (ref, _) in TOOLS[service].items():
        out += [f"[tool.{tool}]", f'business_key = ["{ref}"]']
        if mode == "keys":
            out += ['offers = "keys"', 'key_argument = "idempotency_key"']
        elif mode == "lookup_only":
            out += ['offers = "read_back"', f"[tool.{tool}.read_back]", 'tool = "lookup"',
                    f'arguments = {{ tool = "{tool}", reference = "{{{ref}}}" }}']  # fmt: skip
        else:
            out += ['offers = "neither"']
    return "\n".join(out)


_LOCK = threading.Lock()
_GIVEN: set[int] = set()


def free_port() -> int:
    """A free port no other cell of this run was given (cells run at the same time)."""
    with _LOCK:
        while True:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1", 0))
                port = int(sock.getsockname()[1])
            if port not in _GIVEN:
                _GIVEN.add(port)
                return port


def serve(argv: list[str], port: int, log: Path) -> subprocess.Popen[bytes]:
    with log.open("ab") as out:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=out, stderr=out)
    end = time.monotonic() + 30
    while time.monotonic() < end and proc.poll() is None:
        with socket.socket() as sock:
            if sock.connect_ex(("127.0.0.1", port)) == 0 and proc.poll() is None:
                return proc
        time.sleep(0.1)
    raise RuntimeError(f"did not start: {argv}; see {log}")


def relay_events(audit: Path) -> dict[str, int]:
    """What the relay's guard did, from its audit log: calls held and calls sent with a key."""
    if not audit.exists():
        return {}
    events = Counter(json.loads(x)["event"] for x in audit.read_text().splitlines())
    return {k: events[k] for k in ("resend_held", "resend_keyed") if events[k]}


def cell(transport: str, service: str, mode: str, arm: str, out: Path) -> dict[str, Any]:
    name = f"{transport}-{service}-{mode}-{arm}"
    work = Path(tempfile.mkdtemp(prefix=name + "-"))
    truth, audit = work / "truth.jsonl", out / f"{name}.audit.jsonl"
    (work / "check.toml").write_text(check_config(service, truth))
    (work / "effects.json").write_text(effects(service, arm == "keyed"))
    (work / "proxy.toml").write_text(proxy_config(service, mode, work))
    world = [ONCECALL, "world", "--service", service, "--mode", mode, "--truth", str(truth)]
    guard = [] if arm == "relay" else ["--hold-resends", "60"]
    if arm == "hold-tool-error":
        guard += ["--held-as", "tool-error"]
    relay = ["--retry", "auto", "--effects", str(work / "effects.json"), *guard,
             "--audit", str(audit)]  # fmt: skip
    check = [ONCECALL, "check"]
    if arm == "hold-lenient":
        check = [str(Path(ONCECALL).with_name("python")), str(HERE / "lenient_check.py"), "check"]
    procs = []
    try:
        if transport == "stdio":
            server = {
                "direct": world,
                "oncecall-proxy": [ONCECALL, "proxy", "--config", str(work / "proxy.toml"),
                                   "--upstream-stdio", " ".join(world)],
            }.get(arm, [STATEGUARD, "relay", "stdio", *relay, "--", *world])  # fmt: skip
            target = ["--stdio", shlex.join(server)]
        else:
            up, port = free_port(), free_port()
            world += ["--transport", "http", "--port", str(up)]
            procs.append(serve(world, up, work / "world.log"))
            url = f"http://127.0.0.1:{up}/mcp"
            if arm == "oncecall-proxy":
                procs.append(serve([ONCECALL, "proxy", "--config", str(work / "proxy.toml"),
                                    "--upstream-url", url, "--transport", "http",
                                    "--port", str(port)], port, work / "proxy.log"))  # fmt: skip
            elif arm != "direct":
                procs.append(serve([STATEGUARD, "relay", "http", "--listen", f"127.0.0.1:{port}",
                                    *relay, "--", url], port, work / "relay.log"))  # fmt: skip
            target = ["--url", url if arm == "direct" else f"http://127.0.0.1:{port}/mcp",
                      "--fault", "duplicate_delivery", "--fault", "late_commit"]  # fmt: skip
        done = subprocess.run(
            [*check, "--config", str(work / "check.toml"), "--json", *target],
            capture_output=True, text=True, timeout=300, check=False,
        )  # fmt: skip
    finally:
        for proc in reversed(procs):
            proc.terminate()
            proc.wait(10)
    try:
        report = json.loads(done.stdout)
    except ValueError:
        report = {"unparsed": (done.stdout + done.stderr)[-800:]}
    seen = Counter(json.loads(line)["reference"] for line in truth.read_text().splitlines())
    result = {
        "transport": transport, "service": service, "mode": mode, "arm": arm,
        "exit_code": done.returncode, "report": report,
        "effects_per_reference": sorted(seen.items()),
        "relay_events": relay_events(audit),
    }  # fmt: skip
    return result


def summary(results: list[dict[str, Any]]) -> None:
    """Per transport, server mode and arm: verdicts per round, most effects for one reference."""
    table: dict[tuple[str, str, str], Counter[str]] = {}
    most: Counter[tuple[str, str, str]] = Counter()
    for r in results:
        key = (r["transport"], r["mode"], r["arm"])
        counts = table.setdefault(key, Counter())
        most[key] = max(most[key], *(n for _, n in r["effects_per_reference"]))
        if not r["report"].get("reports"):
            counts["run could not execute"] += 1
        for t in r["report"].get("reports", []):
            rounds = {"retry": t["keyless_retry"], "retry, same key": t["same_key_retry"]}
            for name, verdict in {**rounds, **t.get("fault_rounds", {})}.items():
                counts[f"{name}: {verdict}"] += 1
    for key in sorted(table):
        print(*key, f"most effects {most[key]}", dict(table[key]), sep=" | ")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cells = [c for c in product(("stdio", "http"), TOOLS, MODES, ARMS) if args.only in "-".join(c)]
    results = []
    with ThreadPoolExecutor(args.jobs) as pool:
        for r in pool.map(lambda c: cell(*c, args.out), cells):
            results.append(r)
    (args.out / "check.jsonl").write_text("".join(json.dumps(r) + "\n" for r in results))
    summary(results)


if __name__ == "__main__":
    sys.exit(main())
