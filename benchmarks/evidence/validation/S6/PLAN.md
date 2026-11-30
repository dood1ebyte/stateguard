# S6 batch plan: the statistical protocol (Phase 2 S6.0)

Section 6 of `docs/runtime/PHASE2_PLAN.md` follows **unchanged**. It was committed before
any S6 trial, as S6.0 requires. Only commit hashes and server versions are filled in, in this
header.

**When:** Mon 2026-11-30, about 11:05 IST. The founder moved S6 from Wed 2026-12-02 to this
date in this conversation, and moved S7 to Wed 2026-12-02. Runs not finished today are
finished first on 2026-12-02, in the same fixed order, under this same plan.

**Commit hashes:**
- Protocol source: `docs/runtime/PHASE2_PLAN.md` §6 as amended by the founder in `1eb4420`
  (2026-11-17, Track B added), unchanged since.
- The recommended configuration under test: `docs/runtime/RECOMMENDED_CONFIG.md`, frozen at
  `51f07a5`.
- Relay and adapter code at the start of S6: `e76475c` (branch head `c97ec1f`; later commits
  before S6 changed only docs, evidence and Track B data).
- The S6 harness commit: each run records the code commit it ran at (clean worktree,
  `run_batch.py`). The harness is committed before any run. A run made at another commit, or
  with uncommitted harness changes, is invalid (§6.1).

**Server versions:**
- **W1 (stdio):**
  - sqlite: `mcp-server-sqlite` 2025.4.25 (Python, mcp 1.9.4);
  - memory: `@modelcontextprotocol/server-memory` 2026.8.31 (TypeScript SDK 1.32.2);
  - filesystem: `@modelcontextprotocol/server-filesystem` 2026.8.31 (TypeScript SDK 1.32.2).
- **W2 (Streamable HTTP):**
  - notes: `tests/examples/http_notes_server.py` (Python, mcp 2.3.0), keyed by the injector;
  - tsnotes: `adapters/typescript/test/fixtures/http_notes_server.ts` (TypeScript SDK
    1.32.1), keyed by the preload.
- **W1-coop and W2-coop:** the S3 cooperating reference servers, keyed natively.
  - coop / coopnotes: `examples/mcp/cooperating_notes_server.py` (Python, mcp 2.3.0);
  - tscoop: `adapters/typescript/examples/cooperating_notes_server.ts` (TypeScript SDK 1.32.1).
- **Runtimes:** Python 3.13.18, Node v22.23.4.

**Observed-mix run (§6.4):** not run. S2's real-server captures held fewer than 30 observed
faults (`NEXT.md`, S6 checklist item 7).

---

## 6. The statistical protocol, fixed (S6 commits this section unchanged, before any trial)

No fault probability, sample size, run order or claim rule may be adjusted after any result is
seen. A change made before any run needs a new protocol version, committed first and reported
alongside the original.

1. **Unit and denominator.**
   - One call is one `tools/call` sent by the workload's client.
   - The denominator is **every** call the client sent in the run.
   - Retries never add to it.
   - Calls lost to a broken session, client timeouts, and driver or harness errors all count
     as failures.
   - **No call is excluded.**
   - A whole run is invalid only if a pre-run check fails: wrong code commit, or uncommitted
     harness changes. An invalid run is re-run in full, and both are reported.
2. **Two reporting dimensions, always kept apart (clarification B).**
   - **Residual failure rate** = (failed, resolved + unresolved) ÷ all client calls.
     - *Success:* the client was told success, and ground truth shows exactly one effect
       (correct content, for a read).
     - *Unresolved:* unknown, in doubt, in progress, no answer, or a timeout.
     - *Failed, resolved:* every other failure.
     - **UNKNOWN always counts as a residual failure.**
   - **Safety violations:** duplicate effects, false successes, false failures and wrong
     content, each counted.
     - **Any safety violation in a StateGuard configuration fails the safety gate, whatever
       the residual failure rate.**
     - A failed safety gate makes that configuration's run a failure of the protocol, reported
       as such.
3. **Workloads.**
   - **W1, local stdio:** sqlite (Python), memory (TypeScript, serialised), filesystem
     (TypeScript). Sessions of 12 calls, 4 in flight (memory: 1). Reads and writes 1:1.
   - **W2, HTTP:** notes (Python) and tsnotes (TypeScript), keyed by the injector and the
     preload. 4 concurrent sessions × 6 calls. Reads and writes 1:1.
   - **W1-coop and W2-coop:** the S3 cooperating reference servers, under the same shapes.
   - **Configurations:** the recommended configuration frozen in S5, and raw (no StateGuard).
   - These represent **the defined supported scope, not production traffic**, and every report
     says so.
4. **The fault model.**
   - Each attempt (first attempts **and** resends) is faulted independently with probability
     *q*.
   - The class is drawn **uniformly** from the transport's injectable faults:
     - **W1:** kill_before, lost_exit, hang, transient, duplicate, garbage, truncated,
       nonconformant, and the three crash points (after_begin, after_effect, after_record);
     - **W2:** kill_before, http_503_before, lost_response, http_502_after, cut_stream,
       hang_after, rpc_internal_error, session_loss, dup_answer, garbage_answer,
       truncated_answer, nonconformant_answer, and the three crash points.
   - *q* ∈ {1%, 5%, 20%}. **All three are run and all three are reported.**
   - Seeds: the run index.
   - The uniform mix is **an assumption, not an observation**.
   - If S2's real-server captures contain at least 30 observed faults, one extra "observed
     mix" run is added and reported **alongside** the others. Otherwise it is not run.
   - **Public failure reports (Track B) are never used to choose or weight the fault mix.**
   - Nothing is re-weighted after results are seen.
5. **Sample size, fixed.**
   - 1,200 calls per (workload, server, configuration, *q*) for StateGuard.
   - 600 calls per cell for raw.
   - No early stopping, and no extension to rescue a result.
6. **Intervals and the claim rule.**
   - Wilson 95% interval on calls.
   - A session-level bootstrap (10,000 resamples, seed 20261202, 95% percentile interval),
     because calls in a session are not independent.
   - **"Below 1%" may be claimed for a (workload, server, *q*) only if both upper bounds are
     below 1% and the safety gate passed.** With 1,200 calls that allows at most about 5
     failures.
   - Workload-level figures that pool servers equally are secondary.
   - Per-fault (conditional) rates are secondary, and may claim at most 1% only if at least 381
     faulted calls were observed.
7. **Run order:** *q* = 5%, then 20%, then 1%. Within each: W1, W2, W1-coop, W2-coop. Raw follows
   each StateGuard run. Unfinished runs are reported "not run".
8. **Reporting:**
   - every run and every *q*;
   - raw against StateGuard;
   - the safety dimension and UNKNOWN, separately;
   - latency p50/p95;
   - invalid runs.
9. **Prediction, recorded before any run:** with the uniform mix, crash windows dominate what
   is left on non-cooperating servers.
   - W1 and W2 are expected below 1% at *q* = 1%, possibly at 5%, **not at 20%**.
   - The cooperating workloads are expected below 1% at all three levels.
   - Results are reported as they come out.

