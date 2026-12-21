# StateGuard in front of agent-crashtest

Run on 2026-12-21. [agent-crashtest](https://github.com/munendra07-tech/agent-crashtest) 0.6.6
(MIT), from PyPI, unmodified: a simulated refund tool (`issue_refund`) over MCP, four faults, and
refunds counted in a PostgreSQL database, never from what the agent says. Its self-test passed on
this machine before the runs.

**Short version: `--hold-resends` traded duplicate refunds for lost ones.** It stopped the duplicate
in the reference scenario (a lost response after the refund committed). In the two scenarios where
the first call never reached the refund system, it held the agent's retry, and no refund was made in
any of the 20 trials. Without the guard, every one of those trials made its one refund. It also
turned the harness's safe agent from "done" to "unknown" in three of four scenarios.

## How StateGuard was put in

agent-crashtest runs an agent script with `--mcp-url URL --order-id ID ...`.
`through_stateguard.py` keeps that contract: it starts `stateguard relay http` (this repository's
`main`, 21 Dec, with `--effects effects.json`) in front of URL, runs the harness's own bundled agent
against the relay, and stops the relay when the agent exits. The agents and the harness are not
modified. One relay per agent process, as a client-launched relay would be.

Agents (the harness's own): `naive` retries a failed call with no idempotency key; `stable_key`
retries with one key per order, which the refund system honours.

## Result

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

## What happened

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
clients (a long-running HTTP relay) was not tested.

## What this says about StateGuard

- `--hold-resends` as built cannot be recommended for a tool whose calls can fail before they run,
  which is any tool behind a network. It turns "maybe twice" into "maybe never".
- What resolves an unknown outcome is a look-up, and this harness offers one: the read-only
  `check_refund_status` tool. A hold that first asks whether the refund exists (and lets the retry
  through when it does not, or answers with the existing refund when it does) would pass all three
  network scenarios. StateGuard does not do that yet.
- The safe agent with no StateGuard guard passed every scenario. A stable key, enforced where the
  refund is made, is still the fix that works in all four.

## Files

- `through_stateguard.py`: the agent wrapper. `effects.json`: `issue_refund` non_idempotent,
  `check_refund_status` read_only.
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

`SG_INNER` picks the harness agent (`naive`, `stable_key`); `SG_RELAY_ARGS` the relay's options.
About 8 minutes for all 20 cells.
