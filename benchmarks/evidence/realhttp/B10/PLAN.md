# B10: the HTTP matrix on Phase 2's final code (S7.4, written before any row)

**Why:** S7.4's final regression. Since B9 (`d429817`), the HTTP relay has changed:
- an attempt whose outcome is unknown now makes the call UNKNOWN, never "not sent" (`44b9e54`,
  S6 run 25);
- the TEST-ONLY directed crash points (`89c8479`).

**Setup:** B9's parts and commands exactly (each part's driver, arguments and trial offset from
B9's `codestate_*.json`), on the session's final code commit, which each part records.
- B9's `notes_r2` part runs here as `notes`.
- Each part is compared with B9's, cell for cell (`compare_cells.py`).

**Prediction:** B9, cell for cell, in every StateGuard arm, with 0 unsafe outcomes. The change
affects only calls whose attempts mix an unknown outcome with a lost session, and B9 has no
such cell.

Synthetic fault injection on pinned servers; not production traffic.
