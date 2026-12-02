# Track B analysis (Phase 2 S7.2, 2026-12-02)

**What this covers:** public failure intelligence, for problem discovery, prioritisation and
test-case generation (PHASE2_PLAN.md §10).
- **Corpus:** `corpus.jsonl`, 95 records, from the S5 GitHub pass (2026-11-27) and the S7.1
  pass (2026-12-02; GitHub and Hacker News).
- **These are counts of reports, never rates.** They say nothing about how often MCP calls
  fail, and nothing about StateGuard's effect (§11). Tracks A and B meet only through a named
  controlled reproduction (S7.3).

## Sources and access

| Source | Access | Reports kept |
|---|---|---|
| GitHub: python-sdk, typescript-sdk, servers (S5, and the S7.1 refresh); inspector, two agent frameworks (S7.1) | public pages, first result page per query | 94 |
| Hacker News (Algolia API) | public API, robots.txt allows; 30 s between requests | 1 |
| Reddit | **not accessible**: robots.txt disallows all agents | — |
| Indie Hackers | **not accessible**: robots.txt disallows AI agents | — |

- **Reports created:** 2026-09-01 onward (GitHub) and 2026-09-14 onward (Hacker News).
- **Collected:** 2026-11-27 and 2026-12-02.
- **Deduplication:** the corpus has no two records with the same root issue. Eight items in
  S7.1 were not counted: four were already in the S5 pass, and four were closed by their project
  as duplicates of reports this pass did not identify.

## Counts (reports, not rates)

**By classification:** 53 confirmed technical failures (labelled a bug by their project) and 42
likely technical failures. Rejected and not kept:
- S5: 13 feature requests, 17 unrelated;
- S7.1: 9 feature requests, 22 unrelated, 2 opinions, 46 unrelated HN items.

**By category (TASKMAP taxonomy):**

| Category | Count |
|---|---|
| E transport / connection | 15 |
| D session / capability | 14 |
| C protocol / conformance | 11 |
| H result integrity | 9 |
| F timeout / transient | 8 |
| J runtime state | 8 |
| K auth | 8 |
| G tool execution | 6 |
| B discovery / staleness | 5 |
| I ambiguous completion | 5 |
| outside the taxonomy | 4 |
| Z StateGuard-induced (reports about other proxies) | 2 |

**By severity:** 3 critical, 21 high, 41 medium, 30 low.

**By StateGuard capability**, claimed only where a Track A mechanism and its controlled
evidence exist (README):

| Capability | Count |
|---|---|
| cannot handle | 75 |
| unclear | 10 |
| detects | 7 |
| recovers | 2 |
| prevents | 1 |

## Recurring and high-severity patterns

1. **Calls that hang or are never answered.**
   - Examples: PFI-0001, -0009, -0019, -0028, -0065 (all high), and -0022.
   - These are SDK clients waiting forever on a server that stopped answering, an error with
     a null id, an event stream that ended, or an SSE error status.
   - **StateGuard detects the server-side cases:** the relays' call deadline answers "outcome
     unknown" instead of a hang (Phase 1 hang cells; S6 hang and lost_exit faults).
   - It cannot fix a client's own wait on its own transport, or the legacy SSE transport.
2. **Losing a session or connection ends everything.**
   - Examples: PFI-0026, -0041, -0054, -0025, and S7.1's python-sdk 3954.
   - **StateGuard recovers the upstream side.** The HTTP relay re-initializes a lost session
     (Phase 1 session_loss cells; S6 session_loss faults), and the stdio relay restarts a dead
     server, within its restart budget.
   - The client-to-relay link is not covered.
3. **Concurrency and locking in the reference memory server.**
   - Examples: PFI-0060, -0062, -0063 (critical), S7.1's 5683 and 5689, and a security
     advisory (PFI-0069, critical).
   - `--serialize-tools` prevents concurrent writes through one relay from losing each other
     (SER1: 149/160 lost without it, 0/160 with it). It cannot fix locks between processes,
     or file-permission races. These are **cannot handle**.
4. **Result integrity.**
   - Examples: PFI-0010 (1 MiB limit), -0017 (content lost, critical), -0052, and S7.1's 3712
     and 3709.
   - These are mostly inside the SDK and beyond any relay. StateGuard's result checks are
     shadow-only and have no Phase 2 evidence, so these stay **unclear** or **cannot handle**.
5. **Cancellation and request-id handling.**
   - PFI-0087 (high): cancelling numeric id `1` also cancels request `"1"`.
   - PFI-0078 (high): cancelling an agent run drops sibling calls that had already finished.
   - PFI-0023 and S7.1's -0083 (openai-agents 5054): cancellation not stopping work.
   - **This is the most direct link to Track A.** S6 found the same pattern as PFI-0078 in
     its own stdio test client: a sibling's "Connection closed" cancelled a call whose answer
     had already arrived, recording a false failure. That was fixed in `154bec3`.
   - Whether the relays keep `1` and `"1"` apart is reproduced in S7.3.

## Test-suite gaps (failures the suite does not cover)

| Gap | From | Status after S7.3 |
|---|---|---|
| Request ids `1` and `"1"` in flight together through a relay, one cancelled | PFI-0087 | see S7.3 |
| A server that closes stdout but keeps running | PFI-0009 | see S7.3 |
| A request line the server cannot parse, with the server staying silent | PFI-0001 | see S7.3 |
| A client whose cancellation drops siblings' finished answers | PFI-0078; the S6 harness | the S6 client is fixed; this is a client-side pattern, not a relay test |
| Results over 1 MiB over event streams | PFI-0010 | not covered: SDK limit |
| An error answer with a null id | PFI-0019 | not covered |
| Event streams that reconnect indefinitely | PFI-0025 | not covered |
| Locks between processes in a server | PFI-0060/-0062/-0063 | not covered: inside the server |

## The prioritised gap list (for the Phase 2 report)

Ranked by severity, recurrence in the corpus, whether the harness can reproduce it, and
StateGuard's ability to address it:

1. **Hangs and unanswered requests** (pattern 1). High, recurring, reproducible, and detected
   today. Gap: the clients' own transports.
2. **Cancellation and id handling** (pattern 5). High, reproducible, unclear today. S7.3
   tests it.
3. **HTTP resends that give up before a crashed server restarts.** This comes from Track A
   (S6), not Track B. It is listed because pattern 2 reports the same user-visible failure.
4. **Session loss** (pattern 2). High, recurring, recovered upstream. Gap: the
   client-to-relay link.
5. **Server-side concurrency** (pattern 3). Critical, recurring. Only partly addressed:
   `--serialize-tools` covers a single relay.
6. **Result integrity** (pattern 4). Critical in one case. Not addressed: needs evidence before
   any claim.
