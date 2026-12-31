# Backfill calendar

Three posts a week (Mon, Wed, Fri at 20:30 IST), scheduled in Buffer by the Sunday weekly run
(RUNBOOK "Every weekly run"). Backfill: one post per week of engineering history (ISO weeks, Mon–Sun,
branch `claude/serene-bohr-o28snr`), in order, in Style v2 with captions in the Caption voice. Commit
counts are `git log` on that branch by author date, merges included. Weeks that finish during the
backfill (W50 7–13 Dec, W51, W52 …) are appended in order.

After the backfill (from Mon 4 Jan): Mon and Wed are explainers (the problem, how StateGuard
works, what it does NOT do, how to try it), Fri is a recap of the week's real progress. A quiet week is
said honestly, never padded.

Public framing: posts 1–9 are "The StateGuard build story, part N" (RUNBOOK "Caption voice"). Week and
date wording stays internal to this file.

The sections below the table are the outlines written for Style v1 (5 slides). Their sources stay valid;
each post is rebuilt in Style v2 (3 slides) in a new `posts/<due-date>-v2-<slug>/` dir.

Status key: scheduled (in Buffer) · ready (Style v2 rendered, caption written) · v1 draft (redo in
Style v2) · planned (outline only) · published.

| # | Slot (20:30 IST) | Period (ISO week, commits) | Headline | Status |
|---|---|---|---|---|
| 1 | Mon 14 Dec | 5–11 Oct (W41, 54) | Build story part 1: no guesswork, fix it or flag it | published `6b1f3dd3409ff95798a1b8ca` (`posts/2026-12-16-v2-no-guesswork/`) |
| 2 | Wed 16 Dec | 12–18 Oct (W42, 16) | Build story part 2: an unknown outcome is never re-sent | published `6b1f3debcc218f1d97da1ddc` (`posts/2026-12-18-v2-never-resent/`) |
| 3 | Fri 18 Dec | 19 Oct – 1 Nov (W43–44, 0) | Build story part 3: the contract for safe retries | published `6b1fed190a021c62ff80e4c5` (`posts/2026-12-18-v2-retry-contract/`) |
| 4 | 2026-12-25 | 2–8 Nov (W45, 41) | Build story part 4: Keys with no code change, and the HTTP relay | published `6b2dbe383b7750b7ea5a0509` (`posts/build-story-4/`) |
| 5 | 2026-12-26 | 9–15 Nov (W46, 99) | Build story part 5: Slow is not failed | published `6b2dbe3b1444d0e1aa1737fc` (`posts/build-story-5/`) |
| 6 | 2026-12-27 | 16–22 Nov (W47, 39) | Build story part 6: One command | published `6b2dbe3db153ef714df70504` (`posts/build-story-6/`) |
| 7 | 2026-12-30 | 23–29 Nov (W48, 87) | Build story part 7: Ten public servers | published `6b2dbe3e1444d0e1aa173800` (`posts/build-story-7/`) |
| – | 2026-12-31, 16:00 | – | Film: what StateGuard does, in 41 seconds (Reel) | published `6b358051066df54c82bcce00` (`posts/2026-12-31-film/`) |
| 8 | 2027-01-01 | 30 Nov – 6 Dec (W49, 141) | Build story part 8: Rules first, then the test | scheduled `6b2dbe406a8dfd2bf7923069` (`posts/build-story-8/`) |
| 9 | 2027-01-04 | 14–20 Dec | Build story part 9: Install it, then break it; closes the series | scheduled `6b32bbfabea3262700fe9ca3` (`posts/build-story-9/`) |
| 10 | 2027-01-06 | – | Notes: what a timeout does not tell an agent | scheduled `6b32c69a308dc3a0c643be6d` (`posts/2027-01-06-notes-timeout/`) |
| 11 | 2027-01-06 | – | Notes: what StateGuard does today, and where it is going | ready, waits for the founder's word; would take the 6 January slot, and post 10 would move to Mon 11 January (`posts/2027-01-06-notes-one-layer/`) |
| 12 | 2027-01-08 | – | Progress update | planned |
| 13 | 2027-01-13 | – | Notes: how a slightly wrong call is repaired, and when it is not | planned |
| 14 | 2027-01-18 | – | Notes: what an agent can do after a server crash | planned |
| 15 | 2027-01-20 | – | Notes: when a tool rewrites its instructions | planned |
| 16 | 2027-01-25 | – | Notes: how a tool can say whether it is safe to call twice | planned |

---

## 1 · Mon 14 Dec · week of 5 October · `posts/2026-12-11-opposite-renames/`
Slides: cover · code (a repair with its evidence) · bullets (opposite-name renames) · number 0/152 ·
bullets (the relay: fail open, declared effects, retry only declared-safe, result integrity, $ref bound).
Sources: `655de5d`, `d42e1e5`, `2bebd39`, `dc67d52`, `384fe2a`, `ad6f041`, `88a5afa`, `b221a53`,
`e2b1ae6`; docs/runtime/TASKMAP.md M1, M2; README "Tool-call repair". Full table in POST.md.

## 2 · Wed 16 Dec · week of 12 October · `posts/2026-12-14-unknown-is-never-resent/`
Slides: cover · diagram (lost answer → outcome unknown → no resend; later rule for reads/keyed writes) ·
bullets (what is still retried; auth never) · bullets (first real capture on the git reference server,
tools/list-before-initialize bug, fix) · code (number masking).
Sources: `669e5d6`, `a253fe9`, `00b0581`, `76208b3`, `0aaa3ec`; TASKMAP "Capture 1a findings";
AUTONOMOUS_RIFR_ENGINEERING.md §4; README. Also in the week, not used: `ec339ab` second ecosystem testbed.

## 3 · Fri 18 Dec · 19 Oct – 1 Nov · `posts/2026-12-16-idempotency-contract/`
Slides: cover (0 commits; written 25–26 Oct, committed 2 Nov) · bullets (the wall) · code (wire contract
in _meta) · table (outcomes) · bullets (built, and limits).
Sources: docs/runtime/AUTONOMOUS_RIFR_ENGINEERING.md (2026-10-25), SERVER_IDEMPOTENCY_CONTRACT.md
(2026-10-25), TYPESCRIPT_IDEMPOTENCY_ADAPTER.md (2026-10-26), first committed in `8518d03` (2026-11-02);
README "What it does not do". Do not use the doc's RIFR/upper-bound percentages (sub-1% rule).

## 4 · Mon 21 Dec · week of 2 November · `posts/2026-12-18-keys-and-http/` (ready; sources in POST.md)
Story: the contract lands in git; `--keys`-style key injection for Python servers; a Streamable HTTP relay
with call deadlines and per-invocation records; Phase 1 starts (5 Nov); the stale pooled connection race
found and fixed (S1); retrying a server's internal error (-32603) only where repeating is safe.
Candidate slides: cover · diagram (relay injects key → keyed server replays) · bullets (HTTP relay) ·
bullets (stale pooled connection: what broke, the fix) · number only if taken from an evidence record.
Sources: `8518d03`, `6a61f11`, `4d2986e`, `7b88576`, `5f2ebcb`, `ccfa201`, `cbb396a`, `8de3735`,
`a8ed63d`, `dcf0b0c`, `1852365`; docs/runtime/KEY_INJECTION_AND_HTTP_RELAY.md (2026-11-04);
PHASE1_ENGINEERING_RECORD.md.

## 5 · Wed 23 Dec · week of 9 November · `posts/2026-12-21-deadlines-phase1/` (ready; sources in POST.md)
Story: deadlines done right (a keyed call still running past its deadline is waited for; E1 evidence
12/12 slow keyed successes turned into errors before D10, 0/12 after); the HTTP relay's 30 s default
deadline; non-conformant answers (duplicate, garbage, truncated) resent only where safe, else unknown
(D13/D14); overhead: a running stdio relay adds under 1 ms per call; Phase 1 complete on 15 Nov.
Number candidates (with boundary): E1 12/12 → 0/12 is a before/after on one injected cell; present as a
bug found and fixed, not as a failure-reduction rate. Overhead "<1 ms per call" (P3/P5).
Sources: `68b5594`, `18395e8`, `4c2256d`, `c766553`, `279c2a1`, `fccee7c`, `e0a090a`, `8368dfa`,
`6e0cc36`; docs/runtime/PHASE1_COMPLETION_REPORT.md §1 (synthetic, pinned servers);
PHASE1_METRICS.md.

## 6 · Fri 25 Dec · week of 16 November (planned)
Story: Phase 2 plan approved; relays become package commands (`stateguard relay stdio|http`);
`--keys auto` (keys Python servers and Node servers on TypeScript SDK 1.x with no code change);
`stateguard capture` and `stateguard report`; regression batches through the packaged commands match the
earlier matrices cell for cell.
Candidate slides: cover · code (`stateguard relay stdio --retry auto --keys auto -- …`) · bullets ·
bullets (capture/report: masked by default).
Sources: `eb8da57`, `0e606f3`, `def9cc6`, `e719769`, `d568dd1`, `ddf8b9c`, `7edf71c`, `b291562`;
PHASE2_COMPLETION_REPORT.md §1; KEY_INJECTION_AND_HTTP_RELAY.md.

## 7 · Mon 28 Dec · week of 23 November (planned)
Story: cooperating servers that commit the effect and its key record in one transaction; compatibility
matrix: 0 unsafe outcomes in 315 rows on 10 public MCP servers; `stateguard trial` and `stateguard
doctor`; about 10 s from a clean environment to the first protected call; the SDK v2 finding (Node
servers on TypeScript SDK v2 now run unkeyed instead of failing to start); release candidates built,
not published.
Sources: `a9d1c7a`, `78e7b94`, `09eeee0`, docs/runtime/COMPATIBILITY_MATRIX.md, `c504e38`, `d49df75`,
`5164bac`, `3a01d27`, `e76475c`, `d2801cd`, `1138033`; PHASE2_COMPLETION_REPORT.md §1–2.

## 8 · Wed 30 Dec · week of 30 November (planned)
Story: a fixed statistical protocol committed before any run (S6); it found two false failures and they
were fixed (`44b9e54`, `154bec3`); on the fixed code, 0 safety violations in 27 StateGuard runs against
292 for a raw client at the same injected fault rates; Phase 2 complete; a README correction: StateGuard
"never re-sends", it does not promise "never runs twice", because a client's own retry is forwarded.
Exclude Track B (public report counts) and anything about the campaign.
Sources: `edbf5e9`, `89c8479`, `44b9e54`, `154bec3`, `02e5d30`, `77f7edf`, `4ab971c`, `ff5c44d`,
`97ae282`; PHASE2_COMPLETION_REPORT.md (Track A only); README "Evidence from controlled tests" and
"What it does not do".

# From January 2027 (Mon, Wed, Fri, 20:30 IST)

- **Mon 4 Jan** · Build story part 9 (0.2.0 and the first outside test) · `posts/build-story-9/`. Slides
  uploaded to Buffer on 27 Dec; the post itself waits for the founder's approval in the app.
- **Wed 6 Jan** · Notes: what a timeout tells you · `posts/2027-01-06-notes-timeout/`. Same.
- **Fri 8 Jan** · Progress update, written close to the day from what was merged.
- **Before 1 Jan** · Part 8 needs one line changed in Buffer: "Next in the series: the first public
  release." becomes "Next in the series: the first release with the relays, and a test somebody else
  wrote." (0.1.0 was already public in July.) Waits for the same approval.
