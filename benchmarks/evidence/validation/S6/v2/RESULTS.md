# S6 results, protocol version 2 (Mon 2026-11-30 and Wed 2026-12-02)

**Scope:** synthetic workloads under injected faults. They cover the defined supported scope (the
pinned servers and fixtures of PLAN.md §6.3), not production traffic. None of this is evidence
about real-world reliability.

- **Plan:** `PLAN.md`, which is PHASE2_PLAN.md §6, unchanged, committed in `02e5d30` before any
  version-2 run.
- **Code and harness:** `154bec3`, as a clean worktree; each run's codestate records it.
- **Configuration:** the frozen recommended configuration (`51f07a5`).
- **When:**
  - runs 1–30 on Mon 2026-11-30, 12:55–13:51 IST, when the day's cutoff stopped the batch at
    a run boundary;
  - runs 31–54 on Wed 2026-12-02, 09:01–09:21 IST, first in S7, in the same fixed order;
  - nothing else ran on the machine during the runs.
- **Runs:** all 54. None was "not run", none was invalid, and there were 0 harness errors.
- **Data:** `rows/`, `RESULTS.json` and `RESULTS_TABLE.md` (every run, both dimensions). Version
  1's results are alongside in `../RESULTS.md`.

## Summary

| q | StateGuard: residual (UNKNOWN) | StateGuard: safety violations | raw: residual | raw: safety violations |
|---|---|---|---|---|
| 5% | 317 / 10,800 (274) | **0** | 429 / 5,400 | 61 |
| 20% | 1,685 / 10,800 (1,345) | **0** | 1,633 / 5,400 | 223 |
| 1% | 45 / 10,800 (44) | **0** | 67 / 5,400 | 8 |

**The safety gate passed in all 27 StateGuard runs.** That includes runs 23 (W1 filesystem)
and 25 (W2 notes) at q = 20%, which failed it in version 1. Version 1 had 308, 1,702 and 44
StateGuard failures at the three levels; version 2's totals are within the runs' own variation.

## Claims (§6.6: both upper bounds below 1%, and the safety gate passed)

**Met in 6 cells, all at q = 1%** (the same 6 as version 1):

| Run | Workload | Server | Failures | Wilson upper | Bootstrap upper |
|---|---|---|---|---|---|
| 37 | W1 | sqlite | 4 / 1,200 | 0.85% | 0.75% |
| 39 | W1 | memory | 2 / 1,200 | 0.61% | 0.42% |
| 45 | W2 | tsnotes | 3 / 1,200 | 0.73% | 0.58% |
| 47 | W1-coop | coop | 0 / 1,200 | 0.32% | 0.00% |
| 49 | W1-coop | tscoop | 0 / 1,200 | 0.32% | 0.00% |
| 53 | W2-coop | tscoop | 5 / 1,200 | 0.97% | 0.83% |

**Not met in the other 21 StateGuard cells:** every cell at q = 5% and at q = 20%, plus W1
filesystem, W2 notes and W2-coop coopnotes at 1%.

## The prediction (§6.9)

The comparison is the same as version 1's (`../RESULTS.md`).
- **It held for W1 and W2 at 1%** in 3 of 5 cells (filesystem and notes did not meet the
  claim), and at 20% (no claims, as predicted).
- **It failed for the cooperating workloads at 5% and 20%.**
- The residual is mostly UNKNOWN, from the stdio restart budget and from HTTP resends that give
  up before a crashed server restarts.
