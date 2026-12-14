# P6 results: relay overhead on Phase 2's final code (S7.4)

**Code:** `b20c27b`. Every part's `codestate_*.json` records it.
- **When:** Wed 2026-12-02, 10:26–10:34 IST, through `run_batch.py` on a clean worktree.
- **Load:** one worker. The test suites started only after P6 finished.
- **The plan:** `PLAN.md` (the same file in `realhttp/P6` and `realstdio/P6`), written before
  any row.

Synthetic, fault-free, uncontended; not production traffic.

**Result: P5's figures within their noise, as predicted.**

**HTTP: extra seconds per session against raw** (`realhttp/P6/paired_overhead.txt`, 20 paired
trials each; raw's own session takes 0.73–0.81 s)

| Server | Call | Arm | P6 mean [95% CI] | P5 mean |
|---|---|---|---|---|
| everything | read | sg | 0.023 [−0.005, 0.051] | 0.041 |
| notes | read | sg | 0.012 [−0.037, 0.060] | 0.056 |
| notes | read | sg_keyed_default | 0.046 [−0.023, 0.116] | 0.043 |
| notes | write | sg | −0.018 [−0.071, 0.035] | 0.030 |
| notes | write | sg_keyed_default | 0.005 [−0.046, 0.056] | 0.030 |
| tsnotes | read | sg | 0.042 [0.008, 0.076] | 0.028 |
| tsnotes | read | sg_keyed_default | 0.041 [0.004, 0.079] | 0.028 |
| tsnotes | write | sg | 0.020 [−0.035, 0.076] | 0.011 |
| tsnotes | write | sg_keyed_default | 0.026 [−0.027, 0.080] | 0.023 |

- Every mean is at most 0.046 s per session, within the predicted 0.07 s.
- The highest upper bound is 0.116 s, within the predicted 0.15 s.

**stdio: extra milliseconds per call against raw** (`realstdio/P6/summary_*.txt`,
`per_call.py SERVER 20 50`; "warm" means 480 paired calls, "first" 20)

| Server | Call | sg warm | sg_keyed warm | sg first | sg_keyed first |
|---|---|---|---|---|---|
| sqlite | read | 0.51 (P5 0.52) | 0.56 (P5 0.63) | 0.97 (P5 0.87) | 0.76 (P5 1.15) |
| sqlite | write | 0.49 (P5 0.41) | 4.12 (P5 4.10) | 0.42 (P5 0.79) | 4.35 (P5 5.08) |
| memory | read | 0.71 (P5 0.88) | 1.10 (P5 1.11) | −1.09 (P5 −0.14) | −0.66 (P5 0.05) |
| memory | write | 0.76 (P5 0.73) | 4.95 (P5 4.62) | 0.90 (P5 1.78) | 7.66 (P5 7.82) |

- **The unkeyed relay adds under 1 ms per call on average** in every cell (0.42–0.97 ms; the
  memory server's first reads are too noisy to show any overhead).
- **A keyed write adds about 4–5 ms warm and 4.4–7.7 ms on the first call**, from the key
  record's write. That is unchanged from P5.
- A keyed read on memory adds 1.1 ms warm, as in P5.
- All 6,000 calls were answered, with 0 session errors and 0 failed calls.

Phase 2's changes (S2–S7) left the fault-free path's overhead where P5 measured it.
