"""One refund, one slow answer, one retry. Without StateGuard, then with it.

    python examples/refund-twice/demo.py                 # the customer is refunded twice
    python examples/refund-twice/demo.py --stateguard    # refunded once

The agent is scripted, not a model: it asks for a refund, gives up after two seconds, and asks
again with a new idempotency key, as agents that make a key per call do. The refunds are then
counted in the server's own database.
"""

from __future__ import annotations

import os
import shutil
import sqlite3
import sys
import tempfile
import uuid
from pathlib import Path

import anyio
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

HERE = Path(__file__).resolve().parent
ORDER, RUPEES = "order 8812", 4999


async def agent(command: list[str]) -> None:
    server = StdioServerParameters(command=command[0], args=command[1:], env=dict(os.environ))
    with open(os.devnull, "w") as quiet:
        async with stdio_client(server, errlog=quiet) as (rx, tx), ClientSession(rx, tx) as mcp:
            await mcp.initialize()
            for attempt in (1, 2):
                key = f"try-{uuid.uuid4().hex[:6]}"
                print(f"agent   refund {ORDER}, Rs {RUPEES}   (attempt {attempt}, key {key})")
                call = {"order_id": ORDER, "rupees": RUPEES, "idempotency_key": key}
                with anyio.move_on_after(2):
                    reply = await mcp.call_tool("refund_order", call)
                    print(f"server  {reply.content[0].text}")  # type: ignore[union-attr]
                    return
                print("agent   no answer after 2 seconds, trying again")


def main() -> int:
    with tempfile.TemporaryDirectory() as folder:
        ledger = Path(folder) / "refunds.db"
        command = [sys.executable, str(HERE / "server.py"), str(ledger)]
        if "--stateguard" in sys.argv:
            stateguard = Path(sys.executable).with_name("stateguard")
            found = str(stateguard) if stateguard.exists() else shutil.which("stateguard")
            if not found:
                raise SystemExit("StateGuard is not installed: pip install 'sguard[mcp]'")
            command = [found, "relay", "stdio", "--retry", "auto", "--hold-resends", "60",
                       "--effects", str(HERE / "effects.json"), "--", *command]  # fmt: skip
        anyio.run(agent, command)
        db = sqlite3.connect(ledger)
        rows = db.execute("SELECT id, order_id, rupees FROM refunds").fetchall()
        db.close()
    print("\nThe server's database:")
    for refund, order, rupees in rows:
        print(f"  refund #{refund}   {order}   Rs {rupees}")
    print(f"Customer was owed Rs {RUPEES} and got Rs {sum(row[2] for row in rows)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
