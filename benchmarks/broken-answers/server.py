"""
A practice shop (standard library only) whose refund tool breaks the answer it promised.

The refund is carried out and written to $SHOP_LOG each time. $SHOP_ANSWER sets what comes back:
"good", "text" (the amount as text), "null" (an optional field is null), "missing" (a required
field is not there) or "none" (no structured answer at all).
"""

import json
import os
import sys

ANSWER = os.environ.get("SHOP_ANSWER", "good")
REFUND = {
    "name": "refund_order",
    "description": "Refund an order, in full or in part.",
    "inputSchema": {
        "type": "object",
        "properties": {
            "order_id": {"type": "string"},
            "amount": {"type": "number", "description": "In USD."},
        },
        "required": ["order_id", "amount"],
        "additionalProperties": False,
    },
    "outputSchema": {
        "type": "object",
        "properties": {
            "refund_id": {"type": "string"},
            "amount": {"type": "number"},
            "status": {"type": "string"},
            "note": {"type": "string"},
        },
        "required": ["refund_id", "amount", "status"],
    },
    "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False},
}


def refund(arguments: dict) -> dict:
    log = os.environ["SHOP_LOG"]
    with open(log, "a", encoding="utf-8") as book:
        book.write(json.dumps(arguments) + "\n")
    with open(log, encoding="utf-8") as book:
        number = len(book.readlines())
    answer = {"refund_id": f"re_{700 + number}", "amount": arguments["amount"], "status": "done"}
    if ANSWER == "text":
        answer["amount"] = f"{float(answer['amount']):.2f}"
    elif ANSWER == "null":
        answer["note"] = None
    elif ANSWER == "missing":
        del answer["status"]
    result = {"content": [{"type": "text", "text": json.dumps(answer)}], "isError": False}
    return result if ANSWER == "none" else {**result, "structuredContent": answer}


def main() -> None:
    for line in sys.stdin:
        message = json.loads(line)
        if "id" not in message:
            continue
        method, params = message["method"], message.get("params") or {}
        reply = {"jsonrpc": "2.0", "id": message["id"]}
        if method == "initialize":
            reply["result"] = {
                "protocolVersion": "2025-06-18",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "practice-shop", "version": "1.0"},
            }
        elif method == "tools/list":
            reply["result"] = {"tools": [REFUND]}
        elif method == "tools/call" and params["name"] == "refund_order":
            reply["result"] = refund(params["arguments"])
        elif method == "ping":
            reply["result"] = {}
        else:
            reply["error"] = {"code": -32601, "message": "Method not found"}
        print(json.dumps(reply), flush=True)


main()
