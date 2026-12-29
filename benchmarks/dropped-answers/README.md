# The connection breaks before the answer

Run on 2026-12-29. Scripted, with no model. A server at a URL does the work of every call, and for
the first call of each kind of work it closes the connection without answering. The client is the
official Python SDK's (2.4), and it asks once.

## Result

| Tool | Setup | Calls | Got the answer | Done twice |
|---|---|---|---|---|
| `search_products` (marked as only reading) | without | 40 | 0 | 0 |
| | `stateguard guard` | 40 | 40 | 40 |
| `create_order` | without | 40 | 0 | 0 |
| | `stateguard guard` | 40 | 0 | 0 |

A search is harmless to repeat, so StateGuard asks again and passes the answer on. It never does that
with an order. The client is told that the outcome is unknown, in place of a broken connection.

## What this does not show

How often connections break, or a client that asks again by itself. The server is a practice one, and
it always answers the second time.

## Reproduction

```bash
uv run benchmarks/dropped-answers/run.py
```

`results.jsonl` has one line per call.
