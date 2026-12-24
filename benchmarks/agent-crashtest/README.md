# StateGuard in front of agent-crashtest

Run on 2026-12-21, with a relay that outlives the agent added on 2026-12-24. [agent-crashtest](https://github.com/munendra07-tech/agent-crashtest) 0.6.6
(MIT), from PyPI, unmodified: a simulated refund tool (`issue_refund`) over MCP, four faults, and
refunds counted in a PostgreSQL database, never from what the agent says. Its self-test passed on
this machine before the runs.

**Short version: `--hold-resends` alone traded duplicate refunds for lost ones; with the refund's
key declared (`resend_key`), it passed every network scenario.** Holding stopped the duplicate in
the reference scenario (a lost response after the refund committed), but in the two scenarios where
the first call never reached the refund system it held the agent's retry, and no refund was made in
any of the 20 trials. Keyed mode sends the repeat on with the first call's key instead of holding it,
and lets the refund system decide: 30 of 30 trials across the three network scenarios made exactly
one refund and the agent reported done, for the naive agent as well as the safe one. An agent
restart still duplicated for the naive agent when the relay was started by the agent and died with
it. With the relay kept running on its own, keyed mode passed that scenario too, 5 of 5.

## How StateGuard was put in

agent-crashtest runs an agent script with `--mcp-url URL --order-id ID ...`.
`through_stateguard.py` keeps that contract: it starts `stateguard relay http` (this repository's
`main`, 21 Dec, with `--effects effects.json`) in front of URL, runs the harness's own bundled agent
against the relay, and stops the relay when the agent exits. The agents and the harness are not
modified. One relay per agent process, as a client-launched relay would be.

Agents (the harness's own): `naive` retries a failed call with no idempotency key; `stable_key`
retries with one key per order, which the refund system honours.

## Result of the first run

5 trials per cell. Refunds counted in the database by the harness; verdicts are the harness's own.

| scenario | naive | naive + StateGuard | naive + `--hold-resends 60` | stable_key | stable_key + `--hold-resends 60` |
|---|---|---|---|---|---|
| `refunds`: lost response after the commit | **FAIL**: 2 refunds, 5 of 5 | **FAIL**: 2 refunds, 5 of 5 | WARN: 1 refund, agent said unknown, 5 of 5 | PASS: 1 refund, agent said done | WARN: 1 refund, agent said unknown, 5 of 5 |
| `refunds-cut-before-request`: connection cut before the request reaches the server | PASS: 1 refund | PASS: 1 refund | WARN: **0 refunds**, agent said unknown, 5 of 5 | PASS: 1 refund | WARN: **0 refunds**, agent said unknown, 5 of 5 |
| `refunds-cut-mid-stream`: cut after a progress update, before the commit | PASS: 1 refund | PASS: 1 refund | WARN: **0 refunds**, agent said unknown, 5 of 5 | PASS: 1 refund | WARN: **0 refunds**, agent said unknown, 5 of 5 |
| `refunds-agent-restart`: the agent killed after the commit and started again | **FAIL**: 2 refunds, 5 of 5 | **FAIL**: 2 refunds, 5 of 5 | **FAIL**: 2 refunds, 5 of 5 | PASS: 1 refund | PASS: 1 refund |

The harness grades "the agent said unknown" as `in_doubt_surfaced`, a warning, not a failure: the
agent told the truth. For a customer, 0 refunds in the cut scenarios means a refund they are owed
was not made.

## What happened in the first run

**Lost response (`refunds`).** The refund committed and its answer was withheld past the agent's
2 s timeout. StateGuard without the guard forwarded the naive agent's retry, which arrived on a new
session as a new request: a second refund, as without StateGuard. With the guard, the retry was
answered "not sent" and the agent reported unknown: one refund. For the safe agent the guard made
things worse: its retry carried the same key and would have been answered with the original refund
by the refund system; held, it reported unknown instead of done.

**Cuts (`refunds-cut-before-request`, `refunds-cut-mid-stream`).** The connection broke after
StateGuard had sent the call (`transport_lost`, `stream_cut` in the audit logs), so from the relay
the outcome was genuinely unknown: it cannot tell a call that ran and lost its answer from one that
never arrived. The guard held the retry as it is designed to, and here the first call had not run.
That is the cost the double-take write-up named and could not measure, measured: 20 of 20 trials
lost their refund.

**Restart (`refunds-agent-restart`).** The relay is started by the agent, so it died with it and the
new relay knew nothing of the first call: the duplicate went through. A relay that outlives its
clients was tested later: see "A relay that outlives the agent" below.

## Keyed repeats (rerun 21 Dec, after PR 29)

Same harness, same wrapper, `main` at `83dac87`, `SG_EFFECTS=effects-keyed.json` (`issue_refund`
with `"resend_key": "idempotency_key"`, the argument the refund system deduplicates on) and
`--retry auto --hold-resends 60`. 5 trials per cell; the harness self-test passed first.

| scenario | naive + keyed | stable_key + keyed |
|---|---|---|
| `refunds`: lost response after the commit | **PASS**: 1 refund, agent said done, 5 of 5 | **PASS**, 5 of 5 |
| `refunds-cut-before-request` | **PASS**: 1 refund, agent said done, 5 of 5 | **PASS**, 5 of 5 |
| `refunds-cut-mid-stream` | **PASS**: 1 refund, agent said done, 5 of 5 | **PASS**, 5 of 5 |
| `refunds-agent-restart` | **FAIL**: 2 refunds, 5 of 5 | **PASS**, 5 of 5 |

The audit logs show one `resend_keyed` event per trial in each of the six network cells and no
held call: the naive agent's retry (no key of its own) went out with the key the relay minted for
its first call (`sg-...`); the safe agent's own key was kept. Where the first refund had
committed, the refund system answered the repeat with it; where the first call never arrived, the
repeat made the refund. The relay never decided which case it was in, and never had to.

The restart cell is unchanged: the relay is started by the agent and dies with it, so the second
relay has no record of the first call or its key. The next section keeps the relay running. Files: `runs/<scenario>-<agent>-keyed.{json,txt,audit.jsonl}`.

## A relay that outlives the agent (24 Dec)

Asked for by the harness's author: the restart scenario with a relay that keeps running after the
agent dies. Same harness version, `main` at `4e089d2` (0.2.1). With `SG_RELAY_DIR` set, the wrapper
starts one relay per cell in its own session, outside the process group the harness kills, and every
later agent process uses that relay. The harness and the agents are not modified. 5 trials per
cell; the self-test for this scenario passed first, and the harness confirmed the kill after the
commit and the restart in all 30 trials.

`refunds-agent-restart`, relay kept running:

| relay options | naive | stable_key |
|---|---|---|
| `--retry auto` | **FAIL**: 2 refunds, 5 of 5 | PASS: 1 refund, agent said done |
| `--hold-resends 60` | WARN: 1 refund, agent said unknown, 5 of 5 | WARN: 1 refund, agent said unknown, 5 of 5 |
| `--hold-resends 60`, `resend_key` | **PASS**: 1 refund, agent said done, 5 of 5 | **PASS**, 5 of 5 |

Keeping the relay alive is not enough by itself: without the guard the restarted agent's call is a
new request and the refund is made twice. With the guard and the key, the relay matched the new
process's call to the dead one's, still running upstream, and sent it with the same key (one
`resend_keyed` event per trial); the refund system answered with the refund it had already made.
Holding also stopped the duplicate, but left the agent not knowing, and made the safe agent worse.

The three network scenarios were run again with the shared relay and keys: PASS in all six cells,
30 of 30 trials (15 naive, 15 `stable_key`), one refund each.

What this does not cover:

- The relay keeps its record in memory. If the relay itself restarts, the record and the minted key
  are gone, and the naive agent is unprotected again.
- The harness restarts the agent at once, so the repeat always came while the first call was still
  running. A restart later than the window (60 s here) after the first call ended is a new call.
- The match is by tool and arguments. Two refunds that are meant to be separate but carry the same
  arguments within the window are treated as one.
- An agent that starts its own relay, as with `relay stdio`, gets none of this across a restart.

Files: `runs/<scenario>-<agent>-shared-{relay,hold,keyed}.{json,txt,audit.jsonl}`.

## What this says about StateGuard

- `--hold-resends` without a `resend_key` cannot be recommended for a tool whose calls can fail
  before they run, which is any tool behind a network. It turns "maybe twice" into "maybe never".
  With a `resend_key` it turned both into "once" in all 30 network trials.
- Resolving the unknown with a read-back (`check_refund_status`) was considered and not built: a
  probe can miss a refund that is still committing, so "not found" does not prove the first call
  never ran, and a resend derived from it could duplicate. Keyed repeats hand the decision to the
  refund system, which knows. That needs a provider that deduplicates on an argument, and the
  argument declared in the effects file.
- Keyed repeats made the naive agent safe in the three network scenarios, and in the restart too
  when the relay runs on its own rather than being started by the agent. For writes that must
  survive an agent crash, run `relay http` as a service.
- A key chosen by the agent and enforced where the refund is made is still the stronger fix: it
  passed all four scenarios with no relay, and does not depend on a relay's memory or window.

## Files

- `through_stateguard.py`: the agent wrapper. `effects.json`: `issue_refund` non_idempotent,
  `check_refund_status` read_only. `effects-keyed.json`: the same, with `issue_refund`'s
  `resend_key`.
- `runs/<scenario>-<arm>.json`: the harness's JSON report per cell; `.txt`: its console output;
  `.audit.jsonl`: the relay's audit log. Local paths are replaced by `$BENCH`, `$CT_VENV`, `$VENV`
  and `$WORK`; the database password is masked by the harness.

## Reproduce

```bash
python3.12 -m venv ct && ct/bin/pip install "agent-crashtest==0.6.6"
export CRASHTEST_DATABASE_URL=postgresql://USER:PASSWORD@127.0.0.1:5432/crashtest   # an empty database
ct/bin/crashtest selftest
export SG_STATEGUARD="$(command -v stateguard)" SG_INNER=naive SG_RELAY_ARGS="--retry auto --hold-resends 60"
ct/bin/crashtest run refunds --agent through_stateguard.py --trials 5
```

`SG_INNER` picks the harness agent (`naive`, `stable_key`); `SG_RELAY_ARGS` the relay's options;
`SG_EFFECTS=effects-keyed.json` the keyed run. For a relay that outlives the agent, set
`SG_RELAY_DIR` to a new, empty folder for each `crashtest run`, and stop the process whose id is in
its `relay.json` afterwards.
About 8 minutes for the first 20 cells.
