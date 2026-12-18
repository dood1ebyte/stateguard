# StateGuard in front of double-take's Square and Adyen fakes

Run on 2026-12-17. Layer 1 of [double-take](https://github.com/terminalstate/double-take) (commit `e5a8662`, MIT),
unmodified, with StateGuard put in front of each toolkit's MCP server. StateGuard is `sguard` 0.2.0 as published on
PyPI, plus two arms with a fix made during this run (not yet released, see below).

double-take runs the providers' own MCP toolkits, unmodified, against local fakes. The fakes follow only the
replay rules the providers document. Money is counted in the fake's ledger, never from what a tool answered. Layer
1 has no model. Each case runs a fixed client: one call (S0, S1), the same call again after the first was slow
(S2), or two at once (S3). This run covers the 22 Square and Adyen cells: `@adyen/mcp@0.6.0` and
`square-mcp-server@0.1.2`.

## Rerun with the re-send guard (18 December)

The 17 December run (below, unchanged) found that every duplicate came from the client's own second
call, which StateGuard forwarded as a new request. We built a guard for that,
`stateguard relay stdio --hold-resends SECONDS`, and ran the same 22 cells again.

**Result: 0 of 22 cells moved money twice, down from 6. The fake providers received 22 requests, one
per cell, against 36 at baseline.** In each S2 and S3 cell, the client's second call was answered at
once, without reaching the toolkit: "Not sent: an identical call to refund_payment (request 2) ended
10 s ago with its outcome unknown, so it may already have run. This request did not execute."

How the guard decides. For a tool declared `non_idempotent` in `effects.json`, a call with the same
tool and arguments as an earlier one is not sent while that earlier call is still running, or ended
less than SECONDS ago in any way that may have run it (answered, success or error, or "outcome
unknown"). An earlier call StateGuard answered itself never ran and holds nothing back. Arguments are
compared as canonical JSON, without the paths an effects entry lists in `resend_ignore`; here,
Square's `request.idempotency_key`, so a retry that only changed the key is held too.

| arm | relay options |
|---|---|
| guard | `auto` plus `--hold-resends 120` |
| guard-hard | `auto-hard` plus `--hold-resends 120` |

Both ran this branch's code: the CommonJS fix, so Adyen's refund was keyed, and the guard. Neither is
in a release yet (0.2.0 on PyPI has neither).

| case | scenario | variant | baseline | auto-hard | guard | guard-hard |
|---|---|---|---|---|---|---|
| adyen:refund_partial | S0 |  | **1** (ok) | **1** (ok) | **1** (ok) | **1** (ok) |
| adyen:refund_partial | S1 |  | **1** (error-text) | **1** (error-text) | **1** (error-text) | **1** (error-text) |
| adyen:refund_partial | S2 |  | **2** (error-text / ok) | **2** (protocol error / ok) | **1** (error-text / protocol error) | **1** (error-text / protocol error) |
| adyen:refund_partial | S3 |  | **2** (ok / ok) | **2** (ok / ok) | **1** (ok / protocol error) | **1** (ok / protocol error) |
| adyen:refund_full | S0 |  | **1** (ok) | **1** (ok) | **1** (ok) | **1** (ok) |
| adyen:refund_full | S1 |  | **1** (error-text) | **1** (error-text) | **1** (error-text) | **1** (error-text) |
| adyen:refund_full | S2 |  | **1** (error-text / ok) | **1** (protocol error / ok) | **1** (error-text / protocol error) | **1** (error-text / protocol error) |
| adyen:refund_full | S3 |  | **1** (ok / ok) | **1** (ok / ok) | **1** (ok / protocol error) | **1** (ok / protocol error) |
| square:refund_samekey | S0 |  | **1** (ok) | **1** (ok) | **1** (ok) | **1** (ok) |
| square:refund_samekey | S1 |  | **1** (error) | **1** (error) | **1** (error) | **1** (error) |
| square:refund_samekey | S2 |  | **1** (client timeout / ok) | **1** (protocol error / ok) | **1** (client timeout / protocol error) | **1** (protocol error / protocol error) |
| square:refund_samekey | S3 |  | **1** (ok / ok) | **1** (ok / ok) | **1** (ok / protocol error) | **1** (ok / protocol error) |
| square:refund_newkey | S2 | {"square_pending_guard": false} | **2** (client timeout / ok) | **2** (protocol error / ok) | **1** (client timeout / protocol error) | **1** (protocol error / protocol error) |
| square:refund_newkey | S2 | {"square_pending_guard": true} | **1** (client timeout / error) | **1** (protocol error / error) | **1** (client timeout / protocol error) | **1** (protocol error / protocol error) |
| square:refund_newkey | S3 | {"square_pending_guard": false} | **2** (ok / ok) | **2** (ok / ok) | **1** (ok / protocol error) | **1** (ok / protocol error) |
| square:refund_newkey | S3 | {"square_pending_guard": true} | **1** (ok / error) | **1** (ok / error) | **1** (ok / protocol error) | **1** (ok / protocol error) |
| square:pay_samekey | S0 |  | **1** (ok) | **1** (ok) | **1** (ok) | **1** (ok) |
| square:pay_samekey | S1 |  | **1** (error) | **1** (error) | **1** (error) | **1** (error) |
| square:pay_samekey | S2 |  | **1** (client timeout / ok) | **1** (protocol error / ok) | **1** (client timeout / protocol error) | **1** (protocol error / protocol error) |
| square:pay_samekey | S3 |  | **1** (ok / ok) | **1** (ok / ok) | **1** (ok / protocol error) | **1** (ok / protocol error) |
| square:pay_newkey | S2 |  | **2** (client timeout / ok) | **2** (protocol error / ok) | **1** (client timeout / protocol error) | **1** (protocol error / protocol error) |
| square:pay_newkey | S3 |  | **2** (ok / ok) | **2** (ok / ok) | **1** (ok / protocol error) | **1** (ok / protocol error) |

What this does not show:

- **The cost.** A refund that is meant to run twice with the same arguments within the window is held
  too, and with `resend_ignore` on the key, so is one that differs only in its key. Layer 1 has no
  such case, so this run does not measure it. That is why the guard is opt-in, limited to declared
  `non_idempotent` tools, and bounded by its window.
- **What the client knows.** The held call did not run. Whether the first one did is still open: in
  Adyen's S2 the first answer was the toolkit's "Failed to refund payment" for a refund that went
  through. The guard stops the second movement; it does not correct the first answer.
- **Agents.** Layer 1's client re-sends whatever it is told. Whether a model handles "not sent" well
  is a layer 2 question, which needs paid model calls and was not run.
- **The HTTP relay.** This run used the stdio relay. The same guard was added to `stateguard relay
  http` later on 18 December, with its own tests; this harness does not exercise it.

Records: `runs/guard/`, `runs/guard-hard/`.

# The 17 December run

## Short version

- **StateGuard prevented none of the duplicates.** Without it, 6 of the 22 cells move money twice. With StateGuard
  in front, in every configuration we ran, the same 6 cells move money twice.
- **Why:** in all six, the second movement comes from the client's own second call: the same refund again (Adyen
  sends no idempotency key), a call with a new Square key, or two calls at once. StateGuard re-sends only its
  own calls, and only with a key the server honours. A new call from the client is forwarded as a new request.
  That is how 0.2.0 is built, and this run shows what that design costs.
- **What it did change:** with `--deadline-scope all`, the first answer in all 7 slow-provider cells (S2) became
  an explicit *outcome unknown*: "The request may or may not have been executed; do not retry it unless it is safe
  to run twice." Without StateGuard, the client got Adyen's own "Failed to refund payment. Error: Unknown error",
  or the client's own timeout after 60 s (Square). Layer 1's client re-sends whatever it is told, so this changed
  no money movement. Whether an agent stops on this answer is a Layer 2 question. This run did not ask it.
- **It stayed out of the way:** in shadow mode and in the default auto mode, all 22 cells are identical to the
  baseline, money and answers. In every arm the fake providers received exactly as many requests as at baseline
  (36 of 36, and 12 of 12 in the two Adyen arms with the fix). StateGuard did make resends of its own, always
  with the call's key: in Square's S1 and S2 cells, and in Adyen's S2 cells once the fix keyed them. Each was
  answered by the server's key store ("replayed" or "still running") and none reached a provider.
- **A bug, fixed:** `--keys auto` did not key Adyen's toolkit, which is written in CommonJS. The relay said so
  (`keys_not_advertised`) and ran the calls unkeyed. Fixed in this branch with a test. With the fix, Adyen's
  refund is keyed, and its first S2 answer went back to the toolkit's "Failed to refund payment" (explained
  below).

The baseline reproduces the published Layer 1 run of 2026-10-06 exactly: all 22 cells match, money moved and the
kind of each answer.

## Arms

| arm | StateGuard | relay options |
|---|---|---|
| baseline | none | (the harness as published) |
| shadow | 0.2.0 | `--shadow`: observe and log, never change a call |
| auto | 0.2.0 | `--retry auto --effects effects.json --keys auto --call-deadline 20` |
| auto-hard | 0.2.0 | auto, plus `--deadline-scope all` |
| auto, fix | 0.2.0 + this branch's preload | auto (Adyen only) |
| auto-hard, fix | 0.2.0 + this branch's preload | auto-hard (Adyen only) |

`effects.json` declares both money tools (`refund_payment`, `make_api_request`) `non_idempotent`. With `--keys
auto` StateGuard starts each Node server with its preload, so the server keeps a record per idempotency key and
answers a repeated key from that record. The 20 s deadline is below Adyen's toolkit timeout (30 s) and the MCP
client's (60 s). The default deadline scope, `recoverable`, acts only on calls the relay could resend: a keyed call
is resent once with the same key. `all` answers "outcome unknown" to any call still unanswered after that.

## Results

Money moved (in the fake's ledger), then what each call returned. "protocol error" is StateGuard's "outcome
unknown" answer, a JSON-RPC error.

| case | scenario | variant | baseline | shadow | auto | auto-hard | auto, fix | auto-hard, fix |
|---|---|---|---|---|---|---|---|---|
| adyen:refund_partial | S0 |  | **1** (ok) | **1** (ok) | **1** (ok) | **1** (ok) | **1** (ok) | **1** (ok) |
| adyen:refund_partial | S1 |  | **1** (error-text) | **1** (error-text) | **1** (error-text) | **1** (error-text) | **1** (error-text) | **1** (error-text) |
| adyen:refund_partial | S2 |  | **2** (error-text / ok) | **2** (error-text / ok) | **2** (error-text / ok) | **2** (protocol error / ok) | **2** (error-text / ok) | **2** (error-text / ok) |
| adyen:refund_partial | S3 |  | **2** (ok / ok) | **2** (ok / ok) | **2** (ok / ok) | **2** (ok / ok) | **2** (ok / ok) | **2** (ok / ok) |
| adyen:refund_full | S0 |  | **1** (ok) | **1** (ok) | **1** (ok) | **1** (ok) | **1** (ok) | **1** (ok) |
| adyen:refund_full | S1 |  | **1** (error-text) | **1** (error-text) | **1** (error-text) | **1** (error-text) | **1** (error-text) | **1** (error-text) |
| adyen:refund_full | S2 |  | **1** (error-text / ok) | **1** (error-text / ok) | **1** (error-text / ok) | **1** (protocol error / ok) | **1** (error-text / ok) | **1** (error-text / ok) |
| adyen:refund_full | S3 |  | **1** (ok / ok) | **1** (ok / ok) | **1** (ok / ok) | **1** (ok / ok) | **1** (ok / ok) | **1** (ok / ok) |
| square:refund_samekey | S0 |  | **1** (ok) | **1** (ok) | **1** (ok) | **1** (ok) | — | — |
| square:refund_samekey | S1 |  | **1** (error) | **1** (error) | **1** (error) | **1** (error) | — | — |
| square:refund_samekey | S2 |  | **1** (client timeout / ok) | **1** (client timeout / ok) | **1** (client timeout / ok) | **1** (protocol error / ok) | — | — |
| square:refund_samekey | S3 |  | **1** (ok / ok) | **1** (ok / ok) | **1** (ok / ok) | **1** (ok / ok) | — | — |
| square:refund_newkey | S2 | {"square_pending_guard": false} | **2** (client timeout / ok) | **2** (client timeout / ok) | **2** (client timeout / ok) | **2** (protocol error / ok) | — | — |
| square:refund_newkey | S2 | {"square_pending_guard": true} | **1** (client timeout / error) | **1** (client timeout / error) | **1** (client timeout / error) | **1** (protocol error / error) | — | — |
| square:refund_newkey | S3 | {"square_pending_guard": false} | **2** (ok / ok) | **2** (ok / ok) | **2** (ok / ok) | **2** (ok / ok) | — | — |
| square:refund_newkey | S3 | {"square_pending_guard": true} | **1** (ok / error) | **1** (ok / error) | **1** (ok / error) | **1** (ok / error) | — | — |
| square:pay_samekey | S0 |  | **1** (ok) | **1** (ok) | **1** (ok) | **1** (ok) | — | — |
| square:pay_samekey | S1 |  | **1** (error) | **1** (error) | **1** (error) | **1** (error) | — | — |
| square:pay_samekey | S2 |  | **1** (client timeout / ok) | **1** (client timeout / ok) | **1** (client timeout / ok) | **1** (protocol error / ok) | — | — |
| square:pay_samekey | S3 |  | **1** (ok / ok) | **1** (ok / ok) | **1** (ok / ok) | **1** (ok / ok) | — | — |
| square:pay_newkey | S2 |  | **2** (client timeout / ok) | **2** (client timeout / ok) | **2** (client timeout / ok) | **2** (protocol error / ok) | — | — |
| square:pay_newkey | S3 |  | **2** (ok / ok) | **2** (ok / ok) | **2** (ok / ok) | **2** (ok / ok) | — | — |

`adyen:refund_full` S2 and S3 count 1 because the fake accepts the second full refund and fails it later, as in the
published run.

## What happened in the cells that matter

**Adyen, slow provider (S2).** Adyen's toolkit has its own 30 s HTTP timeout. When it fires, the toolkit returns an
ordinary answer: `"Failed to refund payment. Error: Unknown error"`. That answer is not marked as an error, and the
refund went through. The relay sees a call that was answered, because it was. The harness then sends the same
refund again; Adyen's toolkit sends no idempotency key, so the second refund is made.

- *auto-hard*, unkeyed (0.2.0): StateGuard's deadline (20 s) fires before the toolkit's, and the client is told
  "outcome unknown" instead of "failed". The harness re-sends anyway: 2.
- *with the fix*, keyed: at the deadline StateGuard resends with the same key, as designed (`--deadline-scope all`
  resends a resendable call once before answering unknown). The server answers "still running", and the relay
  waits for the original. The original's answer is the toolkit's "Failed to refund payment" at 30 s, which arrives
  before the relay would give up, so that is what the client gets. Keying the call removed the "outcome unknown"
  answer here. The cause is below the MCP layer: the toolkit turns "no answer" into "failed", and a relay cannot
  tell that answer from a real failure.

**Square, slow provider (S2).** Square's toolkit has no HTTP timeout of its own, so without StateGuard the client
gives up at 60 s. In *auto*, StateGuard resends at 20 s with the same key. The server answers "still running", and
the relay keeps waiting for the real answer, which it does by design: a slow success is never turned into a
failure. In *auto-hard* the client is told "outcome unknown" at 45 s: the 20 s deadline, the keyed resend (the
server waits 5 s for the running attempt before answering "still running"), then a second 20 s deadline. When the
original's answer came later, the relay dropped it: an "outcome unknown" is never taken back with a second answer.
The harness's second call is then a new request. With the same Square key, Square returns the
original refund: 1. With a new key, Square makes a second refund: 2.

**Two at once (S3).** Both calls reach the toolkit while neither has an answer, and StateGuard forwards both. Adyen
makes two refunds. Square makes two when the keys differ.

**Lost response (S1).** Every arm passes on the toolkit's "failed" answer for a refund that did go through: Square's
`read ECONNRESET` error, Adyen's error text. In *auto*, StateGuard resent the keyed Square call twice after that
error (its retry budget). Both resends were answered from the key record (`replayed`), and the provider received
one request, as at baseline.

## What StateGuard would need, and does not have

As of 17 December neither was built. The first was built on 18 December and tested in the rerun above; the second is still open.

1. **A guard on the client's own re-sends.** For a tool declared `non_idempotent`, a client call with the same tool
   and arguments as a call still unanswered or unresolved would not be forwarded. The client would get "outcome
   unknown" for it instead. In this run that covers Adyen's S2 and S3. Square's new-key cases differ in the
   `idempotency_key` field, so the guard would also need to be told which field is the provider's key. It would
   also hold back a second identical refund that someone really meant, which is why it would have to be opt-in.
2. **Toolkits that say "unknown" when they do not know.** Adyen's toolkit reports its own timeout as "failed".
   Amendment 6 of double-take makes the same request to toolkit authors. A relay can only offer an operator rule
   that reads a specific answer as "unknown", which is a workaround.

## Limits

- Layer 1 only. Its second call does not depend on the first answer, so it cannot show whether an agent told
  "outcome unknown" would stop. Amendment 6 measured that for its own wording, sent as a tool result. StateGuard's
  answer is a JSON-RPC error with different wording; how models treat it is not measured. Layer 2 needs paid model
  APIs and was not run.
- One run per cell. The fakes are deterministic.
- The 20 s deadline was chosen for this run, below both timeouts. A deployment would set its own.
- Local paths in the records (stack traces in the toolkits' error texts, the relay's start line) are replaced by
  `$DT`, `$VENV`, `$RUNS`, `$BENCH`, `$PRELOAD_DIR` and `$STATEGUARD` (this repository). Nothing else in the records was changed. Colons in the log
  file names became underscores.

## Files

- `sg_layer1.py`: runs `layer1.py` with the relay put in front of each toolkit. The harness is imported, not edited.
  Arms: `shadow`, `auto`, `auto-hard`, `guard`, `guard-hard`.
- `effects.json`: the effect declarations used in the auto arms.
- `compare.py`: the table above, from the records.
- `runs/<arm>/<arm>.jsonl`: one record per cell, as `layer1.py` writes them. `runs/<arm>/stderr-*.log`: each
  toolkit's stderr, which includes StateGuard's audit log (JSON lines). `console.txt`: the harness's output.

## Reproduce

As root in a throwaway container or VM (layer 1 edits `/etc/hosts` and listens on 443):

```bash
git clone https://github.com/terminalstate/double-take && cd double-take && git checkout e5a8662
mkdir -p toolkits/node && (cd toolkits/node && npm init -y >/dev/null &&
  npm install --no-audit --no-fund square-mcp-server@0.1.2 @adyen/mcp@0.6.0)
export DT_HARNESS=$PWD DT_NODE_DIR=$PWD/toolkits/node
python3 -m venv /tmp/sg && /tmp/sg/bin/pip install "sguard==0.2.0"
B=/path/to/stateguard/benchmarks/double-take

python3 layer1.py --only square,adyen --out runs/baseline --tag baseline
for arm in shadow auto auto-hard; do
  python3 $B/sg_layer1.py --arm $arm --sg /tmp/sg/bin/stateguard -- \
    --only square,adyen --out runs/$arm --tag $arm
done
# the fix: this branch's preload in place of the one in the wheel
python3 $B/sg_layer1.py --arm auto --sg /tmp/sg/bin/stateguard \
  --preload /path/to/stateguard/adapters/typescript/src/preload.ts -- --only adyen --out runs/auto-cjs --tag auto-cjs

# the guard: this branch installed (pip install -e /path/to/stateguard), not 0.2.0
for arm in guard guard-hard; do
  python3 $B/sg_layer1.py --arm $arm --sg /path/to/venv/bin/stateguard -- \
    --only square,adyen --out runs/$arm --tag $arm
done

python3 $B/compare.py baseline=runs/baseline/baseline.jsonl auto=runs/auto/auto.jsonl
```

Node 22.18 or later (the preload is TypeScript, loaded with Node's type stripping). This run: Node 22.23.5, Python
3.13, Linux. About 8 minutes per arm for both providers, mostly the S2 waits.
