# StateGuard Phase 2: completion report (S7, Wed 2026-12-02)

Phase 2 ran from 2026-11-18 to 2026-12-02 under `docs/runtime/PHASE2_PLAN.md`. The founder
moved S6 to 2026-11-30 and S7 to 2026-12-02. The report has two parts, kept apart (§11):

- **Track A:** controlled experimental results. These are the only basis for measured claims.
- **Track B:** public failure intelligence. These are counts of public reports, for discovery
  and prioritisation. They are **never rates**, and never evidence about StateGuard's effect.

Tracks A and B meet only through the named controlled reproductions of S7.3.

**No production claim is made here.** All Track A results come from synthetic workloads under
injected faults on pinned servers: the defined supported scope, not production traffic. No
result here supports a production-wide or real-world reliability claim, sub-1% or otherwise.
Any production claim needs a later field-validation phase.

---

## Track A: controlled experimental results

### 1. Productisation and installation

- **Packaged relays** (S1): `stateguard relay stdio|http`. With `--keys auto`, the injector
  keys Python servers (mcp 1.x and 2.x), and the TypeScript preload keys Node servers on SDK
  1.x. A command the relay cannot read with certainty runs unkeyed, and the relay says why.
  - `e76475c`: a Node server on the TypeScript SDK v2 now runs unkeyed. Before, it failed to
    start.
  - The end-to-end test from the wheel passes.
- **Tools:**
  - `stateguard capture` and `report` (S2);
  - `stateguard trial` (S5.1);
  - `stateguard doctor` (S5.2).
- **Onboarding** (S5.2): `mcpServers` snippets for Claude Desktop, Cursor and Claude Code. On a
  scripted clean machine, the first protected call came in 10–11 s, against a 5-minute target
  (O1).
- **Release candidates** 0.2.0rc1 (Python) and 0.2.0-rc.1 (npm) were built and verified,
  **not published** (A5 not approved).
- **Reproducibility** (S5.4): `scripts/reproduce.sh` rebuilt B7's `crash_notes` cell for cell
  from a clean clone. The recommended configuration was frozen at `51f07a5`.

### 2. Runtime and recovery changes

- **Capture and measurement:** a masked, rebuildable bundle; denominator checks; key-store
  duplicate detection (S2).
- **Cooperating servers** (S3):
  - Python and TypeScript notes servers whose note and key record commit in one SQLite
    transaction;
  - the operator's recovery-check hook, under the replay rule (contract §4.5).
- **Schema-repair safety** (S4.1): with refresh off, nothing is repaired or refused on an
  unconfirmed listing. A repair the server refuses falls back to the client's own call, only
  where that cannot run anything twice.
- **`--serialize-tools`** on the stdio relay (S4.3).
- **The HTTP relay's event-stream drain** (S4.4).
- **Found and fixed by S6** (see 6): the HTTP relay no longer answers "not sent" after an
  attempt whose outcome is unknown (`44b9e54`). The stdio relay answers every unanswered client
  request before it stops (`44b9e54`, `154bec3`, and the CI fix of 2026-12-02: never in shadow
  or passthrough mode, never for a request a reconciliation holds).
- **Found and fixed by S7.3's reproduction R3** (`b20c27b`, the one named meeting point with
  Track B for this change): the stdio relay answers a tools/call whose `params` is not an
  object with `-32602`, "not sent", and never forwards it. Shadow mode only logs it. Before,
  the call went through untracked, and the shadow path's client thread crashed on it.

### 3. Safety results

| Evidence | Result |
|---|---|
| SL1: stale listings, refresh off (4 servers) | 0/12 each, 0 unsafe; Phase 1 had sqlite 12/12 false successes |
| CW1 and CW2: crash cells, Python and TypeScript cooperating servers, keyed, both relays | 0/36 unresolved, 0 duplicates, each |
| M1 and M2: compatibility (10 servers; their current releases) | 0 unsafe |
| SER1: server-memory, 16 concurrent writes | 0/160 lost with `--serialize-tools`; 149/160 without |
| S6 protocol v1: 27 StateGuard runs | **safety gate FAILED in runs 23 and 25 (q = 20%)**, see 6 |
| S6 protocol v2: 27 StateGuard runs on the fixed code | **0 safety violations; the gate passed in all 27**, including the re-runs of runs 23 and 25 |

### 4. The compatibility matrix

- **M1:** 10 public servers attempted, 315 rows, 0 unsafe. 2 Pass, 8 Pass with a documented
  limitation; the browser server was not attempted.
- **M2:** the servers' current releases, with 0 unsafe.
  - The Python servers on mcp 2.3.0 are keyed.
  - SDK v2 Node servers run unkeyed. Keying them needs a v2 preload, which is deferred.
  - The FastMCP quickstart does not run on mcp 2.x: an upstream rename.

See `docs/runtime/COMPATIBILITY_MATRIX.md`.

### 5. Capture and measurement

- **C1 (S2.4):** 1,200 calls on 3 real servers, scripted, shadow and auto paired. Every
  denominator check held, with 0 failed and 0 UNKNOWN.
- **T1 (S5.1):** `stateguard trial` on filesystem, sqlite and git, every result as predicted,
  0 unsafe.

### 6. Statistical validation (S6, the fixed protocol of PHASE2_PLAN.md §6)

Every run on both dimensions is in:
- `benchmarks/evidence/validation/S6/RESULTS.md` and `RESULTS_TABLE.md` (v1);
- `.../S6/v2/RESULTS.md` and `RESULTS_TABLE.md` (v2).

**Protocol v1** (`89c8479`, Mon 2026-11-30): all 54 runs.
- **Claims met in 6 cells, all at q = 1%:** W1 sqlite, W1 memory, W2 tsnotes, W1-coop coop
  and tscoop, and W2-coop tscoop.
- **The safety gate FAILED in runs 23 and 25 (q = 20%).**
  - **Run 25:** a StateGuard defect, the HTTP "not sent" after an attempt in doubt. Fixed.
  - **Run 23:** the S6 stdio test client lost an UNKNOWN answer the relay had sent. This is
    shown in a reproduction only. The client is fixed, and the relay hardened.

**Protocol v2** (`154bec3`, §6 unchanged, all 54 runs re-run): finished 2026-12-02, 09:21 IST.
- **The safety gate passed in all 27 StateGuard runs.**
- **Claims met in the same 6 cells at q = 1%**, with Wilson upper bounds from 0.32% (W1-coop
  coop and tscoop, 0 failures) to 0.97% (W2-coop tscoop).
- **StateGuard against raw, pooled over servers** (secondary figures, §6.6):

| q | StateGuard residual | UNKNOWN | StateGuard safety violations | raw residual | raw safety violations |
|---|---|---|---|---|---|
| 5% | 317 / 10,800 | 274 | 0 | 429 / 5,400 | 61 |
| 20% | 1,685 / 10,800 | 1,345 | 0 | 1,633 / 5,400 | 223 |
| 1% | 45 / 10,800 | 44 | 0 | 67 / 5,400 | 8 |

- At q = 20%, StateGuard's pooled residual rate (15.6%) is below raw's (30.2%). Most of
  StateGuard's residual is UNKNOWN, while raw's failures include 223 safety violations.

**The prediction (§6.9), compared openly:**
- It held for W1 and W2 at q = 1% in 3 of 5 cells, and at 20% (no claims).
- **It failed for the cooperating workloads at 5% and 20%.**
- Most of the residual is UNKNOWN, from two sources beyond crash windows:
  - the stdio restart budget (`--restart 2`);
  - HTTP resends that give up within 0.2–0.45 s, while a crashed server takes 1.5–2 s to
    restart.
- As a result, StateGuard on the two Python HTTP servers was no better than raw at q = 5%,
  though raw had safety violations and StateGuard had none.

### 7. Performance overhead (re-measured: P6)

P6 repeats P5's commands on the final code (`b20c27b`): one worker, fault-free, uncontended,
on 2026-12-02. **The result: P5's figures within their noise, as predicted**
(`benchmarks/evidence/realhttp/P6/RESULTS.md`).

- **HTTP, extra time per session against raw**, over 20 paired trials on each of everything,
  notes and tsnotes (raw's own session takes 0.73–0.81 s):
  - every mean is at most 0.046 s (P5: at most 0.056 s);
  - the highest 95% upper bound is 0.116 s.
- **stdio, extra time per call against raw** (sqlite and memory, 480 warm calls and 20 first
  calls per cell):
  - **the unkeyed relay adds under 1 ms per call on average** (0.42–0.97 ms);
  - **a keyed write adds about 4–5 ms warm** (4.4–7.7 ms on the first call), from the key
    record's write, as in P5;
  - a keyed read adds 0.56 ms on sqlite and 1.1 ms on memory, as in P5.
- All 6,000 stdio calls were answered, with 0 session errors.

These are synthetic fault-free figures on one machine, not production latency.

### 8. Regression and CI

**The matrices on the final relay code** (`b20c27b`, S7.4). Synthetic fault injection on
pinned servers:
- **B10** (HTTP, B9's 8 parts): **identical to B9 cell for cell** in every arm, baselines
  included. 0 unsafe in all 22 StateGuard arm comparisons
  (`benchmarks/evidence/realhttp/B10/RESULTS.md`).
- **S13** (stdio, S12's 10 parts): **identical to S12 cell for cell**, with 0 unsafe in all 13
  StateGuard arm comparisons (`benchmarks/evidence/realstdio/S13/RESULTS.md`).
- The baselines' unsafe outcomes are unchanged (for example raw: 24 on notes and tsnotes,
  36 on each stdio server).
- The non-cooperating crash cells stay unresolved, as before (24/36 keyed on HTTP): the relay
  surfaces those crash windows as UNKNOWN and cannot close them.

**The test suites** (`5be0a93`, local):
- **Python 3.11.18, 3.12.3, 3.13.18 and 3.14.6: 6,799 passed, 0 failed, 0 skipped each**,
  plus the isolation tests (12 passed).
- **TypeScript:** `tsc` clean, 74/74 tests.
- **Lint:** ruff, format and mypy (strict; and the mcp 1.x configuration) clean.
- **The first run failed one test on 3.11 and one on 3.12**, both keyed-write tests in
  `test_http_proxy.py`. One saw a note too many, the other a note too few.
  - **Root cause: a test-rig port race, not a StateGuard defect.** The two suites ran side by
    side, and one rig's chosen port was taken by the other suite's process. The rig's guard
    accepted that listener, so one test's call reached the other test's server.
  - It was reproduced deterministically (a rig given a port another process holds).
  - **Fixed in `5be0a93`, test-only:** the rigs now accept a port only when `lsof` shows
    their own process listening (`tests/examples/listeners.py`, with tests).
  - The re-run above is on the fix.

**CI on PR #19** (draft, never merged or marked ready):
- **Run 79** (`89c8479`): two jobs failed (Ubuntu 3.14 and macOS 3.13) on a race in a stdio
  relay test itself, which discarded answers while it waited. Fixed in `60f526e`.
- **Runs 80–82** (`154bec3`, `60f526e`, `6fdf556`): 7 tests failed on every platform. The new
  stop-time answers acted in shadow mode, and for a request a reconciliation held. That is a
  relay defect, fixed in `70b4ecd`.
- **Run 83** (`b20c27b`, the final relay code): all 11 jobs green, on Ubuntu and macOS with
  Python 3.11–3.14, plus lint, mypy and import isolation.
- **Run 84** (`5be0a93`, the rig fix): all 11 jobs green.
- **The session's last commit** (this report's) runs CI as well. Its result was not known
  when this was written: NEXT.md asks the next reader to check it first.

### 9. Deferred work and remaining limitations

- **Keying Node servers on the TypeScript SDK v2** needs a v2 preload. They run unkeyed today.
- **HTTP resends give up before a crashed server is back** (0.2–0.45 s against 1.5–2 s). This
  is the largest source of residual UNKNOWN in S6's HTTP workloads. A resend window tied to
  the upstream's recovery is the most valuable next change.
- **The stdio relay's restart budget** (`--restart 2` in the frozen configuration) runs out in
  sessions with several crashes.
- **UNKNOWN stays UNKNOWN**, by design. On non-cooperating servers, crash windows can only be
  surfaced, never closed. Crash-window closure is claimed only for cooperating servers whose
  key record and side effect commit atomically.
- **Not published:** the release candidates (A5). **No outside testers:** A6 was withdrawn.
- **Track B:** Reddit and Indie Hackers refuse automated collection (robots.txt), so Track B
  rests on GitHub and one Hacker News search pass.
- **The deferral list (PHASE2_PLAN.md §4):**
  - **Done:** items 1–2 and 4–8:
    - the event-stream drain and netem (S4.4);
    - SDK versions beyond the pins (M2);
    - 10 compatibility servers (M1);
    - the TypeScript cooperating server (S3.3);
    - `--serialize-tools` (S4.3);
    - HTTP `--record` (S2.3);
    - `stateguard doctor` (S5.2).
  - **Item 3, partly:** one Hacker News pass. Reddit and Indie Hackers refused collection.
  - **Not done:** item 9 (reproductions beyond the three highest-priority failures) and item
    10 (S6's secondary per-fault statistics). S6 reports every run on both dimensions, but no
    per-fault breakdown.
- **The test rigs' port check uses `lsof`** (found in S7.4, see 8). Where `lsof` is missing,
  two test runs side by side on one machine can still exchange traffic. CI runs one suite per
  runner.

---

## Track B: public failure intelligence

These are counts of reports, not rates (§11). See `research/pfi/ANALYSIS.md` and the pass
logs in `research/pfi/passes/`.

- **Sources and date ranges:**
  - GitHub, public issue-search pages: the MCP Python and TypeScript SDKs, the reference
    servers, the reference client (inspector), and two agent frameworks. Reports created from
    2026-09-01; collected on 2026-11-27 and 2026-12-02.
  - Hacker News, through the public Algolia API: items from 2026-09-14.
- **Access notes:**
  - Reddit's robots.txt disallows all agents, and Indie Hackers' disallows AI agents. Neither
    was collected.
  - On 2026-11-27, this environment's proxy refused all three non-GitHub hosts. On 2026-12-02
    it allowed them.
- **Counts:** 95 records, with 95 root issues after deduplication.
  - 53 confirmed technical failures and 42 likely technical failures. Feature requests,
    opinions and unrelated items were rejected and counted in the pass logs.
  - **By category:** E 15, D 14, C 11, H 9, F 8, J 8, K 8, G 6, B 5, I 5, outside the
    taxonomy 4, Z 2.
  - **By severity:** 3 critical, 21 high, 41 medium, 30 low.
  - **By StateGuard capability:** cannot handle 75, unclear 9, detects 6, recovers 3,
    prevents 2. These counts follow the S7.3 reproductions.
- **Recurring and high-severity patterns:**
  1. calls that hang or are never answered;
  2. session and connection loss;
  3. the reference memory server's locking;
  4. result integrity;
  5. cancellation and request-id handling.
- **The capability map:**
  - **Detects** pattern 1 on the server side (call deadlines).
  - **Recovers** pattern 2 upstream (relay restart or session re-initialization).
  - **Partly prevents** pattern 3 within one relay (`--serialize-tools`).
  - **Cannot handle or unclear** for patterns 4 and 5.
- **Test-suite gaps:** listed in `ANALYSIS.md`.
- **Reproductions (S7.3), the named points where Tracks A and B meet**
  (`benchmarks/evidence/s7/REPRO/RESULTS.md`):
  - **R1, PFI-0087** (cancelling id 1 cancels request "1"): reproduced raw. Through the relay,
    the wrongly cancelled declared read was resent at its deadline and answered (`recovered`).
  - **R2, PFI-0009** (a server closes stdout and keeps running): raw gets no answer. The relay
    answers "outcome unknown".
  - **R3, PFI-0001** (a tools/call whose params is not an object): reproduced raw (silence).
    - It **exposed a StateGuard defect**: the relay forwarded the call untracked, and stopped
      without answering when the server exited; in shadow mode its client thread crashed.
    - **Fixed in S7.3:** the relay answers `-32602`, "not sent". Tests added.
  - **Not reproduced, with the reason:** PFI-0078 (inside a client framework, though S6 found
    and fixed the same pattern in its own test client), PFI-0010 (an SDK limit), the memory
    server's locks between processes, and PFI-0065 (the SSE transport).
- **The prioritised engineering-gap list:** `ANALYSIS.md`, "The prioritised gap list".
  1. hangs;
  2. cancellation and id handling;
  3. HTTP resends during a restart (from Track A);
  4. session loss;
  5. server-side concurrency;
  6. result integrity.

---

## Completion against §9

**Track A:**

| # | Criterion | Judgement | Evidence |
|---|---|---|---|
| A1 | Packaged relays and `--keys auto`, proven end to end on a clean machine | **Met** | S1's end-to-end test from the wheel; O1, the first protected call in 10–11 s |
| A2 | CI green on Ubuntu and macOS, or every remaining failure root-caused | **Met** | Run 83 (`b20c27b`): all 11 jobs green (Ubuntu and macOS, Python 3.11–3.14; lint, mypy, import isolation). Run 84 (`5be0a93`, the rig fix): all 11 green. Runs 79–82 root-caused and fixed (see 8). PR #19 stays a draft |
| A3 | Capture and report; at least 1,000 real-server calls; denominators hold; privacy tests pass | **Met** | C1: 1,200 calls, every check held; the privacy tests are in the suites |
| A4 | Cooperating crash cells 0/36 under the replay rule; non-cooperating servers unchanged and UNKNOWN | **Met** | CW1, CW2 0/36 on each relay; B9 and S12 unchanged from B7 and S10; B10 and S13 in 8 |
| A5 | The repair fallback in place; A1/A2 re-run with 0 safety violations | **Met** | S4.1; SL1 0/12 on four servers, 0 unsafe |
| A6 | The compatibility matrix documented, with 0 safety violations | **Met** | M1 (10 servers, 315 rows) and M2, 0 unsafe |
| A7 | S6 under the fixed protocol, every result on both dimensions | **Met** | v1 and v2, 54 runs each, every run reported; v1's gate failures root-caused and fixed, v2's gate passed |
| A8 | Final regression passes; overhead re-measured; every deferral and limitation listed | **Met** | B10 = B9 and S13 = S12 cell for cell, 0 unsafe; suites 6,799/6,799 on 3.11–3.14, TypeScript 74/74, lint clean; CI runs 83–84 green; P6 within P5; deferrals and limitations in 9 |

**Track B:**

| # | Criterion | Judgement | Evidence |
|---|---|---|---|
| B1 | A committed, repeatable workflow (schema, validator, dedup, queries, access log) | **Met** | `research/pfi/` |
| B2 | GitHub over the documented queries (S5 and the S7 refresh); every other source attempted, accessibility recorded | **Met** | 16 GitHub queries; Hacker News run; Reddit and Indie Hackers refused by their robots.txt, logged |
| B3 | The corpus deduplicated and classified, with counts (never rates) | **Met** | 95 records, 95 root issues; counts in Track B above |
| B4 | Patterns, mapped to capabilities, and the test-suite gaps listed | **Met** | `research/pfi/ANALYSIS.md` |
| B5 | High-value failures reproduced where possible, added to the corpora; the rest documented | **Met** | R1–R3 in `benchmarks/evidence/s7/REPRO` (R3 also in the regression suite); four documented as not reproducible |
| B6 | A prioritised engineering-gap list | **Met** | `ANALYSIS.md` and Track B above |
| B7 | Tracks A and B kept apart | **Met** | this report; they meet only in R1–R3 |
