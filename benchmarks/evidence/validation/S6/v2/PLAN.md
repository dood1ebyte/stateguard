# S6 batch plan, protocol version 2 (Phase 2 S6, Mon 2026-11-30)

Section 6 of `docs/runtime/PHASE2_PLAN.md` follows **unchanged**: the same fault probabilities,
classes, sample sizes, run order and claim rule as version 1 (`../PLAN.md`). It was committed
before any version-2 run. Version 1's 54 runs are reported alongside (`../RESULTS.md`).

**Why a version 2:** version 1's safety gate failed in two StateGuard runs, both at q = 20%.
S6's rule: a safety violation stops other work until it is fixed; then the affected runs are
re-run under a new protocol version, and both versions are reported.
- **Run 25 (W2 notes):** the HTTP relay answered "not sent" for a note that had been written.
  This is a StateGuard defect, fixed in `44b9e54`.
- **Run 23 (W1 filesystem):** "Connection closed" on two moves that had run.
  - In a reproduction, the relay had answered UNKNOWN, and the S6 stdio test client lost
    the answer, by cancelling a call whose answer had arrived. The client is fixed in
    `154bec3`.
  - The stdio relay was also hardened: it answers every unanswered client request before it
    stops (`44b9e54`, `154bec3`).

**What changes:** only the code under test and the harness's stdio client.
- **Code and harness commit:** `154bec3`, as a clean worktree. Each run records its commit.
- The stdio client fix touches raw runs too, so **all 54 runs are re-run**, in the fixed
  order, with the run index as the seed, exactly as in version 1.
- **Configuration:** the frozen recommended configuration (`51f07a5`), unchanged.
- **Servers and runtimes:** as in version 1 (`../PLAN.md`).
- **Rows:** these now also carry each call's error message, error data and first status.

**When:** from Mon 2026-11-30, about 12:55 IST, until the day's cutoff (13:45 IST, at a run
boundary). Runs not finished then are finished first on Wed 2026-12-02 under this same
plan, before S7's work (the S7 task's prompt says so).

**Observed-mix run (§6.4):** not run, as in version 1.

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

---

