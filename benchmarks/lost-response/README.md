# The lost-response retry of MCP issue #3394, with StateGuard

Run on 2026-12-19. A reconstruction, from its description, of the reproduction in
[modelcontextprotocol/modelcontextprotocol#3394](https://github.com/modelcontextprotocol/modelcontextprotocol/issues/3394):
the answer to a `tools/call` of a non-idempotent tool is lost after the tool ran, the client times
out and sends `notifications/cancelled`, and the application calls again once, with identical
arguments and a new request id. The issue reports "2 external effects for 1 logical operation",
20 of 20 runs.

**This is not the issue author's code.** Their scripts are not public; the issue describes them.
Built from that description: the official Python SDK (`mcp` 2.4.0 here, 2.2.0 in the issue), a tool
that writes one ledger row per run, the first answer dropped after the tool returned, a 2 s client
timeout, one retry with identical arguments. One difference: the issue ran client and server in one
process over memory streams; here they are separate processes over stdio, so that a relay can stand
between them.

## Result

20 runs per arm, effects counted in the ledger file, never from what the client was told.

| arm | between client and server | effects per run | what the retry got |
|---|---|---|---|
| baseline | nothing | **2** in 20 of 20 | `charged ...` (a second charge) |
| auto | `stateguard relay stdio --retry auto --effects effects.json` | **2** in 20 of 20 | `charged ...` (a second charge) |
| hold | the same, plus `--hold-resends 60` | **1** in 20 of 20 | "Not sent: an identical call to create_charge (request 2) was cancelled by the client 0 s ago, its outcome unknown, so it may already have run. This request did not execute. ..." |

The baseline matches the issue: 20 of 20. StateGuard without `--hold-resends` changes nothing here:
the retry is the client's own new request, which the relay forwards (it never re-sends an uncertain
write itself, but it does not stop the client doing it). With `--hold-resends`, the retry is
answered at once and never reaches the server.

Run again on 2026-12-25 with `sguard` 0.3.0 from PyPI and `mcp` 2.4.1, 20 runs per arm in four parallel
batches of five: the same counts in every arm (`results-0.3.0.jsonl`).

## What this does not show

- **The issue's own setup.** Separate processes over stdio instead of memory streams, a newer SDK,
  and our scripts, not theirs.
- **The cost of the hold.** A charge that is meant to run twice with the same arguments is held
  too. Nothing here measures how often that happens.
- **How long the hold lasts.** The first answer never arrives. In the first version of this run
  (19 Dec, 03:16 UTC), the relay therefore counted the first call as running forever, and an
  identical call was held for as long as the relay ran, not only for the 60 s window. Fixed the
  same day: the client's `notifications/cancelled`, which the SDK sends when its timeout fires,
  now ends a guarded call for the guard ("cancelled by the client", outcome unknown), and the
  window starts there. These results are from the fixed code. A client that times out without
  sending the cancellation still leaves the call running; a `--call-deadline` with
  `--deadline-scope all` bounds that.
- **Agents.** The retry here is a fixed rule of the application, not a model's decision.

## Files and reproduction

- `server.py`: the MCP server (`MCPServer`, stdio) with `create_charge`, one ledger row per run.
- `drop_first_answer.py`: a stdio shim that drops the server's answer to the first `tools/call`.
- `run.py`: the client and the three arms. `effects.json`: `create_charge` declared
  `non_idempotent`.
- `results.jsonl`, `results-0.3.0.jsonl`: one line per run: arm, effects, what each attempt returned.

```bash
pip install "sguard[mcp]"          # 0.2.1 or later for --hold-resends
python run.py --runs 20 --stateguard "$(command -v stateguard)"
```

About 4 minutes for the three arms; `--runs 5` takes about one. `--out FILE` keeps the published
`results.jsonl` as it is.
