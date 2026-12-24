# StateGuard — scheduled-session handoff

Read this first in every scheduled engineering session. It is the short
handoff; `TASKMAP.md` is the durable record and
`KEY_INJECTION_AND_HTTP_RELAY.md` holds the latest results. Code and tests are
ground truth. Labels: VERIFIED / INFERRED / UNVERIFIED.

## Phase 2 (2026-11-18 to 12-07): approved by the founder on 2026-11-17

**Status, 2026-12-14: Phase 3 (developer acquisition) is under way, on the founder's instruction of 2026-12-04.**
- The campaign plan, pipeline and ready-to-post drafts live in the founder's private doc,
  not in this public repository. No prospect data is ever committed here.
- Done in the repo:
  - README front door for MCP retry safety and the `docs/start/` landing pages (`ff5c44d`);
  - a correction: StateGuard forwards a client's own retry, so the README says "never
    re-sends", not "never runs twice" (`97ae282`);
  - the work branch merged into `main` with the founder's approval (#19, `ff374aa`,
    2026-12-14). Zero-install from `main` works: `uvx --from git+https://github.com/dood1ebyte/stateguard stateguard --help`.
  - the 0.2.0 release: pushing the tag `v0.2.0` runs `.github/workflows/release.yml`, which builds,
    smoke-tests and publishes `sguard` to PyPI through trusted publishing (no stored token).
- First outreach went out on 2026-12-14, one to one, from the founder's Gmail. The pipeline is
  tracked in the private doc.
- `sguard` 0.2.0 is on PyPI (published 2026-12-16 through the trusted publisher; the PyPI name
  `stateguard` is an unrelated project).
- **External evidence, 2026-12-17:** StateGuard in front of double-take's Square and Adyen fakes
  (layer 1), `benchmarks/double-take/README.md`. VERIFIED: it prevented none of the 6 duplicates,
  all of them the client's own second call; it was transparent in shadow and auto (22/22 cells
  identical, provider requests 36/36); `--deadline-scope all` turned the first answer of all 7
  slow-provider cells into "outcome unknown". It found the CommonJS keys bug fixed in `aa060e1`
  (unreleased).
- **Product gaps the campaign surfaced**, in priority order:
  1. ~~a client-retry guard~~: built 18 Dec as `--hold-resends` (stdio relay); in the
     double-take rerun it took duplicates from 6 to 0 of 22 cells. In the HTTP relay too
     (across sessions) since 18 Dec;
  2. ~~keys for Node servers on the TypeScript SDK v2~~: built 24 Dec (unreleased);
  3. a per-tool "safe to re-issue" check in `stateguard doctor`;
  4. toolkits that report their own timeout as "failed" (Adyen's "Failed to refund payment"):
     at most an operator rule reading that answer as "unknown".

**Phase 2 is complete** (S7). See "Handoff (end of S7 and of Phase 2)" and
`docs/runtime/PHASE2_COMPLETION_REPORT.md`.

**Source of truth:** `docs/runtime/PHASE2_PLAN.md`. It holds:
- the plan, and each session's deliverables, acceptance and fallbacks;
- the deferral list;
- clarifications A–D;
- the fixed S6 protocol;
- approvals A1–A7 (A6, recruitment, withdrawn) and the rule that there is no external contact
  or data sharing (section 8);
- the two validation tracks (section 10, Track B method; section 11, evidence integrity).

**Validation strategy, amended by the founder on 2026-11-17:**
- **No external developer recruitment, contact or data sharing.** Phase 2 does not depend on
  outside developers, and their absence is not a blocker.
- **Track A:** controlled engineering validation, unchanged, including the fixed S6 protocol.
  It is the only basis for measured reliability claims.
- **Track B:** public failure intelligence. MCP failure reports are collected from GitHub
  first, then Reddit, Hacker News, Indie Hackers and others; public information only.
  - Its workflow is built in S5 (S5.5), and its analysis and reproductions are done in S7.
  - It is never used for reliability rates, failure-reduction percentages, a sub-1% claim, or
    the S6 fault mix.

Where it differs from the Phase 1 rules below, it wins. Each session runs from its scheduled
task's prompt plus that file.

**Schedule** (09:00–14:00 IST, five hours at most; do not move, extend or compress). Every task
fires into this conversation (`session_01NykZHSv2cJyQrzsT2GQbv8`), on the repository
`dood1ebyte/stateguard`, branch `claude/serene-bohr-o28snr`. Verified with `list_triggers` on
2026-11-17.

| Session | Date (IST) | Fires (UTC) | Scheduled task |
|---|---|---|---|
| S1 | Wed 2026-11-18 | 03:30 | `trig_01JBfioVdCgAAaNB85oA8n9C` (the Phase 1 Session 6 task, repurposed: same ID, new name and prompt) |
| S2 | Fri 2026-11-20 | 03:30 | `trig_013DogfP9exuQ7k4LauoKrtC` |
| S3 | Mon 2026-11-23 | 03:30 | `trig_0157stVvT3YaY66MTtGw8zSD` |
| S4 | Wed 2026-11-25 | 03:30 | `trig_01B3yXNEdKm8VqBNTLZdNYv7` |
| S5 | Fri 2026-11-27 | 03:30 | `trig_01JNxhLzF7ggD1XhnTbXavY3` |
| S6 | ~~Wed 2026-12-02~~ **Mon 2026-11-30**, from 10:56 IST | — | `trig_01TffaUVKQLkTE3TVX1cxePN`, **disabled** (S6 run in the conversation) |
| S7 | ~~Mon 2026-12-07~~ **Wed 2026-12-02** | 03:30 | `trig_01GtcNizdnuWpP4CyzBgk2km` (moved; its prompt says to finish S6's unfinished runs first) |

**Schedule change (founder, Mon 2026-11-30, in this conversation):** "change the schedule and
start s6 this minute, and keep s7 on wednesday if you cannot finish it today".
- S6 started at 10:56 IST in that day's window, which ends at 14:00 as usual.
- S7 moved to Wed 2026-12-02, 09:00 IST.
- Verified with `update_trigger`:
  - the S6 task is disabled;
  - the S7 task fires at 2026-12-02T03:30Z.

**Not part of Phase 2, left untouched:** "StateGuard outreach: daily reply check"
(`trig_013ZparK8VtEKmw6YVh4ZRtR`) and every Venture Lab task.

**Draft PR #19** (https://github.com/dood1ebyte/stateguard/pull/19), opened 2026-11-17 under A2,
for CI only.
- Never merge it, and never mark it ready, without the founder's separate approval.
- Every push to the branch updates it.
- **CI is green on the S1 code.** Run 53 (head `def9cc6`) passed all 11 jobs: Ubuntu and
  macOS × Python 3.11–3.14, mypy (both configurations), ruff, and import isolation.
  - S1.3 root-caused and fixed the three failures of the first runs (`d486a58`):
    - an unreadable `/root` path in a test's probe;
    - `prctl`, which is Linux-only;
    - a macOS 3.11 timing margin.
    Run 50 on `d486a58` was green.
  - Run 51 (`0e606f3`) hung in a new CLI test, which started a real HTTP relay (fixed in
    `85f5c97`). I cancelled it, and also run 52, which run 53 superseded.
- **Evidence-only commits carry `[skip ci]`**, so data commits do not each queue the macOS
  matrix. Every code commit, and the session's last commit, runs full CI.
- **S2 (2026-11-20):**
  - run 55's macOS auth flake was root-caused and fixed (`ca30096`);
  - run 57 (S2.1) was green;
  - run 59 (S2.3) passed 10 of 11 jobs. macOS 3.13 died in the runner's action download, with
    no step of ours run, and was re-run once;
  - see "S2 result".
- **S3 and S4 (2026-11-23, 11-25):**
  - **Run 61** (`a9d1c7a`): macOS 3.14 failed in `test_real_capture`, the deadline-thread
    race. Fixed in `7022ff3`; run 62 was green.
  - **Run 63** (`78e7b94`, evidence and docs only): macOS 3.14 failed in a reconciliation
    test that read the audit log before the relay's `reconcile_answered` line.
    - Reproduced with a 0.3 s delay, 3/3 failures; fixed in the test (`3cc063d`). The relay is
      unchanged.
  - **Run 64** (`290ba5d`, S4.1): green.
  - **`netem.yml` run 1** (`0dd8604`): green; its results are in NR1.
  - See "S4 result" for the session's last runs.
- **S5 (2026-11-27):**
  - **Runs 67–71** (S4's last code commits) were red on macOS: the lane test's margin, and
    coverage at 79.66%. Both were fixed in `b4dae2b`; **run 72 passed all 11 jobs**, and run 73
    (`0c05179`) passed.
  - **Runs 74 and 75** (`d2801cd`, `d49df75`) failed on `test_cli`'s hard-coded "0.1.0" after
    the version became `0.2.0rc1`. Fixed in `45b684e`; **run 76 passed.**
  - **Run 77** (`e76475c`, the `--keys auto` fix): **passed all 11 jobs.**
  - **`netem.yml` runs 10–12:** green.
  - The session's last commit runs full CI: see "Handoff (end of S5)".

**Approvals:**
- A1, A2, A3 and A4: approved (A4's boundary is kept; no developer data is expected).
- **A6 (recruitment): withdrawn on 2026-11-17.**
- **A5: no publishing.**
- **A7: no credentials.**

### S1 result (Wed 2026-11-18, 09:02–11:15 IST): all deliverables done

- **S1.1, done** (`0e606f3`, test fix `85f5c97`):
  - the relays are package modules, `stateguard.relay.stdio` and `stateguard.relay.http`;
  - they run as `stateguard relay stdio [opts] -- <server>` and
    `stateguard relay http --upstream URL [opts]`, or as `python -m stateguard relay ...`;
  - `examples/mcp/stdio_proxy.py` and `http_proxy.py` are thin wrappers. Imported, they are
    the package modules themselves (a `sys.modules` alias), so every existing test, driver
    and monkeypatch works unchanged;
  - `stateguard relay http` without the `mcp` extra exits 2 and names the extra.
- **S1.2, done** (`0e606f3`, plus `def9cc6`: `--keys auto` requires `--retry auto`):
  - `--keys auto` (default off) starts:
    - a Python server (`python SCRIPT`, `python -m MODULE`, a console script whose `#!` names
      Python) under the injector;
    - a Node server (`node ENTRY`, or an npm bin with `#!/usr/bin/env node`) with the preload.
  - Everything else runs unkeyed, with the reason on stderr and in
    `relay_started.keys.unkeyed_reason`; that covers `npx`, `uvx`, `docker`, shell
    wrappers, binaries, and `python` with an option before the script.
  - The decisions are recorded in `KEY_INJECTION_AND_HTTP_RELAY.md` section 9:
    - keyed tools = `--keyed-tools` plus the tools declared `non_idempotent` or `idempotent`
      in `--effects` (no implicit "every non-read tool"; a wildcard in the adapters is
      deferred);
    - the store is `~/.stateguard/keys.db`, with a scope per server command;
    - the Python server imports stateguard from a directory that holds only it;
    - the preload ships in the wheel (`stateguard/relay/ts/`);
    - the advertisement is verified after each listing (`keys_advertised` /
      `keys_not_advertised`);
    - npx and uvx support was not attempted.
- **Acceptance:**
  - **End-to-end test, from the wheel** (`tests/examples/test_relay_keys_auto_e2e.py`):
    - builds the wheel and installs it alone in a fresh virtual environment;
    - runs `stateguard relay stdio --keys auto -- node <pinned server-memory>`;
    - `add_observations` is keyed;
    - a TEST-ONLY `after_record` crash is answered `replayed`, with one answer and one
      effect. **Passes locally.** In CI it skips, because the pinned Node server is not
      installed there.
  - **B7, the HTTP matrix through `stateguard relay http`:** every StateGuard cell of all 8
    parts equals B5/B6:
    - notes and tsnotes: sg 84/192, sg_keyed 24/192, sg_keyed_deadline 0/192;
    - everything: sg 12/96, sg_deadline 0/96;
    - crash cells: keyed 24/36, with `after_record` 0/12;
    - controls: 0;
    - 0 unsafe outcomes and 0 relay-record mismatches.
    The only difference anywhere is a baseline arm, which runs no relay: tsnotes naive
    `read/none` 0/12, against 1/12 in B5. The plan named that in advance.
  - **S10, the stdio matrix through `stateguard relay stdio`:** every StateGuard cell equals
    S8/S9:
    - sqlite, memory and filesystem: sg 84/156, sg_keyed 24/156;
    - memory_idempotent: 0/96;
    - slow: 0/12 per server;
    - 0 unsafe outcomes and 0 relay-record mismatches; the baselines were identical too.
  - **New `sg_keys_auto` arm**, where the relay wraps the plain server command itself:
    identical to sg_keyed on its 4 cells on all three servers:
    - `write/none` executed;
    - `after_record` replayed;
    - `after_begin` and `after_effect` surfaced as unknown, never success or failure;
    - 0 unsafe.
  - **Interruption:** a container restart cut S10 `filesystem` short at 240/624 rows. Those
    rows are kept as `rows_filesystem_interrupted.*` and are not counted. The part was re-run
    complete as `filesystem_r2` (run log in S10's `PLAN.md`).
  - **Comparison tool:** `benchmarks/runtime/compare_cells.py`. The per-part results are in
    `summary_*.compare.txt`.
  - **CI:** green on `def9cc6` (run 53, all 11 jobs).
  - **Suites, final code:** Python 3.11.18, 3.12.3, 3.13.18 and 3.14.6 each 6662 passed,
    0 failed, 0 skipped, with `STATEGUARD_MCP1_PYTHON` set. The first 3.14 run had 2
    errors: the end-to-end fixture called the interpreter's pip, and that venv has none. The
    fixture now uses the fresh venv's own pip (`e6bdd18`); the re-run was clean.
  - **TypeScript:** `tsc` clean, tests 74/74.
  - **Lint:** ruff, format and mypy (both configurations) clean.
- **Deferred or not attempted in S1:** nothing from the S1 agenda.
  - Out of scope and noted for later sessions: `npx`/`uvx` keying, a keyed-tools wildcard
    in the adapters, and `--keys auto` for the HTTP relay (it connects to a URL; it starts
    no server).
  - The deferral list (`PHASE2_PLAN.md` section 4) is unchanged; no earlier session had
    deferred anything yet.

### S2 result (Fri 2026-11-20, 09:01–10:20 IST): all deliverables done

- **Before S2's agenda:** run 55's macOS 3.13 failure was root-caused and fixed (`ca30096`). The
  auth test's late answer at 0.45 s raced the 0.3 s deadline: the relay acts on the deadline
  when its deadline thread next wakes. Reproduced: with a coarse tick, 0.45 s gave
  authentication 20/20 and 0.9 s gave unknown 20/20, and in both 0 calls were told success
  and 0 retried. The late cases now answer at 0.9 s. No safety issue.
- **S2.1, done** (`ddf8b9c`): `stateguard capture stdio|http --dir DIR [--label]` and
  `stateguard report [--check] BUNDLE`.
  - The bundle holds:
    - the mask-redacted recording, with numbers masked (`--record-mask-numbers`, new on both
      relays);
    - the invocation records, through an allowlist with no ids and no text;
    - key-store counts;
    - a manifest with SHA-256s;
    - the report.
  - The report rebuilds from the bundle alone. It covers:
    - outcomes per call (succeeded, tool error, failed, UNKNOWN, not successful), with Wilson
      intervals;
    - retries, and would-retry in shadow;
    - latency and relay-overhead percentiles.
  - The raw audit log and the key store never enter a bundle.
  - Documented in `REAL_CAPTURE.md`.
- **S2.2, done** (`7edf71c`):
  - **Denominator checks:** client calls = records, unfinished counted, answers = finished,
    none answered twice, recording complete.
  - **Key-store duplicate detection:** identical calls executed under more than one key, counts
    only. Verified on a deliberately duplicated keyed call:
    - at the store level;
    - end to end on the pinned server-memory with `--keys auto`: 5 executions, 1 repeated, and
      the server said "executed" five times. The file shows the marker once, because the
      server skips an observation it already holds.
- **S2.3, done** (`b291562`): `stateguard relay http --record`, shadow only.
  - It refuses `--passthrough` and `--retry auto`.
  - It has the same recorder and redactor as stdio, with taps in all four directions, JSON and
    event stream.
  - `stateguard capture http` writes the bundle when the relay is stopped.
  - The HTTP relay's `main()` now returns after a graceful SIGINT/SIGTERM (uvicorn raises the
    signal again).
- **S2.4, done: C1** (`benchmarks/evidence/capture/C1/`, plan before rows, code `9de0a26`).
  Labelled **real server, scripted workload**:
  - **Servers:** git 2026.8.18, server-filesystem 2026.8.31, and fetch 2026.10.10 against a
    local site.
  - **Size:** **1,200 tool calls**: 200 per server and arm, shadow and auto, paired by seed.
  - **Results:**
    - every denominator check holds;
    - 0 failed, 0 UNKNOWN;
    - tool errors (git 8, filesystem 7, fetch 8 per arm) are the deliberate misses, equal in
      all 12 pairs;
    - all 24 reports rebuild from their bundles (re-verified from the tarballs);
    - no typed value is in any bundle;
    - overhead p50 1.0–1.3 ms.
  - **A missed prediction, recorded in RESULTS.md:** auto resent the 23 tool errors, all on
    declared reads, by the retry rule. Each resend got the same answer.
- **Tests:**
  - Python 3.11.18, 3.12.3, 3.13.18 and 3.14.6: each 6677 passed, 0 failed, 0 skipped.
  - TypeScript: `tsc` clean, tests 74/74.
  - ruff, format and mypy: clean.
- **CI:** green on S2.1's code (run 57). On S2.3's code (run 59), 10 of 11 jobs passed. macOS
  3.13 failed in the runner's "Prepare all required actions": it could not parse its downloaded
  `actions/checkout` `action.yml`, and no step of ours ran. That job was re-run once. The
  session's last commit runs full CI.
- **Deferred or not attempted:** none of the S2 agenda.
  - **Noted, not fixed:** on HTTP, per-call overhead is not matched (upstream ids are the
    relay's own), and the report says so.
  - The deferral list is unchanged. No earlier session had deferred items, so none were taken,
    and S3 was not started.

### S3 starting checklist (Mon 2026-11-23, 09:00 IST)

1. Run `TZ=Asia/Kolkata date`; check git is `0 0` with origin; check the toolchain. On
   2026-11-20 these were present: `.venv`, `/tmp/mcp1`, `/tmp/venv311`, `/tmp/venv312`,
   `/tmp/venv314b`, node v22.23.4, `/opt/sg-servers/*`, `adapters/typescript/node_modules`,
   and `/tmp/sgpy` (git and fetch servers).
2. CI: confirm the last run on PR #19 is green. Re-run once only if a job died before any test
   body ran.
3. Start the Python 3.13 baseline suite in the background.
4. Do S3 per `PHASE2_PLAN.md` (it depends on S1.2, done):
   - **S3.1:** a Python helper that commits the key's record in the same SQLite transaction as
     the effect, and a cooperating reference server with notes in SQLite.
   - **S3.2:** the recovery-check hook (`STATEGUARD_RECOVERY_CHECK`) under the replay rule.
   - **S3.3:** the TypeScript atomic helper and its server.
   - **S3.4:** the crash cells, and `SERVER_IDEMPOTENCY_CONTRACT.md`.
5. **The acceptance:**
   - on cooperating servers only: `after_begin`, `after_effect` and `after_record`, × 12 each,
     0/36 unresolved with 0 duplicates;
   - non-cooperating servers unchanged from Phase 1;
   - late-attempt and fencing tests;
   - every new test fails without its change.
   Fallback: S3.3.
6. **Batch evidence:**
   - the plan is written before any row;
   - `run_batch.py` takes `--suite capture` and the capture driver;
   - evidence-only commits carry `[skip ci]`;
   - the last commit runs full CI.

## Rules for scheduled sessions (owner, 2026-11-05)

- Branch `claude/serene-bohr-o28snr` (the head of PRs #14–#18; VERIFIED
  2026-11-05: 0 behind and 9 ahead of `main`). Push to that branch only, with a
  plain fast-forward `git push`. Never push to `main`, merge, rebase,
  force-push or rewrite history. If the local branch and `origin` have
  diverged, or a push is rejected, stop: record the conflict in the session
  log and leave it for the owner.
- One draft PR from the branch to `main` may be open for review; keep it
  current. Never mark it ready or merge it.
- One task per session, within the time cap set in the session prompt. No new
  scope, no new projects, no long reports: a few lines here and in TASKMAP.
- Install like CI: `python3 -m venv /tmp/sgvenv && /tmp/sgvenv/bin/pip install -e ".[pydantic,mcp,dev]"`.
  `uv run` does not install the package.
- Tests: run the targeted tests while working; run the full suite once before
  the push (about 9 min wall time in the cloud sandbox, measured 2026-11-05).
- **Corrected 2026-11-06:** `test_on_a_platform_without_pid_namespaces_the_scope_is_refused`
  was misdiagnosed as sandbox-only. It failed on Python 3.13+, which CI tests, because
  `shutil.which` follows a patched `sys.platform` ("win32") and the relay resolved the program
  before checking the platform. The relay now checks the platform first. Expect 0 failures.
- Also run `ruff check src/ tests/`, `ruff format --check src/ tests/` and
  `mypy src/` before pushing (CI runs them).

## Phase 1 (2026-11-05 to 11-18): MCP reliability, the founder's mandate

The founder's Phase 1 mandate supersedes "one task per session". Within the scheduled windows
below, work continuously: take the next item, finish it, take the next. The git rules above
still hold. Report only at completion
(Phase Completion Report, then stop and wait for Phase 2 authorization) or on a genuine blocker.

**Facts (VERIFIED 2026-11-05):**
- The container was replaced between sessions. Everything outside the repository was lost:
  `/root/stateguard-captures` held the raw rows, plans, snapshots and drivers behind M16–M20,
  and the three untracked outreach notes (never committed, so not recoverable).
- From now on, measurement code lives in `benchmarks/runtime/realhttp/` and evidence in
  `benchmarks/evidence/realhttp/<batch>/`, both committed.
- The toolchain must be rebuilt per container (see "Environment" below).
- No open PR, and no CI run on the branch since `ec339ab`. Opening a PR needs the founder.

**Environment (each fresh container):**
`python3 -m venv .venv && .venv/bin/pip install -e ".[pydantic,mcp,dev]"`;
`python3 -m venv /tmp/mcp1 && /tmp/mcp1/bin/pip install mcp==1.9.4 mcp-server-sqlite==2025.4.25 pydantic==2.11.7`;
`(cd adapters/typescript && npm ci)`; pinned third-party servers into `/opt/sg-servers/` (`npm install` in `everything/`, `memory/`, `filesystem/`: `@modelcontextprotocol/server-everything@2026.8.31`, `server-memory@2026.8.31`, `server-filesystem@2026.8.31`). Other Pythons for CI's matrix: `/usr/bin/python3.11`, `/usr/bin/python3.12`; 3.14 with `uv python install 3.14 --install-dir /opt/uvpython` (not under /root: the executor-scope tests run a child as an unprivileged user).
Full suite: `STATEGUARD_MCP1_PYTHON=/tmp/mcp1/bin/python .venv/bin/pytest tests/`.

## Schedule (founder, 2026-11-05): mandatory

Engineering only inside the approved windows, each 5 h from 09:00 IST: Fri 2026-11-06, Mon 11-09,
Wed 11-11, Fri 11-13, Mon 11-16, Wed 11-18. Outside them: no engineering, installs,
benchmarks, tests, code changes, commits or pushes. Preserving state and status reports are
allowed. Early completion or idle capacity never advances the schedule.
- **Scheduled tasks:** each fires into session `session_01NykZHSv2cJyQrzsT2GQbv8`, created
  2026-11-05:
  - Session 1, `trig_01MBaCJ5CbraSn3h3YLyKek2`, 11-06;
  - Session 2, `trig_01Dh9zhF3bYhccgrpSsEaa7r`, 11-09;
  - Session 3, `trig_01Df14Kxh58VnHxQMsoovLmW`, 11-11;
  - Session 4, `trig_01EPT7D9dKwSkNjJozgNQnQ1`, 11-13;
  - Session 5, `trig_01JK1QRZxsKzfao7RfLfLDVA`, 11-16;
  - Session 6, `trig_01JBfioVdCgAAaNB85oA8n9C`, 11-18.
  - **Extra session** (the founder, 2026-11-13: "schedule an extra session today. use it at
    maximum capacity"): `trig_01HJUHp5EKmRt2h2Q2dPuHRW`, Fri 11-13, 17:15–22:15 IST. It
    advances the queue; Sessions 5 and 6 continue with what remains.
    It was cut off at about 17:53 IST (the turn ended without closing out: the A2 harness
    uncommitted, no NEXT.md update). On the founder's "Try again" (Sat 11-14, 20:21 IST),
    it resumed with the time it lost: Sat 20:22 to Sun 00:45 IST.
    It was cut off again at about 22:40 IST (the founder's usage limit; R1's harness and plan
    were pushed, its scorer uncommitted). On the founder's "Please continue from where you left
    off" (Sun 11-15, 01:22 IST), it resumed with the time it lost: to 03:20 IST, no new task
    after 02:50. It closed at 01:54 IST.
  - **Session 5, held early** (the founder, Sun 11-15: "complete the next session now itself
    and advance as per schedule in the following sessions after that … can advance to next
    sessions if you are done early … unless i tell you, you will not be allowed to work
    outside the schedule"): Sun 11-15, 04:15–09:15 IST, run under Session 5's stored prompt.
    It finished Session 5's agenda, then went on to Session 6's: the Phase Completion Report.
  - **Phase 1 is complete** (`PHASE1_COMPLETION_REPORT.md`), and the founder was notified at
    the end of Session 5.
  - **Superseded on 2026-11-17.**
    - The Monday task (`trig_01JK1QRZxsKzfao7RfLfLDVA`) fired on 11-16 and only logged a line.
    - The Wednesday task (`trig_01JBfioVdCgAAaNB85oA8n9C`) was repurposed, on the founder's
      instruction, as Phase 2 S1 (see "Phase 2" above).
    - Phase 2 is authorised and runs from `PHASE2_PLAN.md`.
- **The 14:00 IST end** is enforced by each session's own clock checks, not by the platform.

### S3 result (Mon 2026-11-23, 09:00 to about 09:10 IST): interrupted, finished in S4

- **Done on 2026-11-23:**
  - S3.1, the Python cooperating notes server and its tests (`a9d1c7a`);
  - CW1's plan and drivers (`6b0de13`).
- **The interruption.** The session stopped at about 09:10 IST, before CW1 ran, before the
  contract update, and before any handoff.
  - The cause was not recorded. No commit or note after `6b0de13` says why, and nothing was
    lost: both commits were on origin.
  - CI run 61 (`a9d1c7a`) failed on macOS 3.14 (`test_real_capture`, the deadline-thread race).
    It was fixed in S4 (`7022ff3`).
- **Finished in S4 (2026-11-25), never-cut items first:**
  - **CW1** (`78e7b94`): on the Python cooperating server, keyed, 0/36 unresolved with 0
    duplicates on each relay. Non-cooperating crash cells are identical to Phase 1.
  - **`SERVER_IDEMPOTENCY_CONTRACT.md` §4.5:** the replay rule and the boundary.
  - **Then, as deferred items:**
    - S3.2, the recovery-check hook (`7643452` for Python, `f1e0490` for TypeScript);
    - S3.3, the TypeScript cooperating server (`e22ce8e`), with CW2.
  - See "S4 result".

### S4 result (Wed 2026-11-25, 09:01 to about 10:31 IST): agenda done; interrupted before its close

- **First, S3's never-cut items:**
  - CW1 and contract §4.5 (`78e7b94`);
  - the run-61 test-margin fix (`7022ff3`).
- **S4.1, done** (`290ba5d`): schema-repair safety.
  - With refresh off, no repair or refusal is made on an unconfirmed listing: the call is
    forwarded unchanged, and the proposal is logged as withheld.
  - A repair the server refuses falls back to the client's own call, but only on `-32602` or
    for a tool declared `read_only` or `idempotent`.
  - **SL1:** the A1/A2 stale-listing cells with refresh off are 0/12 on sqlite, memory, notes
    and tsnotes, with 0 unsafe. Phase 1 had sqlite at 12/12 false successes.
- **S4.2, done:** M1, the compatibility matrix (`docs/runtime/COMPATIBILITY_MATRIX.md`).
  - 10 servers attempted, 315 rows, 0 unsafe.
  - 2 Pass, 8 Pass with a documented limitation; the browser server was not attempted.
- **S4.3, done** (`572c74e`): `--serialize-tools` on the stdio relay.
  - **SER1:** server-memory with 16 concurrent writes lost 0 of 160 with the flag, against 149
    of 160 without it (150 with no relay). Each lost write was told success: the server's own
    defect.
- **S4.4, done** (`0dd8604`): the event-stream drain.
  - **NR1:** under netem on a GitHub runner, new connections fell from 40 to 0 per 40 calls,
    and p50 per call from 54.6 to 34.3 ms at 5 ms one-way delay.
  - Caveat: a server that does not set TCP_NODELAY can stall on a reused connection.
- **Deferred S3 items, done** (window rule 3):
  - S3.2, `STATEGUARD_RECOVERY_CHECK` (`7643452`, `f1e0490`, `b1e80f6`);
  - S3.3, the TypeScript cooperating server, with **CW2** keyed at 0/36 and 0 duplicates on
    each relay (`e22ce8e`).
- **Regressions:**
  - **B8 and S11** (S4.1's code): identical to B7 and S10 cell for cell.
  - **B9 and S12** (the final code, `d429817`): B9 is identical to B7; S12 was finished in S5,
    see below.
- **The interruption.** S4 stopped at about 10:31 IST, during B9's `notes_control` part. Its
  223 rows are kept, labelled interrupted. The cause was not recorded; the container was
  replaced afterwards. Not done before it stopped:
  - the full suites;
  - this handoff;
  - the END report.
  The disk survived, and S5 finished all three.

### S5 result (Fri 2026-11-27, 09:01 to about 10:59 IST): all deliverables done

- **First, S4's close.**
  - **CI runs 67–71** (macOS) were red, for two reasons:
    - **The lane test:** its second call ran a 0.2 s handler against a 0.3 s deadline, and a
      slow runner tripped it. Reproduced with a 0.35 s handler. The relay was correct, so the
      test was fixed.
    - **Coverage:** the total was 79.66%, under the 80% gate. S4's new code runs in subprocess
      relays, which coverage does not count. In-process tests were added.
  - Both were fixed in `b4dae2b`; **run 72 passed all 11 jobs.**
  - B9 and S12 were re-run on the final code. B8, S11 and B9 results were written.
- **S5.1, done** (`c504e38`): `stateguard trial`.
  - **T1** (real filesystem, sqlite and git servers, scripted): every result as predicted,
    0 unsafe.
- **S5.2, done:**
  - `stateguard doctor` (`d49df75`);
  - the snippets (`docs/runtime/ONBOARDING.md`);
  - **O1:** 10–11 s from a clean environment to the first protected call, against the
    5-minute target.
- **S5.3, done:** release candidates `0.2.0rc1` and `0.2.0-rc.1`, from `d49df75`, verified in
  fresh environments and **not published**.
  - The sdist fell from 45 MB to 0.4 MB.
  - The npm package now ships compiled `dist/`.
- **S5.4, done:**
  - **Frozen configuration:** `docs/runtime/RECOMMENDED_CONFIG.md` (`51f07a5`).
  - **Reproduction:** `scripts/reproduce.sh` and `docs/runtime/REPRODUCE.md`. B7's
    `crash_notes` was reproduced cell for cell from a fresh clone (REPRO-20261127).
- **S5.5, done** (`0c05179`): `research/pfi/`, with its schema, validator, dedup, counts,
  queries and access log, and the first GitHub pass. **Report counts, not rates:**
  - 93 issues reviewed;
  - 63 kept: 31 confirmed and 32 likely technical failures;
  - 30 rejected: 13 feature requests, 17 unrelated.
- **The GitHub search API was not used.** The proxy attaches a credential to `api.github.com`,
  which would exceed the session's GitHub scope. Public pages were read instead.
- **Track B's other sources: not accessible from this environment.** S5.5 asks for queries
  per source, and `queries.md` had GitHub's only. These were added after the agenda, before any
  access attempt (`4d2a536`):
  - HN-1 to HN-3 (Hacker News);
  - RD-1 to RD-3 (Reddit);
  - IH-1 (Indie Hackers).
  - **The cause was this environment, not the sites.** The proxy refused all four hosts (403 at
    CONNECT). The web-fetch tool could not resolve the Hacker News or Indie Hackers hosts, and
    it refuses Reddit.
  - Logged as "not accessible" in `access_log.jsonl` and `passes/2026-11-27-other-1.md`. No
    query was run and nothing was worked around, so the first pass stays GitHub-only (S5
    fallback 2).
- **After the agenda, deferral-list item 2 (window rule 3): M2,** M1's cells on the servers'
  current releases (`benchmarks/evidence/compat/M2/`). 0 unsafe.
  - **The SDK v2 Node servers did not start under `--keys auto`:** the preload threw.
    - **Fixed in `e76475c`:** they now run unkeyed, with the reason, and 12/12 calls succeeded
      after the fix.
    - Keying SDK v2 servers needs a v2 preload: built 24 Dec.
  - **The Python servers on mcp 2.3.0** are keyed.
  - **server-memory 2.2.1** lost 0 of 80 concurrent writes.
  - **The FastMCP quickstart** does not run on mcp 2.x.
- **A test found by the local suites:** `test_cli`'s version test hard-coded "0.1.0". It was
  fixed in `45b684e`; CI runs 74 and 75 had failed on it, and run 76 passed.
- **A rejected push, at about 09:32 IST.** My push and the background evidence committer's
  push ran at the same moment from the same checkout. The committer's push carried both
  commits: origin was level (`0 0`), with no divergence, no force and no rebase.

### S7 result (Wed 2026-12-02, 09:01 to about 11:45 IST): Phase 2's last session

- **First: S6 v2's runs 31–54**, 09:01–09:21 IST, in the fixed order, with nothing else
  running.
  - **v2 is complete: the safety gate passed in all 27 StateGuard runs.**
  - Claims met in the same 6 cells at q = 1% (`benchmarks/evidence/validation/S6/v2/RESULTS.md`,
    `77f7edf`).
- **CI runs 80–82 were red on every platform** (7 tests). The stop-time answers answered on the
  server's behalf in shadow mode, and answered a request a reconciliation owned.
  - Fixed in `70b4ecd`. The seven tests pass.
- **S7.1** (`8079e11`): the GitHub refresh, and MCP clients and frameworks: 62 reviewed, 31
  kept.
  - Hacker News through the public Algolia API (robots.txt allows it): 49 reviewed, 1 kept.
  - Reddit and Indie Hackers refuse this collector (robots.txt) and are logged "not
    accessible".
  - The corpus holds 95 records. Report counts, not rates.
- **S7.2** (`8c64dac`): `research/pfi/ANALYSIS.md`, with the patterns, the capability map, the
  test-suite gaps and the prioritised gap list.
- **S7.3** (`b20c27b`): R1–R3 reproduced raw against StateGuard
  (`benchmarks/evidence/s7/REPRO`).
  - **R3 exposed a StateGuard defect**, fixed: a malformed tools/call is now answered
    `-32602`, "not sent". The shadow path's crash on non-object `params` is fixed too, with
    tests.
  - Capabilities were updated from the reproductions.
- **S7.4, the final regression:**
  - **B10** (HTTP, B9's 8 parts on `b20c27b`): identical to B9 cell for cell, baselines
    included. 0 unsafe in every StateGuard arm (`benchmarks/evidence/realhttp/B10/RESULTS.md`).
  - **S13** (stdio, S12's 10 parts): identical to S12 cell for cell, with 0 unsafe
    (`benchmarks/evidence/realstdio/S13/RESULTS.md`).
  - **P6** (overhead): within P5's figures (`benchmarks/evidence/realhttp/P6/RESULTS.md`).
    - HTTP: at most 0.046 s per session on average.
    - stdio: the unkeyed relay under 1 ms per call; keyed writes about 4–5 ms.
  - **The first suite run failed one test each on Python 3.11 and 3.12** (two suites side by
    side). This was a test-rig port race, not a StateGuard defect.
    - Another suite's process could take a rig's chosen port, and the rig then talked to it.
      Reproduced deterministically.
    - Fixed in `5be0a93` (test-only: `tests/examples/listeners.py`, which checks with `lsof`
      that the rig's own process is the listener).
  - **Re-run on `5be0a93`:** Python 3.11.18, 3.12.3, 3.13.18 and 3.14.6, 6,799 passed /
    0 failed / 0 skipped each; isolation 12 passed.
  - TypeScript `tsc` clean and 74/74. ruff, format and mypy (both configurations) clean.
  - **CI:** run 83 (`b20c27b`) green on all 11 jobs. Run 84 (`5be0a93`) green on all 11 jobs,
    macOS included (its `lsof` check ran there). The session's last commit runs CI too: check
    its result first.
- **S7.5:** `docs/runtime/PHASE2_COMPLETION_REPORT.md`, with Track A and Track B kept apart,
  each §9 criterion judged, and the prioritised engineering-gap list.

### S6 result (Mon 2026-11-30, 10:56 IST onwards; moved here by the founder): v1 done; v2 runs 1–30 done, 31–54 on Wednesday

- **S6.0** (`edbf5e9`): PHASE2_PLAN.md §6 committed unchanged as
  `benchmarks/evidence/validation/S6/PLAN.md`, before any trial.
- **S6.1** (`89c8479`): the harness, `benchmarks/runtime/s6/`.
  - Per-attempt random faults: probability q, the class uniform; the seed is the run index.
  - Crash points that fire repeatedly: `STATEGUARD_FAULT=directed`, TEST-ONLY, in the
    injector, the preload and both cooperating servers.
  - Mixed read/write sessions, and the frozen configuration.
  - A batch that runs from a clean worktree and stops at a run boundary.
  - Before any run, a harness check found that the HTTP client gave up on every waiting call
    in milliseconds while a crashed server restarted. It was fixed (`--reconnect`) for raw
    and StateGuard alike.
- **S6.2, protocol version 1:** all 54 runs, 11:21–12:26 IST, 0 harness errors
  (`benchmarks/evidence/validation/S6/RESULTS.md`).
  - **Claims met (§6.6) in 6 cells, all at q = 1%:** W1 sqlite, W1 memory, W2 tsnotes,
    W1-coop coop and tscoop, and W2-coop tscoop.
  - Not met in the other 21 StateGuard cells.
  - **The safety gate FAILED in runs 23 (W1 filesystem) and 25 (W2 notes), both at q = 20%.**
    - **Run 25** was an HTTP relay defect: "not sent" after an attempt that may have run. It
      is fixed and tested (`44b9e54`).
    - **Run 23:** in a reproduction, the S6 stdio test client lost an UNKNOWN answer the relay
      had sent. The client is fixed (`154bec3`), and the relay hardened. This is shown for
      the reproduction only.
  - **The prediction failed for the cooperating workloads at q = 5% and 20%.** Most of the
    residual is UNKNOWN. Two sources beyond crash windows:
    - the stdio restart budget (`--restart 2`);
    - HTTP resends that give up within 0.2–0.45 s while a crashed server takes 1.5–2 s to
      restart.
- **S6.2, protocol version 2** (`02e5d30`, committed before any v2 run): §6 unchanged, on the
  fixed code (`154bec3`), all 54 runs re-run (`benchmarks/evidence/validation/S6/v2/`).
  - **Runs 1–30 done** (12:55–13:51 IST), then the cutoff stopped the batch at a run boundary before run 31. Runs 31–54 are not run yet: Wednesday, first. v2 runs 1-30 done (15 StateGuard runs): StateGuard safety violations 0, including runs 23 and 25, whose gate failed in v1.
- **S6.3:** `s6.py analyze` for each version (Wilson, session bootstrap 10,000 with seed
  20261202, safety, UNKNOWN, p50/p95). v2's RESULTS follow once its runs are complete.
- **Not done:** S6.3 for v2 (its runs are not complete).

### S5 starting checklist (Fri 2026-11-27, 09:00 IST)

1. **Check the environment.**
   - Run `TZ=Asia/Kolkata date`; check git is `0 0` with origin.
   - Check the toolchain. On 2026-11-25 these were present:
     - `.venv`, `/tmp/mcp1`, `/tmp/venv311`, `/tmp/venv312`, `/tmp/venv314b`;
     - `/tmp/sgpy` (the git and fetch servers), `/tmp/sgtime` (`mcp-server-time` 2026.10.10);
     - node v22.23.4;
     - `/opt/sg-servers/{everything,filesystem,memory,seqthink}`;
     - `adapters/typescript/node_modules`.
   - A new container needs them reinstalled, at the pinned versions in
     `benchmarks/evidence/compat/M1/PLAN.md`.
2. **CI:** confirm the last run on PR #19 is green, including `netem.yml` if the HTTP relay
   changed. Re-run once only if a job died before any test body ran.
3. **Do S5 per `PHASE2_PLAN.md`:**
   - S5.1 `stateguard trial`;
   - S5.2 onboarding snippets and `doctor`, with the clean-machine timing;
   - S5.3 release candidates, **not published**;
   - S5.4 reproducible benchmark materials and the **frozen recommended configuration**;
   - S5.5 the Track B workflow and the first GitHub pass.
   - Fallback, in order: `doctor`; then Track B limited to GitHub.
   - Never cut: S5.1, the frozen configuration, no publishing, the Track B schema and the first
     GitHub pass.
4. **For the frozen configuration (S5.4), note:**
   - `--serialize-tools` is opt-in, per server: name a server's tools in it only if the server
     is known to lose concurrent writes, as server-memory does (SER1).
   - `STATEGUARD_RECOVERY_CHECK` is operator code, so it is not part of a default
     configuration.
   - The HTTP relay's event-stream drain is always on.
5. **Track B:** public information only, no contact, never used for rates (PHASE2_PLAN §10–11).

### S6 starting checklist (written for Wed 2026-12-02; S6 ran on Mon 2026-11-30 instead)

1. **Check the environment.**
   - Run `TZ=Asia/Kolkata date`; check git is `0 0` with origin.
   - Check the toolchain, as in the S5 checklist. A new container can be rebuilt with
     `SG_PREFIX=... scripts/reproduce.sh setup`, then `eval "$(scripts/reproduce.sh env)"`.
2. **CI:** confirm the last run on PR #19 is green.
3. **S6.0 first:** commit PHASE2_PLAN.md §6 **unchanged** as the S6 batch's `PLAN.md`, before any
   trial, filling in only the commit hashes and server versions.
4. **The configuration under test** is exactly `docs/runtime/RECOMMENDED_CONFIG.md`, frozen at
   `51f07a5`:
   - memory serialised;
   - stdio `--call-deadline 2`;
   - HTTP `--call-deadline 2`, keyed by the injector and the preload;
   - the cooperating servers keyed natively.
   Raw follows each StateGuard run.
5. **S6.1:**
   - the harness reuses the R1/R2 drivers, with independent per-attempt faults, seeds equal to
     the run index, and the §6 fault classes drawn uniformly;
   - it adds W1-coop and W2-coop on the Python and TypeScript cooperating servers (`coop`,
     `tscoop`, `coopnotes`).
6. **S6.2:** runs in §6's order (q = 5%, then 20%, then 1%; W1, W2, W1-coop, W2-coop), about
   2–2.5 h of compute in the background.
7. **The observed-mix run:** S2's captures held fewer than 30 observed faults, so it is not run
   (§6.4).
8. **Never** let Track B (`research/pfi/`) touch the fault mix or the claim rule.

### Wednesday 2026-12-02 starting checklist (S6 v2's remaining runs, then S7)

1. **Check the environment:**
   - run `TZ=Asia/Kolkata date`;
   - check git is `0 0` with origin;
   - check the toolchain, as in the S5 checklist;
   - check CI on PR #19, including `154bec3`'s run.
2. **S6 v2 first** (the S7 task's prompt says so):
   - Find the runs with no `v2/rows/NN_*.jsonl`. A `*.jsonl.partial` is an interrupted run:
     keep it, labelled, and re-run that run in full.
   - Continue with `S6_EVIDENCE=$PWD/benchmarks/evidence/validation/S6/v2 .venv/bin/python
     benchmarks/runtime/s6/s6.py batch 154bec3 --cutoff <ISO> --from <first missing>`, in the
     background. The batch skips finished runs.
   - While it runs, do only S7.1 and S7.2, which are light work.
   - Then run `S6_EVIDENCE=.../v2 s6.py analyze`, write `v2/RESULTS.md` (v1 alongside), and
     compare the prediction.
   - Runs still unfinished at 12:30 IST are stopped at a run boundary and reported "not run".
3. **Then S7**, per its prompt. S7.4 and S7.5 are never cut. Track B never touches S6.

## Handoff (end of S7 and of Phase 2, Wed 2026-12-02 about 11:45 IST)

- **Phase 2 is complete.** S7 was its last scheduled session. The report is
  `docs/runtime/PHASE2_COMPLETION_REPORT.md`, with Track A and Track B kept apart and each §9
  criterion judged.
- **Done today:**
  - S6 v2 runs 31–54 and v2's results (`77f7edf`): the safety gate passed in all 27
    StateGuard runs.
  - The CI fix for runs 80–82 (`70b4ecd`).
  - S7.1–S7.3 (`8079e11`, `8c64dac`, `b20c27b`). R3 found a relay defect, which was fixed.
  - S7.4: B10, S13 and P6, the rig fix (`5be0a93`), the suites, TypeScript and lint.
  - S7.5: the report.
- **Safety:**
  - 0 safety violations in every StateGuard configuration today: S6 v2's 27 runs, B10, S13
    and the reproductions.
  - The `['a', 'a']` seen in the first 3.12 suite run was traffic from the other suite's rig
    (the port race above), not a duplicate made by the relay.
- **Deferred, unfinished or out of scope:**
  - See the report's section 9: deferral items 9 and 10 were not done, and item 3 only
    partly.
  - The engineering gaps are prioritised in `research/pfi/ANALYSIS.md`.
- **Not done, by the approvals:**
  - PR #19 stays a draft and unmerged (A2).
  - Nothing is published (A5).
  - No outside contact (A6 withdrawn).
- **No production claim:** every Track A figure is synthetic. A later field-validation phase
  is needed for any production claim.
- **Blockers:** none.
- **Exact next action:** wait for the founder's instructions. No later phase is started
  without them.

## Handoff (end of S6, Mon 2026-11-30 about 13:55 IST)

- **The schedule changed (founder, 2026-11-30):** S6 ran today, and S7 moved to Wed
  2026-12-02. See the Phase 2 schedule table.
- **Done:**
  - S6.0 (`edbf5e9`);
  - S6.1 (`89c8479`);
  - S6.2 protocol v1, all 54 runs (rows `b822dda`…; results `ffd8d2b`, `5ae9186`);
  - the analysis of v1 (S6.3 for v1).
  See "S6 result".
- **Safety:**
  - **The gate FAILED in v1 runs 23 and 25 (q = 20%).**
    - Run 25: an HTTP relay defect, fixed (`44b9e54`).
    - Run 23: the S6 stdio test client lost answers. The client is fixed (`154bec3`), and
      the relay hardened (`44b9e54`, `154bec3`).
  - Protocol v2 (`02e5d30`) re-runs all 54 runs on the fixed code.
- **Unfinished:** S6 v2 runs 31–54, and v2's analysis and RESULTS.md.
- **CI:**
  - **Run 79** (`89c8479`): 9 of 11 jobs passed. Ubuntu 3.14 and macOS 3.13 failed in
    `test_a_tool_outside_the_lane_is_not_held`, a race in the test itself. It is fixed in
    `60f526e`.
  - **Run 80** (`154bec3`) and the run on `60f526e`: in progress at the close; check them first on Wednesday.
- **Local tests:**
  - Not run today: the four full suites. They would have competed with the v2 runs for this
    4-CPU machine.
  - Run on the changed code:
    - every stdio relay test file;
    - `test_http_proxy.py`;
    - the directed-fault and stop-answers tests;
    - TypeScript 74/74;
    - ruff, format and mypy (both configurations) clean.
  - The suites are S7.4's final regression.
- **Blockers:** none.
- **Exact next action:** Wed 2026-12-02, 09:00 IST, follow "Wednesday 2026-12-02 starting
  checklist":
  1. S6 v2's remaining runs, in the background;
  2. meanwhile S7.1 and S7.2;
  3. then v2's analysis and results;
  4. then S7.3–S7.5, with S7.4 and S7.5 never cut.

## Handoff (end of S5, Fri 2026-11-27 about 10:59 IST)

S3 and S4 stopped before writing a handoff; their results and S5's close of them are in
"S3 result" and "S4 result" above.

- **Done:** S4's close, then S5.1–S5.5 with every never-cut item, then deferral-list item 2
  (M2). See "S5 result".
  - **Code:**
    - `b4dae2b`: S4's CI fixes;
    - `c504e38`: `stateguard trial`;
    - `0c05179`: Track B's tools;
    - `d2801cd`: RC packaging;
    - `d49df75`: `stateguard doctor`;
    - `45b684e`: the version test;
    - `e76475c`: `--keys auto` runs SDK v2 Node servers unkeyed.
  - **Configuration and documentation:**
    - `51f07a5`: the frozen configuration;
    - `609bfa5` and `1969535`: reproduction;
    - `3e5749b`: CHANGELOG;
    - `4d2a536`: Track B queries for Hacker News, Reddit and Indie Hackers.
  - **Evidence:** B9, S12, T1, O1, REPRO-20261127, M2, and the first GitHub pass of Track B.
- **Unfinished on the S5 agenda:** nothing.
- **Found, and left for later:**
  - **Keying Node servers on the TypeScript SDK v2** (`@modelcontextprotocol/server`) needs a
    v2 preload. They now run unkeyed with the reason, which `doctor` shows. That is new work,
    so it was not started here. (Built 24 Dec.)
  - **The FastMCP quickstart** (`mcp.server.fastmcp`) does not run on mcp 2.x. This is the
    upstream rename to `MCPServer`, not a StateGuard defect (M2).
  - **Track B's other sources** (Hacker News, Reddit, Indie Hackers) are not accessible from
    this environment (see "S5 result"). The pass on them moves to S7.1 (fallback 2).
- **Blockers:** none for S6.
- **Tell the founder:**
  - **For S7.1 only, if the founder wants these sources:** allow `hn.algolia.com`,
    `news.ycombinator.com` and `www.indiehackers.com` in the cloud environment's network
    settings. This session is unattended, so it made no environment change.
    - Reddit also needs a route the fetch tool allows. Its Data API needs registered
      credentials (A7: none).
    - Without them, Track B stays GitHub-only, which PHASE2_PLAN.md section 10 allows.
  - One push was rejected at about 09:32 IST. Two pushes from this
  checkout raced: mine and my own background evidence committer's. Origin was level (`0 0`)
  and nothing diverged; no force-push or rebase was used.
- **Tests on the final code** (`30407e0`; its code is `e76475c`'s, and later commits change
  only docs, evidence and Track B data):
  - Python 3.11.18, 3.12.3, 3.13.18 and 3.14.6: 6,790 passed each, with 0 failed, 0 errors and
    0 skipped;
  - Track B's tests: 47 passed after the access-log change, and the corpus validates;
  - TypeScript: tsc clean, 74/74;
  - ruff, format and mypy (both configurations): clean.
- **Pushed:** everything; origin and local are level. **Uncommitted:** nothing.
  **Running:** nothing locally (suites, batches and the evidence committer are all stopped).
  The last commit's CI run is on GitHub.
- **Exact next action:** S6, Wed 2026-12-02, 09:00 IST: the S6 starting checklist above. Its
  configuration under test is `RECOMMENDED_CONFIG.md` as frozen at `51f07a5`.
  - `e76475c` changes `--keys auto` only for Node servers not on the TypeScript SDK 1.x.
    S6's servers are pinned to SDK 1.x, so the frozen configuration's behaviour on them is
    unchanged. Checked on the final code: the plan still keys `/opt/sg-servers/memory` and
    `filesystem` (SDK 1.32.2) with the preload.

## Handoff (end of S2, Fri 2026-11-20 about 10:20 IST)

- **Done:** S2.1–S2.4 (see "S2 result" above), and the root cause and fix of run 55's auth
  flake.
  - Commits: `ca30096`, `ddf8b9c`, `7edf71c`, `9de0a26`, C1 evidence, `b291562`, docs.
- **Unfinished:** nothing on the S2 agenda.
- **Blockers:** none.
- **Pushed:** everything; origin and local are level. **Uncommitted:** nothing.
  **Running:** nothing locally. CI's re-run of the macOS 3.13 job, and the last commit's run,
  are on GitHub.
- **Exact next action:** S3, Mon 2026-11-23, 09:00 IST: the S3 starting checklist above.

## Handoff (end of S1, Wed 2026-11-18 11:15 IST)

- **Done:** S1.1, S1.2 and S1.3, with every acceptance item (see "S1 result" above).
  - Code: `d486a58` (CI fixes), `0e606f3` (packaged relays, `--keys auto`), `85f5c97` (a CLI
    test that would hang), `def9cc6` (`--keys auto` requires `--retry auto`), `e6bdd18` (the
    end-to-end fixture's pip).
  - Evidence: B7 and S10, cell for cell against B5/B6 and S8/S9, all StateGuard cells equal.
- **Unfinished:** none of the S1 agenda. The agenda finished early. No earlier session has
  deferred items, so none were taken, and S2's agenda was not started.
- **Blockers:** none.
- **Pushed:** everything; origin and local are level. **Uncommitted:** nothing.
  **Running:** nothing (batches, suites and monitors all stopped).
- **Exact next action:** S2, Fri 2026-11-20, 09:00 IST: the S2 starting checklist above.

## Handoff (validation-strategy amendment, Tue 2026-11-17 04:18 IST; no engineering)

- **Changed:**
  - `PHASE2_PLAN.md` (recruitment removed; Track B in sections 10 and 11; S5, S6 and S7
    revised; completion criteria split into Track A and Track B);
  - this file;
  - the S5, S6 and S7 scheduled-task instructions (same IDs, same times).
- **Unchanged:** S1–S4, their instructions and tasks, every engineering deliverable, the
  safety gates, and the statistical protocol (one clarification added: public reports never
  weight the fault mix).
- **Exact next action:** S1, Wed 2026-11-18, 09:00 IST: the S1 starting checklist above.

## Handoff (Phase 2 setup, Tue 2026-11-17 02:25–02:40 IST; no engineering)

- **Done:**
  - the approved plan committed (`PHASE2_PLAN.md`, `eb8da57`);
  - draft PR #19 opened;
  - seven scheduled tasks configured and verified: the Phase 2 table above, with S1 repurposed
    from the Phase 1 Session 6 task.
- **Pushed:** everything; origin and local are level. **Uncommitted:** nothing.
  **Running:** nothing locally.
- **Exact next action:** S1, Wed 2026-11-18, 09:00 IST: the S1 starting checklist above.

## Handoff (end of Session 5, Sun 2026-11-15; Phase 1 complete)

- **Pushed:** everything up to the commit that adds this section; `origin` and the local branch
  are level. **Uncommitted:** nothing. **Running:** nothing.
- **Behaviour changes in Session 5:**
  - D16: keyed calls get 3 attempts;
  - D17: on stdio, a keyed resend with attempts left meets its own deadline.
  - Other defaults are unchanged.
- **Phase 1 is complete:** `docs/runtime/PHASE1_COMPLETION_REPORT.md`. Product code is final
  at `93addf9`; later commits are evidence and documentation.
- **Exact next action:** none in Phase 1. Wait for the founder's Phase 2 authorization (see
  Schedule, on the scheduled tasks that still fire).

## Handoff (end of the extra session, Sun 2026-11-15 early morning IST)

- **Pushed:** everything up to the commit that adds this section; `origin` and the local branch
  are level. **Uncommitted:** nothing. **Running:** nothing.
- **Behaviour change in the extra session:** D13, D14 and D15 (relay answers to non-conformant
  answers, and to an internal error after an unknown attempt). Defaults are unchanged.
- **Exact next action (Mon 2026-11-16, 09:00 IST):** check the environment, then queue item 2
  (the attempt budget for keyed calls, measured with R1's harness).

## Handoff (end of Session 4, Fri 2026-11-13)

- **Pushed:** everything up to the commit that adds this section; `origin` and the local branch
  are level. **Uncommitted:** nothing. **Running:** nothing.
- **Left in place (lost if the container is replaced):** the venvs `.venv`, `/tmp/mcp1`,
  `/tmp/venv311`, `/tmp/venv312` and `/tmp/venv314b` (3.14 from `/opt/uvpython`); TypeScript
  `node_modules`; `/opt/sg-servers/*`; and the `run_batch.py` worktrees
  `/tmp/sg-code-<sha12>`. Rebuild per "Environment" if they are gone.
- **Behaviour changes this session (defaults):**
  - HTTP `--call-deadline` is 30 s;
  - stdio `--deadline-scope` is `recoverable`, with `--answer-timeout` 300 s.
- **Results and reasoning:** `docs/runtime/PHASE1_ENGINEERING_RECORD.md` (Sessions 1–4).
- **Exact next action (Mon 2026-11-16, 09:00 IST):** check the environment, then queue item 1.

## Phase 1 queue (first not done or blocked; mark done here with its commit)

Done in Session 1 (2026-11-06); details are in `PHASE1_ENGINEERING_RECORD.md`:
- in-repo harnesses and evidence; B1 (HTTP baseline, `6181cc2`);
- the stale pooled connection fix with S1 (`8de3735`, `cbb396a`);
- the concurrency crash test (`8de3735`);
- the stdio baseline S2 (`24a975c`);
- the `-32603` retry where safe, with S3 (`a8ed63d`, `dcf0b0c`);
- defects D2, D3, D5 and D6, and the regression on Python 3.11, 3.13 and 3.14;
- S4, the stdio matrix in one batch (`37a54cb`): sg_keyed 24/132 per server, only the two crash
  windows, in doubt;
- D8, HTTP parity for `-32603` (`1852365`);
- queue item 3 concluded: the crash-window residual is a floor without server cooperation
  (record, "Queue item 3");
- B2, the HTTP matrix on `1852365` (`40bbf4a`): matches B1 cell for cell;
- P1, paired uncontended overhead (`5721c12`): HTTP relay +0.006 to +0.066 s per session;
  stdio relay +0.20 to +0.37 s including the relay process start;
- P2, event-stream answers (`5721c12`): one upstream connection per call confirmed; the
  network cost was not measurable with the delay proxy (record, "P2").

Done in Session 2 (2026-11-09):
- metrics and taxonomy final: `PHASE1_METRICS.md`, `benchmarks/runtime/phase1_table.py`
  (`7b3c4d2`);
- D1, schema drift, category A (`504f109`): every relay arm 0/60, raw 60/60;
- D9, incidence records for requests a relay never finished (`a00a269`), confirmed by I1:
  96/96 relay rows recorded;
- P3, per-call overhead of a running stdio relay (`e0a090a`): under 1 ms per call; a keyed
  write about 6–7 ms;
- D10, HTTP relay: a keyed call still running past its deadlines is waited for (`68b5594`);
  E1 (`18395e8`): the deadline arm failed 12/12 slow keyed calls before the fix, 0/12 after.
- after the founder's go-ahead to continue inside the window: the stdio half of D10 found
  to be stdio's documented deadline contract (record); E2 (TypeScript keyed server) and E3
  (slow declared read) both 0/12 with the deadline.

Done in Session 3 (2026-11-11, recovery engineering):
- D11, the crash window of an operator-declared idempotent tool (`c4de122`):
  `Recovery.rerun`, and `STATEGUARD_IDEMPOTENT_TOOLS` with an exclusive store, in the injector
  and the preload. S5 (`bc03223`): memory keyed residual 24/84 -> 0/84. Not exactly-once:
  correct only if the declaration is true.
- HTTP server-crash cells in the harness, and in doubt is no longer a false failure there
  (`9692d4d`). C1: no StateGuard arm duplicated or misreported; crash windows unresolved (the
  floor for a non-idempotent tool).
- D12, a backoff before a resend after a broken connection (`51f6fdf`). C1 on D12: keyed
  `after_record` 5/24 -> 0/24.
- B3, the HTTP matrix on `51f6fdf` (results in the record).

Done in Session 4 (2026-11-13, hardening):
- Decision 2, the HTTP default deadline of 30 s for recoverable requests, with slow successes
  recorded `answered` (`4c2256d`). E4 (`570d262`): a hung keyed write recovered at about 30 s,
  12/12; a 10 s write answered with no resend.
- Decision 1, the stdio deadline is when to try again: `--deadline-scope recoverable` by
  default, and `--answer-timeout` (`2d8a676`). S6 (`ba310ac`): the matrix unchanged; the old
  hard bound cost 12/12 slow unkeyed writes per server, the new default 0.
- The TypeScript store tests cover `Recovery.rerun`.
- Python 3.11, 3.12 and 3.14 suites: 6,589 passed each (`8469759`).
- S7, the stdio matrix on server-filesystem (`8469759`): StateGuard's residual as on sqlite
  and memory; the blind resend's unsafe outcome there is 48 false failures.
- B4, the deadline arms on the HTTP matrix after decision 2 (results in the record).
- Decided (scope): a key-bound recovery check for non-idempotent tools is tool-specific
  operator integration, outside Phase 1. Their crash windows stay a documented limitation.

Done in the extra session (Fri 2026-11-13 17:15–17:53, resumed Sat 11-14 20:22 IST):
- A1, adversarial cells J, H, C and B on stdio (`5363974`). D13: a non-conformant answer to a
  call that can be resent is resent (`87f43d4`). C sg_keyed 24/24 -> 0/24; every record agrees.
- A2, the same on HTTP (`69079ed` and on D14). D14: a non-conformant answer that cannot be resent
  is answered "unknown" (`fccee7c`). A2 had 12 false failures per server in arm sg; after D14, 0.
- The `--no-listing-refresh` risk measured (B) and stated in both relays' help.
- P2b blocked: this VM's kernel has no netem. The reuse optimisation is deferred to Phase 2
  (a limitation).
- P4, overhead on the final code (`16e26b9`): HTTP +0.009 to +0.058 s per session; stdio under
  1 ms per call, keyed writes about 4.5–5 ms.
- Python 3.11, 3.12 and 3.14 regression. Two test fixes: a race in the concurrency test, and
  a check that each rig process is the one listening on its port.
- B5 (`4ee41bb`) and S8 (`077c046`): the HTTP and stdio matrices on the final code. They match
  B3 and S4–S7 cell for cell. The Completion Report's evidence base.
- The harness port race (`8568fa3`): one naive fault-free row in B5. No other batch was hit.
- The evidence index and its generator (`607b69a`).
- R1, concurrency under repeated faults (`2a3810b`, `4d27df8`, `ddcd6e6`):
  - It found 5 false failures in sg_keyed. D15 (`4969b89`) answers an internal error after an
    unknown attempt "unknown".
  - On D15, sg_keyed is 18/240 per server, all unresolved, 0 unsafe.
  - notes (Python) and tsnotes (TypeScript) behave alike.

Done in Session 5 (held early, Sun 2026-11-15, on the founder's instruction):
- D16, keyed calls get 3 attempts (`4e859c1`). R1 on D16: sg_keyed 18/240 → 1/240 and
  4/240, 0 unsafe.
- R2, repeated faults on stdio with calls in flight (`d72755a`). 0 unsafe in StateGuard arms
  on sqlite, memory and filesystem. sg_keyed 9/96, 0/96 and 11/96, all unresolved: crash
  windows and calls with three faulted attempts.
- D17, found by R2's smoke run (`93addf9`): on stdio, a keyed resend with attempts left is
  tried again at its own deadline.
- B6 and S9, the matrices' keyed arms on the final code (`60ad165`): identical to B5 and S8,
  cell for cell. Slow keyed writes on stdio are 0/12 per server.
- P5, overhead on the final code (`8368dfa`): within P4's range.
- The final regression on Python 3.11–3.14 and TypeScript (session log).
- **Session 6's agenda, done early: `PHASE1_COMPLETION_REPORT.md`.** Phase 1 is complete;
  waiting for the founder's Phase 2 authorization.

The queue as it stood before Session 5 (done: items 1–3, and 5):
1. ~~B5 and S8~~ (done in the extra session).
2. **The attempt budget for keyed calls (D16 candidate):**
   - The facts: `DEFAULT_MAX_ATTEMPTS` is 2. R1's whole remaining sg_keyed residual is calls
     faulted on both attempts.
   - The work: raise it for keyed calls only. In the stdio relay, check
     `_consider_retry`'s deferred resend first: it assumes only a first attempt is deferred.
   - Measure with R1's harness as a new part. Then the full suite and the matrices'
     keyed cells.
3. **Adversarial validation, remaining:**
   - repeated faults on stdio (the shim faults once per file today);
   - Python and TypeScript side by side on the A1 cells (tsnotes is in A2 and R1; memory is
     in A1).
   - Fix what is found.
4. **Real capture for incidence** (owner-dependent; see the old queue item 3). Not done:
   Phase 2 priority 1 in the report.
5. Phase Completion Report (Session 6). Limitations to state:
   - the non-idempotent crash windows;
   - G and K outside the measured RFR;
   - schema repair trusts the server's listing (A2 finding);
   - P2b unmeasured (no netem);
   - no traffic-weighted RFR;
   - the attempt budget, if D16 is not done (R1: 7.5% unresolved under a fault on every 3rd
     request).

## Session log

One line per session, newest first:
`YYYY-MM-DD · task · result (tests: N passed / failures) · next`.

- 2026-12-02 · Phase 2 S7, its last session (09:01–about 11:45 IST) · S6 v2 runs 31–54 (safety gate passed in all 27 StateGuard runs; claims met in the same 6 cells at q 1%; `77f7edf`); CI runs 80–82 fixed (`70b4ecd`); S7.1 Track B refresh (95 records; counts, not rates; Reddit and Indie Hackers refused by robots.txt); S7.2 `research/pfi/ANALYSIS.md`; S7.3 R1–R3 reproduced, and R3 exposed a relay defect, fixed (`b20c27b`); S7.4 B10 = B9 and S13 = S12 cell for cell, 0 unsafe; P6 within P5; a test-rig port race found and fixed (`5be0a93`, test-only); S7.5 `PHASE2_COMPLETION_REPORT.md` · pushed, level with origin (tests: Python 3.11.18 / 3.12.3 / 3.13.18 / 3.14.6 each 6799 passed / 0 failed / 0 skipped; TypeScript tsc clean, 74/74; ruff, format, mypy clean; CI runs 83 and 84 green) · wait for the founder; no later phase without instructions
- 2026-11-30 · Phase 2 S6 (moved to today by the founder; 10:56–about 13:55 IST) · schedule changed (S6 today, S7 Wed 2 Dec; S6 task disabled, S7 task moved); S6.0 plan committed (`edbf5e9`); S6.1 harness with repeatable directed crash points (`89c8479`); v1: all 54 runs, claims met in 6 cells at q 1%, safety gate FAILED in runs 23 and 25 (q 20%); HTTP 'not sent' defect fixed (`44b9e54`), stdio test-client answer loss fixed and relay hardened (`154bec3`); protocol v2 committed (`02e5d30`) and runs 1–30 done (v2 runs 1-30 done (15 StateGuard runs): StateGuard safety violations 0) · pushed, level with origin (tests: affected relay test files pass; TypeScript 74/74; ruff, format, mypy clean; full suites not run, to keep the machine free for the runs; CI run 79: 9/11, a test race, fixed `60f526e`) · Wed 2 Dec 09:00 IST: S6 v2 remainder, then S7
- 2026-11-27 · Phase 2 S5 (09:01–about 10:59 IST) · S4 closed (CI runs 67–71 fixed in `b4dae2b`, run 72 green; B9 and S12 equal to B7 and S10 on S4's final code); S5.1 `stateguard trial` (T1 as predicted, 0 unsafe); S5.2 `doctor`, snippets, O1 10–11 s to the first protected call; S5.3 RCs 0.2.0rc1 / 0.2.0-rc.1 built and verified, not published; S5.4 frozen configuration (`51f07a5`) and B7 `crash_notes` reproduced cell for cell from a clean clone; S5.5 Track B tools and the first GitHub pass (report counts, not rates: 93 reviewed, 63 kept, 30 rejected); M2 (deferral item 2): 0 unsafe, SDK v2 Node servers did not start under `--keys auto`, fixed (`e76475c`: unkeyed); Track B queries for HN, Reddit and Indie Hackers documented, all three not accessible from this environment (logged, not worked around); CI runs 72, 73, 76, 77 green · pushed, level with origin; one push rejected at 09:32 by a race with my own committer, no divergence (tests: Python 3.11.18 / 3.12.3 / 3.13.18 / 3.14.6 each 6790 passed / 0 failed / 0 skipped; TypeScript tsc clean, 74/74; ruff, format, mypy clean) · S6 Wed 2 Dec 09:00 IST
- 2026-11-25 · Phase 2 S4 (09:01–about 10:31 IST, interrupted) · S3's never-cut items first (CW1, contract §4.5); S4.1 schema-repair safety (SL1 0/12 on 4 servers); S4.2 M1 (10 servers, 0 unsafe); S4.3 `--serialize-tools` (SER1 0/160 lost, against 149/160); S4.4 event-stream drain (NR1 40 → 0 new connections); S3.2 and S3.3 (CW2 0/36); B8 and S11 equal to B7 and S10 · pushed, level with origin; stopped during B9 before the suites, handoff and report, which S5 did (tests: full suites not run; run in S5) · S5 Fri 27 Nov 09:00 IST
- 2026-11-23 · Phase 2 S3 (09:00–about 09:10 IST, interrupted, cause not recorded) · S3.1 the Python cooperating notes server (`a9d1c7a`); CW1's plan and drivers (`6b0de13`) · pushed, level with origin; no handoff written; finished in S4 (tests: none recorded) · S4 Wed 25 Nov 09:00 IST
- 2026-11-20 · Phase 2 S2 (09:01–about 10:20 IST) · run 55 auth flake root-caused and fixed (deadline-thread race, reproduced); `stateguard capture stdio|http` and `stateguard report` (masked bundle, allowlisted invocations, rebuilt from the bundle alone); denominator checks; key-store duplicate detection (verified on a deliberate duplicate); HTTP relay `--record` (shadow only); C1: 1,200 calls on 3 real servers, scripted workloads, shadow and auto paired, every check holding, 0 failed and 0 UNKNOWN, 23 designed resends of tool errors on declared reads · pushed, level with origin (tests: Python 3.11.18 / 3.12.3 / 3.13.18 / 3.14.6 each 6677 passed / 0 failed / 0 skipped; TypeScript tsc clean, 74/74; ruff, format, mypy clean; CI 10/11 on `b291562` plus a runner action-download failure re-run) · S3 Mon 23 Nov 09:00 IST
- 2026-11-18 · Phase 2 S1 (09:02–11:15 IST) · relays packaged (`stateguard relay stdio|http`); `--keys auto` (injector for Python, preload for Node, unkeyed with a reason otherwise); end-to-end from the wheel (keyed write, after_record crash replayed once); B7 (HTTP) and S10 (stdio) equal to B5/B6 and S8/S9 in every StateGuard cell; sg_keys_auto equal to sg_keyed on 3 servers; CI green on `def9cc6` (S1.3: 3 failures fixed; 1 hanging test fixed) · pushed, level with origin (tests: Python 3.11.18 / 3.12.3 / 3.13.18 / 3.14.6 each 6662 passed / 0 failed / 0 skipped; TypeScript tsc clean, 74/74; ruff, format, mypy clean) · S2 Fri 20 Nov 09:00 IST
- 2026-11-17 · Validation-strategy amendment (founder; 04:18 IST, no engineering) · recruitment removed; Track B (public failure intelligence) added; S5–S7 instructions updated, same IDs and times; S1–S4 unchanged · pushed, level with origin (tests: none run) · S1 Wed 18 Nov 09:00 IST
- 2026-11-17 · Phase 2 setup on the founder's final authorisation (02:25–02:40 IST, no engineering) · PHASE2_PLAN.md committed; draft PR #19 opened (CI: lint, isolation, mypy passed; Ubuntu 3.11–3.13 test jobs failed fast, not investigated; macOS running); S1 task repurposed, S2–S7 created, all verified · pushed, level with origin (tests: none run) · S1 Wed 18 Nov 09:00 IST
- 2026-11-16 · Session 5's scheduled task (`trig_01JK1QRZxsKzfao7RfLfLDVA`, delivered 09:01 IST) · Phase 1 complete (2026-11-15); awaiting the founder's Phase 2 authorization. No founder instruction since the report, so no engineering (mandate §10) · pushed, level with origin (tests: none run) · wait for the founder
- 2026-11-15 · Session 5, held early on the founder's instruction (04:15–06:00 IST), then Session 6's agenda · D16 keyed attempt budget 3 (R1: sg_keyed 18/240 → 1/240 and 4/240); R2 repeated faults on stdio, 0 unsafe; D17 keyed resend meets its own deadline (stdio); B6 and S9 identical to B5 and S8 cell for cell; P5 overhead within P4's range; PHASE1_COMPLETION_REPORT.md written, Phase 1 complete · pushed, level with origin (tests: Python 3.11.18 / 3.12.3 / 3.13.18 / 3.14.6 each 6629 passed / 0 failed / 0 skipped; TypeScript tsc clean, 74/74; ruff, format, mypy clean) · wait for the founder's Phase 2 authorization
- 2026-11-14/15 · Extra session (Fri 17:15–17:53; Sat 20:22–22:40; Sun 01:22–about 02:10 IST,
  after two interruptions) · A1 and A2 adversarial cells, with D13 and D14; P4 overhead; B5 and
  S8 on the final code; the harness port race; R1, concurrency under repeated faults, which
  found D15 (5 false failures in sg_keyed, then 0; sg_keyed 18/240 per server, all unresolved)
  · pushed, level with origin (tests: Python 3.13 full suite on D15, 6618 passed / 0 failed /
  0 skipped; earlier in the session, 3.11, 3.12 and 3.14 suites after the two test fixes;
  TypeScript 74/74, unchanged since; ruff, format, mypy clean) · Session 5: queue item 2,
  the keyed attempt budget
- 2026-11-13 · Session 4 (09:00–10:35 IST, hardening) · decision 2: HTTP default deadline 30 s (E4: hung keyed write 12/12 recovered at ~30 s); decision 1: stdio deadline is when to try again (S6: matrix unchanged, old bound cost 12/12 slow writes per server); S7 server-filesystem (sg_keyed 24/132, 0 unsafe); B4 deadline arms = B3 · pushed, level with origin (tests: Python 3.11/3.12/3.13/3.14 6589 passed each, 0 failed / 0 skipped; TypeScript 74/74; ruff, format, mypy clean) · Session 5: queue item 1 (adversarial cells B/H/J/C)
- 2026-11-11 · Session 3 (09:00–10:15 IST, recovery engineering) · D11 declared-idempotent crash windows recover (S5: memory 24/84 -> 0/84, not exactly-once); HTTP crash cells (C1: 0 unsafe); D12 resend backoff (C1 keyed after_record 5/24 -> 0/24); B3 = B2 cell for cell, every relay row recorded · pushed, level with origin (tests: Python 3.13, 6585 passed / 0 failed / 0 skipped; TypeScript 74/74; ruff, format, mypy clean) · Session 4: founder items 1-2, then queue item 3 (hardening)
- 2026-11-09 · Session 2, continued with the founder's go-ahead (11:32–11:52 IST) · stdio half of D10 found to be stdio's documented deadline contract (change discarded, decision queued for the founder); E2 (TypeScript keyed, write/slow) and E3 (read/slow) 0/12 with the deadline · pushed, level with origin (tests: Python 3.13, 6575 passed / 0 failed / 0 skipped; TypeScript 73/73; ruff, format, mypy clean) · founder: items 1 and 2; else P2b
- 2026-11-09 · Session 2 (09:00–09:50 IST) · metrics and taxonomy final (PHASE1_METRICS.md, phase1_table.py); D1 drift 0/60 per relay arm; D9 incidence records for unfinished requests (I1: 96/96 recorded); P3 per-call stdio overhead <1 ms (keyed write 6–7 ms); D10 HTTP keyed call still running is waited for (E1: 12/12 → 0/12 induced) · pushed, level with origin (tests: Python 3.13, 6575 passed / 0 failed / 0 skipped; ruff, format, mypy clean) · Session 3: queue item 1, the stdio half of D10
- 2026-11-06 · Session 1 (09:00–12:30 IST) · B1, S1–S4, B2, P1, P2; D1–D8 fixed (stale pool, `-32603` retry where safe in both relays, executor-scope order, CI pin, harness); head pushed and level with origin (tests: Python 3.13, 6567 passed / 0 failed / 0 skipped; ruff, format, mypy clean) · Session 2: queue item 1, incidence records for requests open when a relay stops
- 2026-11-05 · (before the schedule; stopped by the founder) harness, CI pin, B1 plan · pushed 237a332, 4017672; B1 killed at 70/960 rows (tests: 6337 passed / 1 known sandbox failure, 16 skipped before the pin) · B1, then stale pool

2026-11-05 · Phase 1 queue 1 (harness, CI pin, B1 started) · stopped by the founder before schedule; 237a332 pushed, 4017672 local, B1 partial 70/960 uncommitted (tests: 6337 passed / 1 known sandbox failure) · resume 2026-11-09 09:00 IST per the STOPPED section
