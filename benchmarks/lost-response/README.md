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
| hold | the same, plus `--hold-resends 60` | **1** in 20 of 20 | "Not sent: an identical call to create_charge (request 2) is still running, so it may already have run. This request did not execute. ..." |

The baseline matches the issue: 20 of 20. StateGuard without `--hold-resends` changes nothing here:
the retry is the client's own new request, which the relay forwards (it never re-sends an uncertain
write itself, but it does not stop the client doing it). With `--hold-resends`, the retry is
answered at once and never reaches the server.

## What this does not show

- **The issue's own setup.** Separate processes over stdio instead of memory streams, a newer SDK,
  and our scripts, not theirs.
- **The cost of the hold.** A charge that is meant to run twice with the same arguments is held
  too. Nothing here measures how often that happens.
- **How long the hold lasts here.** The first answer never arrives, so the relay never learns that
  the first call ended: it counts as still running, and an identical call is held for as long as
  the relay runs, not only for the 60 s window, which starts when a call ends. A `--call-deadline`
  with `--deadline-scope all` ends it as "outcome unknown", and the window then starts. Whether the
  client's own `notifications/cancelled` should start the window is an open question for
  StateGuard.
- **Agents.** The retry here is a fixed rule of the application, not a model's decision.

## Files and reproduction

- `server.py`: the MCP server (`MCPServer`, stdio) with `create_charge`, one ledger row per run.
- `drop_first_answer.py`: a stdio shim that drops the server's answer to the first `tools/call`.
- `run.py`: the client and the three arms. `effects.json`: `create_charge` declared
  `non_idempotent`.
- `results.jsonl`: one line per run: arm, effects, what each attempt returned.

```bash
pip install "sguard[mcp]"          # --hold-resends needs main for now: pip install -e <checkout>
python run.py --runs 20 --stateguard "$(command -v stateguard)"
```

About 4 minutes for the three arms.
