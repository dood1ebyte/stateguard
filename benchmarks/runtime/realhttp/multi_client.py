"""
The measured MCP client for R1 (TEST-ONLY): the official Python SDK (mcp 2.x) over Streamable
HTTP, making several calls of one tool, one after another, on one session. If the session breaks,
the call it broke on is recorded as the client saw it and the next call starts a new session, as
an application would reconnect; no call is sent twice unless --naive (one blind resend after any
failure, no key). Prints one JSON line: ``{"calls": [{"first", "final", "retried"}, ...]}`` in
the order of the texts given.

usage: multi_client.py URL TOOL TEXTS_JSON [--wait S] [--naive]
  With TOOL "-" (Phase 2 S6, mixed reads and writes), TEXTS_JSON is a list of [tool, arguments]
  pairs. Each outcome carries "latency_s", from the call's start to its answer (or its end).
  --reconnect (S6): a session that cannot be opened (initialize fails, as while a crashed
  server restarts) is tried again every 0.25 s for up to --wait seconds before the call waiting
  for it fails, as an application reconnects; without it the waiting call fails at once (R1).
"""

import argparse
import json
import time

import anyio
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from mcp.shared.exceptions import MCPError


def _error(exc):
    return {"status": "mcp_error", "code": exc.code, "message": exc.message[:300],
            "data": exc.data if isinstance(exc.data, dict) else None}


def _crash(exc):
    inner = exc
    while isinstance(inner, BaseExceptionGroup) and inner.exceptions:
        inner = inner.exceptions[0]
    if isinstance(inner, MCPError):
        return _error(inner)
    if isinstance(inner, TimeoutError):
        return {"status": "timeout"}
    return {"status": "crash", "error": f"{type(inner).__name__}: {str(inner)[:200]}"}


def _ok(outcome):
    return outcome["status"] == "result" and not outcome["is_error"]


class Calls:
    def __init__(self, texts, naive):
        self.todo = list(enumerate(texts))
        self.naive = naive
        self.seen = {}
        self.started = None
        self.handshook = False  # this session finished initialize and tools/list
        self.waiting_since = None  # when the head call began waiting for a session

    def settle(self, outcome):
        """The call at the head of the queue ended with *outcome*."""
        if self.started is not None:
            outcome = {**outcome, "latency_s": round(time.monotonic() - self.started, 4)}
            self.started = None
        self.waiting_since = None
        index, text = self.todo.pop(0)
        entry = self.seen.setdefault(index, {"first": outcome, "retried": False})
        entry["final"] = outcome
        if self.naive and not _ok(outcome) and not entry["retried"]:
            entry["retried"] = True
            self.todo.insert(0, (index, text))


async def drain(url, tool, calls, wait):
    async with streamable_http_client(url) as (read, write), ClientSession(read, write) as session:
        with anyio.fail_after(20):
            await session.initialize()
            await session.list_tools()
        calls.handshook = True
        while calls.todo:
            _, text = calls.todo[0]
            name, arguments = (text[0], text[1]) if tool == "-" else (tool, {"text": text})
            calls.started = time.monotonic()
            try:
                with anyio.fail_after(wait):
                    result = await session.call_tool(name, arguments)
            except MCPError as exc:
                calls.settle(_error(exc))
                continue
            except TimeoutError:
                calls.settle({"status": "timeout"})
                continue
            body = "".join(getattr(b, "text", "") for b in result.content)
            calls.settle({"status": "result", "is_error": bool(result.is_error),
                          "text": body[:500], "meta": result.meta or {}})


def main():
    p = argparse.ArgumentParser()
    p.add_argument("url")
    p.add_argument("tool")
    p.add_argument("texts")
    p.add_argument("--wait", type=float, default=8.0)
    p.add_argument("--naive", action="store_true")
    p.add_argument("--reconnect", action="store_true")
    a = p.parse_args()
    calls = Calls(json.loads(a.texts), a.naive)
    t0 = time.monotonic()
    sessions = 0
    while calls.todo:
        sessions += 1
        calls.handshook = False
        if calls.waiting_since is None:
            calls.waiting_since = time.monotonic()
        try:
            anyio.run(drain, a.url, a.tool, calls, a.wait)
        except KeyboardInterrupt:
            raise
        except BaseException as exc:  # the session broke: the call it broke on ends with it
            since = calls.waiting_since
            if a.reconnect and not calls.handshook and since is not None and (
                time.monotonic() - since < a.wait
            ):
                time.sleep(0.25)  # no session yet: try again within the call's wait
                continue
            if calls.todo:
                calls.settle(_crash(exc))
    out = {"calls": [calls.seen[i] for i in sorted(calls.seen)], "sessions": sessions,
           "latency_s": round(time.monotonic() - t0, 3)}
    print(json.dumps(out))


if __name__ == "__main__":
    main()
