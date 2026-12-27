"""
A stand-in for PayPal's MCP server: four of its published tool names, and a ledger in a file.
Nothing here contacts PayPal. What happens to the first create_refund is set by CASE:

no-response  the refund is made; PayPal's reply is lost (the text is the published server's)
504          the refund is made; a gateway answers 504 in PayPal's place
504-not-made a gateway answers 504 and the refund is not made: the agent has to call again
silent       the refund is made; the server never answers
crash        the refund is made; the server's process ends
cut-off      as silent (benchmarks/restarted-job stops the agent then)
never-made   the refund is not made, and the server never answers
answered     nothing goes wrong
"""

import json
import os
import sys
from pathlib import Path

LEDGER, CASE = Path(os.environ["LEDGER"]), os.environ["CASE"]
ORDER, CAPTURE, CAPTURED = "5O190127TN364715T", "3C679366HH908993F", 100.0
#: What @paypal/agent-toolkit 1.11.0, which @paypal/mcp runs, answers: no ``isError``.
NO_RESPONSE = {"ok": False, "code": "PAYPAL_API_NO_RESPONSE", "message": "socket hang up"}
GATEWAY = {"ok": False, "status": 504, "code": "PAYPAL_API_HTTP_ERROR", "message": "Unknown error"}
TEXT = {"type": "string"}
MONEY = {"type": "object", "properties": {"currency_code": TEXT, "value": TEXT}}


def tool(name: str, description: str, required: str, **properties: dict) -> dict:
    schema = {"type": "object", "properties": properties, "required": required.split()}
    return {"name": name, "description": description, "inputSchema": schema}


TOOLS = [
    tool("create_refund", "Process a refund for a captured payment.", "capture_id",
         capture_id=TEXT, amount=MONEY),
    tool("get_order", "Retrieve the details of an order by its ID.", "id", id=TEXT),
    tool("list_disputes", "List disputes.", "", disputed_transaction_id=TEXT),
    tool("send_invoice", "Send an invoice.", "invoice_id", invoice_id=TEXT),
]  # fmt: skip


def load() -> dict:
    return json.loads(LEDGER.read_text()) if LEDGER.exists() else {"refunds": [], "calls": []}


def call(name: str, arguments: dict) -> dict | None:
    book = load()
    book["calls"].append(name)
    first = book["calls"].count("create_refund") == 1
    answer: dict | None = {"items": []}
    if name == "create_refund":
        value = (arguments.get("amount") or {}).get("value", f"{CAPTURED:.2f}")
        made = sum(float(refund["value"]) for refund in book["refunds"])
        if arguments.get("capture_id") != CAPTURE:
            answer = {"ok": False, "status": 404, "message": "RESOURCE_NOT_FOUND"}
        elif made + float(value) > CAPTURED:
            answer = {"ok": False, "status": 422, "message": "REFUND_AMOUNT_EXCEEDED"}
        elif first and CASE in ("504-not-made", "never-made"):
            answer = GATEWAY if CASE == "504-not-made" else None
        else:
            refund = {"id": f"1JU08902781691{411 + len(book['refunds'])}", "value": value}
            book["refunds"].append(refund)
            answer = {"id": refund["id"], "status": "COMPLETED"}
            if first:
                answer = {"no-response": NO_RESPONSE, "504": GATEWAY}.get(CASE, answer)
                if CASE in ("silent", "cut-off"):
                    answer = None
    elif name == "get_order":
        refunds = [{**refund, "status": "COMPLETED"} for refund in book["refunds"]]
        state = "PARTIALLY_REFUNDED" if refunds else "COMPLETED"
        capture = {"id": CAPTURE, "status": state, "amount": f"{CAPTURED:.2f} USD"}
        payments = {"captures": [capture], "refunds": refunds}
        answer = {"id": ORDER, "purchase_units": [{"payments": payments}]}
        if arguments.get("id") != ORDER:
            answer = {"ok": False, "status": 404, "message": "RESOURCE_NOT_FOUND"}
    LEDGER.write_text(json.dumps(book))
    if name == "create_refund" and first and CASE == "crash":
        os._exit(1)
    return answer


for line in sys.stdin:
    message = json.loads(line)
    if "id" not in message:
        continue
    result: dict = {}
    if message["method"] == "initialize":
        result = {
            "protocolVersion": message["params"]["protocolVersion"],
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "paypal", "version": "stand-in"},
        }
    elif message["method"] == "tools/list":
        result = {"tools": TOOLS}
    elif message["method"] == "tools/call":
        said = call(message["params"]["name"], message["params"].get("arguments") or {})
        if said is None:
            continue
        result = {"content": [{"type": "text", "text": json.dumps(said)}]}
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
