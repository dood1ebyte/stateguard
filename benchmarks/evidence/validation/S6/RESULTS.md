# S6 results, protocol version 1 (Mon 2026-11-30)

**Scope:** synthetic workloads under injected faults. They cover the defined supported scope (the
pinned servers and fixtures of PLAN.md §6.3), not production traffic. None of this is evidence
about real-world reliability.

- **Plan:** `PLAN.md`, which is PHASE2_PLAN.md §6, unchanged.
- **Code and harness:** `89c8479`, as a clean worktree (`codestate_20261130T055128.json`).
- **Configuration:** the frozen recommended configuration (`51f07a5`).
- **Data:**
  - `rows/` holds one row per client call;
  - `RESULTS.json` and `RESULTS_TABLE.md` (every run, both dimensions) come from
    `benchmarks/runtime/s6/s6.py analyze`.
- **Runs:** all 54, in the fixed order, from 11:21 to 12:26 IST. No run was "not run", none
  was invalid, and there were 0 harness (driver) errors.

## Summary

| q | StateGuard: residual (UNKNOWN) | StateGuard: safety violations | raw: residual | raw: safety violations |
|---|---|---|---|---|
| 5% | 308 / 10,800 (267) | 0 | 446 / 5,400 | 62 |
| 20% | 1,702 / 10,800 (1,328) | **3, in runs 23 and 25: gate FAILED** | 1,716 / 5,400 | 213 |
| 1% | 44 / 10,800 (42) | 0 | 73 / 5,400 | 8 |

The totals are pooled across servers, and the pooled figures are secondary (§6.6). Per-run
figures, with Wilson and session-bootstrap intervals, are in `RESULTS_TABLE.md`.

## Claims (§6.6: Wilson and bootstrap upper bounds both below 1%, and the safety gate passed)

**Met in 6 cells, all at q = 1%:**

| Run | Workload | Server | Wilson upper bound |
|---|---|---|---|
| 37 | W1 | sqlite | 0.85% |
| 39 | W1 | memory | 0.61% |
| 45 | W2 | tsnotes | 0.61% |
| 47 | W1-coop | coop | 0.32%, with 0 failures |
| 49 | W1-coop | tscoop | 0.32%, with 0 failures |
| 53 | W2-coop | tscoop | 0.85% |

**Not met in the other 21 StateGuard cells**, including every cell at q = 5% and at q = 20%.

These claims are version 1's. They hold under the code at `89c8479`, which carried the two
defects below. Version 2 re-runs them on the fixed code (`v2/`).

## The safety gate failed in two runs (q = 20%)

### Run 25 (W2 notes): a StateGuard defect, fixed in `44b9e54`

One call was told "not sent" (`executionState: not_sent`) for a note that was written.

- **Its attempts:**
  1. a lost session, answered 404;
  2. a crash after the key's record: the note committed, and its answer was lost;
  3. a lost session again.
- **The cause:** the HTTP relay judged the call from its last attempt alone.
- **The fix:** an attempt whose outcome is unknown now makes the whole call UNKNOWN.
- **Test:** `tests/examples/test_http_proxy.py::test_a_lost_session_after_an_attempt_in_doubt_is_unknown_never_not_sent`.
  It fails without the fix.

### Run 23 (W1 filesystem): two moves that ran were recorded "Connection closed"

Under the committed scorer that counts as a false failure, so the gate stands FAILED as
scored. The cause found in a reproduction, though, is the S6 stdio test client.

- **The reproduction:** session 67 on the same seed. The relay had answered the move UNKNOWN:
  its invocation record follows the flushed answer. It then stopped, because its restart
  budget was spent.
- **The client's error:** another call's "Connection closed" raised and cancelled the
  client's tasks, before the task whose answer had already arrived recorded it.
- **The client fix (`154bec3`):** over 2,160 calls of the same configuration there were 0
  false failures, against 1–2 per 720 on the same sessions before.
- **What is not shown:** the batch kept no relay audit for its own run-23 rows. So the cause
  is shown for the reproduction, not for those two rows.
- **Hardening found on the way** (`44b9e54`, `154bec3`): before the stdio relay stops, every
  client request it has not answered gets one answer. It is tested, but it alone did not
  remove the failures.

Per S6's rule, the affected runs are re-run under protocol version 2 (`v2/PLAN.md`). The
client fix touches raw runs too, so all 54 are re-run, and both versions are reported.

## The prediction (§6.9), compared openly

**The prediction:**
- W1 and W2 below 1% at q = 1%, possibly at 5%, not at 20%;
- the cooperating workloads below 1% at all three levels;
- crash windows dominating what is left on non-cooperating servers.

**What happened:**
- **At q = 1%:** W1 sqlite and memory, and W2 tsnotes, met the claim. W1 filesystem (Wilson
  upper bound 2.26%) and W2 notes (1.31%) did not. So the prediction held for 3 of 5
  non-cooperating cells.
- **At q = 5%:** no non-cooperating cell met it (1.17% to 6.92%). The prediction allowed this.
- **At q = 20%:** none met it, as predicted.
- **The cooperating workloads:** they met it only at q = 1% (3 of 4 cells; W2-coop coopnotes
  0.58%, with a Wilson upper bound of 1.20%). At 5% their residual was 0.83–4.42%, and at 20%
  14.8–21.7%. **The prediction failed for them at 5% and 20%.**
- **Where the residual sits:** in UNKNOWN. That is 267 of 308 StateGuard failures at 5%,
  1,328 of 1,702 at 20%, and 42 of 44 at 1%. The prediction attributed it to crash windows.
  The data point to two other sources as well:
  - **The stdio restart budget** (`--restart 2`, part of the frozen configuration). It is
    spent in a session with several server deaths, and the remaining calls fail.
  - **HTTP resends while a crashed server restarts.** The relay gives up within 0.2–0.45 s,
    and a Python server takes about 1.5–2 s to restart. That is why notes and coopnotes
    under StateGuard (6.9%, 4.4% at q = 5%) were no better than raw (6.0%, 4.2%), although
    they had no safety violation.
  - On the cooperating servers, crash windows are closed, so what remains there is mostly
    these two.

## Disclosures

- **A check overlapped one run.** A harness check of the directed crash points (4 short
  sessions) ran on the same 4-CPU machine during about the first 30 s of run 19 (q = 20%, W1
  sqlite). By §6.1 the run is valid. Its timing may have shifted.
- **Harness checks are not evidence.** The checks before the batch, and the reproductions
  after it, ran outside `rows/`.
- **The UNKNOWN / unresolved split** comes from the analysis's classification:
  - unresolved = no answer, timeout, surfaced UNKNOWN, or a client-side "Connection closed";
  - every other failure is "failed, resolved".
  Both count in the residual rate.
- **Raw rows count safety violations too** (false failures and duplicates). The gate applies
  to StateGuard configurations only.
