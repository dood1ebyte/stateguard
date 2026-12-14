# P6: relay overhead on Phase 2's final code (S7.4, written before any row)

**Why:** §9 Track A item 8 asks for overhead re-measured on the final code. The last
measurement was P5, on Phase 1's code (`8368dfa`).

**Setup:** P5's commands exactly, one worker, no other load, on the session's final code
commit:
- HTTP: everything, notes and tsnotes, 20 trials of the fault-free cells, raw against `sg`
  (and `sg_keyed_default` for notes and tsnotes);
- stdio: `per_call.py` on sqlite and memory (`realstdio/P6`).

**Measure:**
- HTTP: `paired_overhead.py`, the per-trial difference against raw;
- stdio: per-call relay overhead (`per_call_summary.py`).

**Prediction:** P5's figures within their noise.
- HTTP: at most 0.07 s per session, and at most 0.15 s everywhere.
- stdio: under 1 ms per call, and keyed writes a few ms.

Synthetic, fault-free, uncontended; not production traffic.
