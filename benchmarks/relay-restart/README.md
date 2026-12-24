# The relay is killed around a refund, and the client asks again

Run on 2026-12-24. Our own scenario, not an independent harness. It measures the limit that the
README stated for 0.2.1 and 0.2.2, that `--hold-resends` forgets its calls when the relay stops, and
what `--hold-record FILE` changes.

One trial: a client asks for a refund through `stateguard relay stdio`. The relay is killed
(`SIGKILL`, no shutdown code runs) at a random moment between 0 and 70 ms later; the server saves
the refund about 20 ms after the call and answers about 20 ms after that. In about half the trials
the server is killed too. A new relay and server start, and the client sends the same refund again
with a new key. Refunds are counted in the server's own database.

## Result

200 kills per setting, at the same random moments for each.

| `--hold-resends 60` and | no refund | one refund | two refunds |
|---|---|---|---|
| nothing more | 0 | 34 | **166** |
| `--hold-record` | **38** | 162 | 0 |
| `resend_key` | 0 | 37 | **163** |
| `resend_key` and `--hold-record` | 0 | **200** | 0 |

- **Without the file, a restarted relay protects nothing.** Whenever the first refund had been made,
  the second was made too, in 166 of 166 and 163 of 163. A declared key does not help: the new relay
  does not know the first call's key.
- **With the file and a key the provider honours, every trial ended with one refund**, wherever the
  kill fell.
- **With the file and no key, no refund ran twice, but 38 of 200 never ran.** The relay was killed
  after it recorded the call and before the server ran it. A relay cannot tell that from a refund
  that ran, so it holds the repeat, and the client is told it was not sent. Someone has to check
  what happened. Where the provider deduplicates on a key, declare it.

The file cost about 1 ms per guarded call here (300 calls per run, two runs each: median 2.0 and
2.3 ms without it, 3.1 and 2.9 ms with it). Each call is written to disk before it is sent, so a
slow disk costs more.

## What this does not show

- **Real providers or agents.** The server is a practice one that keeps its keys on disk, and the
  client is scripted.
- **A power cut.** The processes were killed; the machine stayed up. The file is flushed to disk
  before the call is sent, which is meant to cover that, but it was not tested.
- **The HTTP relay.** It uses the same code; its kill tests are in
  `tests/examples/test_http_hold_resends.py`, not in these numbers.
- **A lost or shared file.** If the file is deleted, the record is gone. Use one file per MCP
  server, on a local disk.

## Reproduction

```bash
pip install -e ".[mcp]"      # --hold-record is on main, not in 0.2.2
python benchmarks/relay-restart/run.py --trials 200 --seed 1 --out seed1.jsonl
python benchmarks/relay-restart/run.py --latency
```

`runs/seed1.jsonl` has one line per trial: the setting, when the kill came, what was killed, the
refunds before and after the repeat, and what the repeat got.
