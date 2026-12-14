# B10 results: the HTTP matrix on Phase 2's final code (S7.4)

**Code:** `b20c27b`, Phase 2's final relay code. Every part's `codestate_*.json` records it.
- **How it ran:** through `run_batch.py` on a clean worktree, Wed 2026-12-02, 09:27–10:04 IST.
- **The plan:** `PLAN.md`, written before any row.
- **The parts and commands:** B9's. B9's `notes_r2` ran here as `notes`.

Synthetic fault injection on pinned servers; not production traffic.

**Result: identical to B9 in every part and every arm, baselines included**
(`summary_*.compare.txt`: 8 parts, every line `MATCH`). As predicted.

| Part | sg | sg_keyed | sg_keyed_deadline / sg_deadline | raw | naive | Unsafe in StateGuard arms |
|---|---|---|---|---|---|---|
| notes | 84/192 | 24/192 | 0/192 | 168/192 | 48/192 | 0 |
| tsnotes | 84/192 | 24/192 | 0/192 | 168/192 | 48/192 | 0 |
| everything | 12/96 | – | 0/96 | 72/96 | 0/96 | 0 |
| the three controls | 0 | 0 | 0 | 0 | 0 | 0 |
| crash_notes, crash_tsnotes | 36/36 | 24/36 | 24/36 | 36/36 | 36/36 | 0 |

The baselines' unsafe outcomes are unchanged too:
- raw: 24 in notes, 24 in tsnotes, 24 in crash_notes and 12 in crash_tsnotes;
- naive: 48 in notes and 48 in tsnotes.

**What it shows.** Since B9, two things changed:
- `44b9e54`: an attempt whose outcome is unknown makes the call UNKNOWN, never "not sent";
- `89c8479`: the TEST-ONLY directed crash points.

No cell changed. As the plan expected, no cell mixes an unknown outcome with a lost session.
The non-cooperating crash cells stay unresolved (24/36 keyed): the relay surfaces those
crash windows as UNKNOWN and cannot close them.
