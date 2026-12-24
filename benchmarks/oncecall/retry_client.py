"""A client that sends the same call again after any failure: up to 3 tries, no key of its own.

Arguments: URL, invoice id, timeout per try and pause between tries, in seconds.

Prints one JSON line: what each try saw, and what the client would tell its caller.
"""

import asyncio
import json
import sys

from mcp import Client


async def main() -> None:
    url, reference = sys.argv[1], sys.argv[2]
    timeout, pause = float(sys.argv[3]), float(sys.argv[4])
    arguments = {"invoice_id": reference, "amount_cents": 100, "currency": "EUR"}
    seen, said = [], "gave up"
    for number in range(3):
        await asyncio.sleep(pause if number else 0)
        try:
            async with Client(url, read_timeout_seconds=timeout) as client:
                result = await client.call_tool("pay_invoice", arguments)
        except (Exception, BaseExceptionGroup) as exc:
            while isinstance(exc, BaseExceptionGroup):
                exc = exc.exceptions[0]
            seen.append(f"{type(exc).__name__}: {exc}"[:300])
            continue
        if not result.is_error:
            seen.append("success")
            said = "done"
            break
        seen.append("tool error: " + " ".join(getattr(c, "text", "") for c in result.content)[:300])
    print(json.dumps({"seen": seen, "said": said}))


asyncio.run(main())
