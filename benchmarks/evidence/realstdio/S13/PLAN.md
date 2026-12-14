# S13: the stdio matrix on Phase 2's final code (S7.4, written before any row)

**Why:** S7.4's final regression. Since S12 (`d429817`), the stdio relay has changed. Before it
stops, it now answers every client request it has not answered (`44b9e54`, `154bec3`, and the
CI fix of 2026-12-02). That never happens in shadow or passthrough mode, or for a request a
reconciliation still holds. The TEST-ONLY directed crash points were also added (`89c8479`).

**Setup:** S12's parts and commands exactly (from S12's `codestate_*.json`), on the session's
final code commit, which each part records. Each part is compared with S12's, cell for cell.

**Prediction:** S12, cell for cell, in every StateGuard arm, with 0 unsafe outcomes. A matrix
cell is one call on one session, and the relay stops only when the client leaves, after its
call is answered. So the stop-time answers should not fire.

Synthetic fault injection on pinned servers; not production traffic.
