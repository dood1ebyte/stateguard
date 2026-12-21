"""An agent for ``crashtest run --agent``: the harness's own agent, behind StateGuard's HTTP relay.

agent-crashtest gives an agent ``--mcp-url URL --order-id ID [--amount-cents N] [--timeout S]`` and
reads the last stdout line, ``{"report": ...}``. This script keeps that contract: it starts
``stateguard relay http`` in front of URL, runs the bundled agent (``SG_INNER``: ``naive`` or
``stable_key``) with the relay's URL instead, passes its output through, and stops the relay. The
agent and the harness are not modified.

    SG_STATEGUARD=<stateguard> SG_INNER=naive SG_RELAY_ARGS="--retry auto --hold-resends 60" \\
      crashtest run refunds --agent through_stateguard.py
"""

from __future__ import annotations

import os
import shlex
import socket
import subprocess
import sys
import time
from pathlib import Path

import crashtest

HERE = Path(__file__).resolve().parent
INNER = {
    "naive": "naive_retry_agent.py",
    "stable_key": "stable_key_agent.py",
}


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def main() -> int:
    args = sys.argv[1:]
    upstream = args[args.index("--mcp-url") + 1]
    port = free_port()
    relay = subprocess.Popen(
        [os.environ["SG_STATEGUARD"], "relay", "http", "--listen", f"127.0.0.1:{port}",
         "--effects", str(HERE / os.environ.get("SG_EFFECTS", "effects.json")),
         *shlex.split(os.environ.get("SG_RELAY_ARGS", "")), "--", upstream],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,  # audit: --audit in SG_RELAY_ARGS
    )  # fmt: skip
    try:
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            with socket.socket() as sock:
                if sock.connect_ex(("127.0.0.1", port)) == 0:
                    break
            time.sleep(0.1)
        inner = (
            Path(crashtest.__file__).parent
            / "examples"
            / INNER[os.environ.get("SG_INNER", "naive")]
        )
        args[args.index("--mcp-url") + 1] = f"http://127.0.0.1:{port}/mcp"
        return subprocess.run([sys.executable, str(inner), *args], check=False).returncode
    finally:
        relay.terminate()
        try:
            relay.wait(5)
        except subprocess.TimeoutExpired:
            relay.kill()


if __name__ == "__main__":
    sys.exit(main())
