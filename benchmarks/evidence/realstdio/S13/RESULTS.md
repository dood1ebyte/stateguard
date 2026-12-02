# S13 results: the stdio matrix on Phase 2's final code (S7.4)

**Code:** `b20c27b`, Phase 2's final relay code. Every part's `codestate_*.json` records it.
- **How it ran:** through `run_batch.py` on a clean worktree, Wed 2026-12-02, 10:04–10:25 IST.
- **The plan:** `PLAN.md`, written before any row.
- **The parts and commands:** S12's.

Synthetic fault injection on pinned servers; not production traffic.

**Result: identical to S12 in every part and every arm, baselines included**
(`summary_*.compare.txt`: 10 parts, every line `MATCH`). As predicted.

| Part | sg | sg_keyed | raw | naive | Unsafe in StateGuard arms |
|---|---|---|---|---|---|
| sqlite | 84/156 | 24/156 | 132/156 | 48/156 | 0 |
| memory | 84/156 | 24/156 | 132/156 | 0/156 | 0 |
| filesystem | 84/156 | 24/156 | 132/156 | 48/156 | 0 |
| memory_idempotent | – | 0/96 (sg_keyed_idempotent) | – | – | 0 |
| slow_sqlite, slow_memory, slow_filesystem | – | 0/12 each | – | – | 0 |
| keys_auto_sqlite, keys_auto_memory, keys_auto_filesystem | – | 24/48 each (sg_keys_auto) | – | – | 0 |

The baselines' unsafe outcomes are unchanged too:
- raw: 36 on each server;
- naive: 48 on sqlite and on filesystem.

**What it shows.** Since S12, two things changed:
- the stop-time answers: the relay now answers every client request it has not answered before
  it stops (`44b9e54`, `154bec3`, `70b4ecd`);
- the malformed tools/call refusal (`b20c27b`), and the TEST-ONLY directed crash points
  (`89c8479`).

No cell changed. A matrix cell's relay stops only after its call is answered, so the
stop-time answers never fire here. No cell sends a malformed call.
