"""The official Python SDK as a client of the service. Usage: sdk.py [BASE]"""

import json
import sys
import urllib.request

import anyio
from mcp import ClientSession

try:
    from mcp.client.streamable_http import streamable_http_client as connect
except ImportError:
    from mcp.client.streamable_http import streamablehttp_client as connect

base = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8787"
new = urllib.request.Request(f"{base}/new", method="POST")
room = json.load(urllib.request.urlopen(new))["room"]


async def main() -> None:
    async with connect(f"{base}/r/{room}/mcp") as streams, ClientSession(*streams[:2]) as session:
        await session.initialize()
        print(len((await session.list_tools()).tools), "tools")
        try:
            given = {"order_id": "E-5121", "day": "Monday", "parcels": 1}
            print((await session.call_tool("book_pickup", given)).content[0].text)
        except Exception as error:  # the SDK refuses an answer that breaks the promised form
            print("the SDK raises", type(error).__name__, str(error)[:80])


anyio.run(main)
state = json.load(urllib.request.urlopen(f"{base}/r/{room}/see"))
print("the book:", state["jobs"][4])
