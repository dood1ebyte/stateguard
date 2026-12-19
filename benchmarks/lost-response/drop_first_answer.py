"""A stdio shim between an MCP client and a server that drops the answer to the first tools/call.

    python drop_first_answer.py -- <server command>

Every line passes through unchanged, except the server's answer to the first ``tools/call``: that
one is read and discarded, after the tool ran. The client never hears back, as when a response is
lost on the way. This is the fault of MCP issue #3394.
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading

command = sys.argv[sys.argv.index("--") + 1 :]
server = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
state: dict[str, object] = {"first_call": None, "dropped": False}
lock = threading.Lock()


def to_server() -> None:
    assert server.stdin is not None
    for line in sys.stdin.buffer:
        try:
            message = json.loads(line)
        except ValueError:
            message = None
        if isinstance(message, dict) and message.get("method") == "tools/call":
            with lock:
                if state["first_call"] is None:
                    state["first_call"] = message.get("id")
        server.stdin.write(line)
        server.stdin.flush()
    server.stdin.close()


threading.Thread(target=to_server, daemon=True).start()
assert server.stdout is not None
for line in server.stdout:
    try:
        message = json.loads(line)
    except ValueError:
        message = None
    with lock:
        drop = (
            isinstance(message, dict)
            and not state["dropped"]
            and state["first_call"] is not None
            and message.get("id") == state["first_call"]
            and ("result" in message or "error" in message)
        )
        if drop:
            state["dropped"] = True
    if drop:
        continue
    sys.stdout.buffer.write(line)
    sys.stdout.buffer.flush()
