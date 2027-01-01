# StateGuard under oncecall

Run on 2026-12-24. [oncecall](https://github.com/JASHD12/oncecall) 0.1.1 (MIT, commit `7bb383a`)
checks whether a retried MCP tool call repeats its effect. It calls a write tool, treats the answer
as lost, calls again, and compares the state before and after. Everything here is local and
simulated: oncecall's practice payment, order and e-mail servers, no model, no real service.
StateGuard is 0.2.1 (`main` at `fc4dca6`), and for the `--held-as tool-error` rows the option as
built later the same day, after this run showed the need for it (released in 0.2.2).

**Run again on 2027-01-01** with oncecall 0.1.2 and StateGuard 0.4.0. One result changed: oncecall's
check, unmodified, now passes with `--hold-resends` and StateGuard's default answer.
[What changed](#3-run-again-oncecall-012). Everything else came out the same, and the text below
describes the first run.

**Short version: with a declared `resend_key`, StateGuard repeated nothing on servers that honour
the key, in 40 of 40 rounds, and the retry succeeded. Declared on a server that ignores the key, it
protected nothing.** Without a key, `--hold-resends` alone stopped every repeat on all three kinds
of server, but the client was left with an error, and by default one that oncecall 0.1.1's own
check could not get past. With `--held-as tool-error`, built because of this run, the unmodified check passes.
Without the guard, StateGuard changed no verdict. oncecall's own proxy, set up for each server,
also repeated nothing, and it did better than StateGuard on servers with a look-up and no key.

## 1. `oncecall check`, all practice tools

Five write tools (`pay_invoice`, `redeem`, `switch`, `instalment`, `send_email`) on servers of
three kinds: `keys` honours an idempotency key, `lookup_only` ignores keys but can be asked what
happened, `no_keys` offers neither. Per tool, two rounds over stdio (a retry without a key, a retry
with the client's own key) and six over HTTP (the same two, then each under duplicate delivery and
under late commit, where the first request reaches the server after the retry). That is 40 rounds
per cell below. Effects are counted from the server's own record, not through the relay.

Rounds in which the effect happened twice:

| arm | `keys` | `lookup_only` | `no_keys` |
|---|---|---|---|
| no StateGuard | 20 of 40 | 40 of 40 | 40 of 40 |
| StateGuard, `--retry auto` | 20 of 40 | 40 of 40 | 40 of 40 |
| `--hold-resends 60` | 0 of 40 (1) | 0 of 40 (1) | 0 of 40 (1) |
| `--hold-resends 60 --held-as tool-error` | **0 of 40** | **0 of 40** | **0 of 40** |
| `--hold-resends 60`, `resend_key` | **0 of 40** | **40 of 40** (2) | **40 of 40** (2) |
| oncecall's own proxy (3) | 0 of 40 | 0 of 40 | 0 of 40 |

1. With one change to the check. By default StateGuard answers a held call with a JSON-RPC error. The Python
   MCP client raises that as an exception, and oncecall's check stops there: unmodified, all 18
   `hold` runs ended "the run could not execute", with one effect made. `lenient_check.py` reads
   that error as a tool error and changes nothing else. The row below it needs no such change.
2. A wrong declaration, run on purpose: these servers accept the argument and ignore it. The relay
   sends the repeat on, trusting the server to deduplicate, and the server runs it again.
3. Configured for each kind of server as its documentation says (`offers = "keys"`, `"read_back"`,
   `"neither"`). StateGuard has no read-back setting for this, so its arms are the same everywhere.

## 2. Faults between the guard and the server

`oncecall check` puts its faults in front of the server under test, which here is the relay. To put
them behind it, `upstream_faults.py` runs oncecall's fault proxy between the guard and the practice
payments server. The client sends the same call again after any failure, up to 3 tries, with no key.
The fault hits the first call: the answer is lost, or replaced by a 502 after the payment, or by a
504 while the payment lands 3 s later. 3 trials per cell, all three always the same, and the three
faults gave the same result except where noted.

Payments made, and what the client ended with:

| arm | `keys` | `lookup_only` | `no_keys` |
|---|---|---|---|
| no StateGuard, or `--retry auto` | 2, done | 2, done | 2, done |
| `--hold-resends 60`, either `--held-as` | 1, gave up | 1, gave up | 1, gave up |
| `--hold-resends 60`, `resend_key` | **1, done** (2nd try) | **2, done** (2) | **2, done** (2) |
| oncecall's own proxy (3) | 1, done (1st try) | 1, done (4) | 1, gave up |

4. With a client that waits 25 s per try and 5 s between tries: the proxy waits about 10 s, looks
   the payment up and answers. The hurried client below gave up before that, with 1 payment made.

Both clients were run on every cell. The hurried one waits 5 s per try and does not pause; the
results differ only at note 4. A fifth case, an answer that takes 6 s, hurts only a client that
waits 2 s: without a guard, 2 payments; held, 1, gave up; `resend_key` on `keys`, 1, done; oncecall's
proxy, 1, gave up ("in progress, try again shortly"). The patient client gets the answer in every
arm. With no fault, every arm made one payment and the client was done at the first try.

## 3. Run again: oncecall 0.1.2

We reported the stop in note 1 to oncecall's author
([oncecall#2](https://github.com/JASHD12/oncecall/issues/2)). Since 0.1.2 a retry that is refused
with a JSON-RPC error no longer ends the check: it asks whether the server still answers, and then
counts the effects. All 666 runs were made again on 2027-01-01 with oncecall 0.1.2 (`v0.1.2`,
commit `6201a68`) and StateGuard 0.4.0 (`main` at `2a8f670`).

`--hold-resends 60` with the default answer, oncecall's check unmodified:

| | oncecall 0.1.1, StateGuard 0.2.1 | oncecall 0.1.2, StateGuard 0.4.0 |
|---|---|---|
| runs that reached a verdict | 0 of 18 | **18 of 18**, all passed |
| rounds in which the effect happened twice | not known without `lenient_check.py` | **0 of 120** |

- The other 108 runs of part 1 gave the same verdicts as before, round for round, in every arm. That
  includes the wrong declaration: `resend_key` on servers that ignore the key still repeated in 80
  of 80 rounds.
- All 540 trials of part 2 gave the same payments and the same end for the client.
- So `lenient_check.py` and `--held-as tool-error` are no longer needed to get a verdict from
  oncecall. The option stays useful for any other client that raises a JSON-RPC error and stops.

## What this says about StateGuard

- **`resend_key` is only as good as the server behind it.** Declare it only where the provider is
  known to deduplicate on that argument. Accepting the argument is not enough, and the relay cannot
  tell. Where that is not known, use `--hold-resends` without the key.
- **A provider with a look-up and no key is a gap.** oncecall's proxy, told which read tool to use,
  finished these payments once and said so. StateGuard can only hold the repeat and leave the client
  not knowing. Its own position is that a look-up cannot prove that a call never ran; oncecall's
  proxy waits out a configured bound first, 10 s by default, and is right as long as nothing lands
  later than that. Here it landed after 3 s.
- **A held call was only ever a JSON-RPC error, and that had a cost.** It was chosen so that a
  client cannot take it for a success. But the Python client raises it instead of returning a tool
  result, and code that does not expect that stops. `--held-as tool-error` now answers with a tool
  error, as oncecall's proxy does. The default is unchanged. It changes the form only: the action
  is still held, and the client still has to find out what the first call did.
- **The relay leaves the keyed resend to the client.** After a lost answer it says "outcome
  unknown" even when it holds a key the operator says the provider honours, and the client's own
  retry then gets the result. oncecall's proxy sends the call again itself, so its client was done at
  the first try, and a client that never retries is served too.

## What this does not show

- Practice servers, scripted calls, one fault at a time, one client at a time. It says nothing about
  real providers, or about how often such faults happen.
- oncecall counts a held call as safe: it asks whether the effect repeated, not whether the action
  was completed. The cost of holding a call that never ran is measured in
  [agent-crashtest](../agent-crashtest/README.md).
- In these runs the relay's record is in memory; `--hold-record` (0.3.0) keeps it in a file. oncecall's
  proxy keeps its own in SQLite. Restarts of either were not tested here; StateGuard's are in
  [restarted-job](../restarted-job/README.md).
- oncecall's fourth server mode, `keys_fresh_after_5xx`, behaves like `keys` when served over MCP,
  so it was left out.

## Files

- `run.py`: part 1, 126 runs. `lenient_check.py`: note 1. `upstream_faults.py`, `retry_client.py`:
  part 2, 270 trials with each client.
- `runs/check.jsonl`: one line per run with oncecall's JSON report, the effects per reference and
  the relay's held and keyed counts. `runs/upstream-faults.json` (hurried client) and
  `runs/upstream-faults-patient.json`: one entry per trial with what each try saw. Local paths are
  replaced by `$WORK`. `runs/2027-01-01/`: the same three files from the second run.

## Reproduce

```bash
git clone https://github.com/JASHD12/oncecall && cd oncecall && git checkout v0.1.2   # first run: 7bb383a
uv sync --frozen --no-dev && cd ..
export ONCECALL="$PWD/oncecall/.venv/bin/oncecall" SG_STATEGUARD="$(command -v stateguard)"
python run.py --out runs --jobs 4            # about 4 minutes; 2 with --jobs 10
python upstream_faults.py --out runs --trials 3 --jobs 4             # and again with --patient
```
