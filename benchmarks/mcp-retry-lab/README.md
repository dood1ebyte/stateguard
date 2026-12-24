# StateGuard under mcp-retry-lab

Run on 2026-12-24. [mcp-retry-lab](https://github.com/mekala27-45/mcp-retry-lab) 0.1.0 (Apache-2.0,
commit `5032c2c`) books the same slot twice over MCP stdio, as an agent would after losing the first
reply, and counts the bookings in SQLite. Its tool takes the idempotency key as an argument, `key`.
Everything is local: a practice booking server, no model, no real service. StateGuard is 0.2.2 as
prepared for release.

**Short version: a server that enforces keys is not enough if the client makes a new key for each
try. That booked twice in 10 of 10 runs. With the key declared (`resend_key`), StateGuard sent the
retry with the first try's key, and it was one booking in 10 of 10.** On a server that ignores the
key, `resend_key` protected nothing, as in [oncecall](../oncecall/README.md). There, `--hold-resends`
alone kept it to one booking, and the client's retry got an error instead of the booking.

## Results

Two servers, both the lab's: `guarded` enforces the key, `unsafe` ignores it. Two ways to retry: with
the **same** key (what the lab does), and with a **fresh** key each time (added here; Square's MCP
server [asks for this](https://github.com/square/square-mcp-server/issues/31)). Two clients: the
lab's own, and the official Python SDK's. Five runs per cell and client, so 10 per cell below. Both
clients and all five runs always agreed on the number of bookings.

Runs that booked twice:

| arm | `guarded`, same key | `guarded`, fresh key | `unsafe`, same key | `unsafe`, fresh key |
|---|---|---|---|---|
| no StateGuard | 0 of 10 | 10 of 10 | 10 of 10 | 10 of 10 |
| StateGuard, `--retry auto` | 0 of 10 | 10 of 10 | 10 of 10 | 10 of 10 |
| `--hold-resends 60` | 0 of 10 (1) | 0 of 10 (1) | 0 of 10 (1) | 0 of 10 (1) |
| `--hold-resends 60 --held-as tool-error` | 0 of 10 (1) | 0 of 10 (1) | 0 of 10 (1) | 0 of 10 (1) |
| `--hold-resends 60`, `resend_key` | 0 of 10 | **0 of 10** | **10 of 10** (2) | **10 of 10** (2) |

1. One booking, but the retry got "not sent", not the booking's ID, so the lab's check does not pass:
   it asks for the same ID back. Where the server and client already handle keys well (`guarded`, same
   key), holding makes the outcome worse: without it the retry gets its answer. The `hold` arms use
   `resend_ignore: ["key"]`, or a fresh key would make the retry look like a different call.
2. A wrong declaration, run on purpose. The server accepts the key and ignores it.

In every `resend_key` run on `guarded`, the retry got the first booking's ID back and the lab's check
passed. Its third call, the same key with a different slot, was still rejected by the server through
the relay: StateGuard does not treat it as a repeat, because the slot differs.

## What this says about StateGuard

- **`resend_key` also repairs a client that makes a new key per try**, as long as the rest of the
  arguments are the same and the server honours the key. This happens in practice: Square's tool
  schema tells the model to make a unique key per request, and
  [one team](https://dev.to/rakesh_kumar_04012c337851/my-ai-agent-refunded-customers-twice-the-idempotency-key-was-there-12le)
  wrote that keys built from the tool call ID let its support agent refund nine customers twice.
- **`--held-as tool-error` is readable, not universal.** The Python SDK's client returned it as a tool
  error. The lab's own client expects `structuredContent` in every tool result and stopped with a
  `KeyError`, because a held call has none. Whether a held call should carry `structuredContent` is
  open: a tool with an output schema would have to match it.
- **Holding is the wrong setting for a server that already deduplicates well.** Declare the key
  instead, or leave the guard off.

## What this does not show

- One practice server, one tool, one retry straight after the first call, one client at a time.
- The lab delivers the first reply and withholds it from the retry. No connection breaks, so this
  says nothing about lost connections. Those are in [agent-crashtest](../agent-crashtest/README.md)
  and [oncecall](../oncecall/README.md).
- The lab's PostgreSQL tests check its own store and involve no MCP traffic. They were not run.

## Files

- `run.py`: every arm. The lab's `trial()`, `Client` and `check_retry()` run unmodified; only the
  command that starts its server is wrapped. Bookings are counted in its SQLite file, not through
  the relay.
- `runs/retry.jsonl`: one line per run, 200 runs.

## Reproduce

```bash
git clone https://github.com/mekala27-45/mcp-retry-lab && git -C mcp-retry-lab checkout 5032c2c
pip install 'sguard[mcp]>=0.2.2'
export PYTHONPATH="$PWD/mcp-retry-lab/src" SG_STATEGUARD="$(command -v stateguard)"
python run.py --out runs          # about 10 seconds
```
