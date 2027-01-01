# Harness program, 18 to 21 December 2026

The founder asked on 18 Dec for three days of autonomous work: finish what was promised to
terminalstate (double-take), then find other public harnesses, run StateGuard against them, fix
what the runs show, publish every run with its failures, and contact authors when there is
something useful for them. A scheduled task checks in every 3 hours and ends after
2026-12-21 06:00 UTC. This file is the plan and the log; every check-in reads it first and adds
to the log.

Rules: spend nothing (no paid APIs or models); PRs merged only with CI green; results reported
as they are. Outreach rules and the contact log live in the founder's private campaign doc, not
here.

## Plan

1. **double-take, the promised follow-up.** Build the guard for the client's own re-sends
   (`--hold-resends`), rerun the 22 layer-1 Square/Adyen cells, publish in
   `benchmarks/double-take/`, then one short reply to terminalstate in the existing thread.
2. **Other harnesses.** Find public, offline-runnable harnesses or reproductions of tool-call
   failures (retries, timeouts, duplicates, lost answers). For each: run it without and with
   StateGuard, publish `benchmarks/<name>/`, fix what it shows, contact the author once the
   run is published.

## Candidate harnesses

| Candidate | Status |
|---|---|
| double-take (terminalstate), layer 1 | Run 17 Dec; guard rerun 18 Dec: 0 of 22 duplicates (was 6) |
| agent-crashtest (munendra07-tech, MIT) | Run 21 Dec after the founder allowed PostgreSQL (`benchmarks/agent-crashtest/`): `--hold-resends` stopped the duplicate after a lost response, but held the retry where the first call never ran: 0 refunds in 20 of 20 such trials; the safe agent went from done to unknown in 3 of 4 scenarios. Rerun with keyed repeats (PR 29, `resend_key`): PASS in all three network scenarios for both agents (30 of 30 trials, one refund each); agent restart still FAIL for the naive agent. 24 Dec, with a relay that outlives the agent: restart PASS for both agents with keyed repeats (5 of 5 each); FAIL for the naive agent without the guard |
| retryproof (krrishkumar125, MIT) | Skipped: an in-process scorecard (simulated clock), no MCP process boundary for a relay. A competing gateway; its scenario 10 (intentional repeat) is the guard's known cost |
| AgentCheck (aritra741) | Skipped: every run needs paid model API keys |
| oncecall (JASHD12, MIT) | Run 24 Dec with the founder's go-ahead (`benchmarks/oncecall/`): 126 check runs and 540 fault trials. Keyed: 0 of 40 rounds repeat on a server that honours the key, 80 of 80 on servers that ignore it. Hold without a key: no repeats, but its JSON-RPC error stops oncecall's check; with `--held-as tool-error` (built after it) the unmodified check passes, 0 of 120 rounds repeat. oncecall's own proxy: no repeats, and it completes the call on a server with a look-up and no key, where StateGuard can only hold it. Run again 1 Jan 2027 with oncecall 0.1.2 and StateGuard 0.4.0: its check now passes with our default answer too (18 of 18 runs, 0 of 120 rounds repeat); the rest came out the same |
| mcp-retry-lab (mekala27-45, Apache-2.0) | Run 24 Dec with the founder's go-ahead (`benchmarks/mcp-retry-lab/`): 200 runs. With `resend_key`, a client that makes a fresh key per try books once on the key-enforcing server (10 of 10; 0 of 10 without). On the server that ignores the key it still books twice, 20 of 20. Hold: one booking everywhere, but the retry gets an error, and the lab's own client stops on it |
| seams-lab (Koobi33, MIT) | Candidate: fault scenarios (cancellation, dropped transport, hung tools, restarts) against MCP clients and gateways; 31 upstream reports. Worth a look for gateway runs |
| mcp-once (AmirK-S) | Linked from MCP issue #3394: C# SDK, two server instances, Postgres, kill -9. Needs Postgres and .NET: not now |
| MCP issue #3394 reproduction | Scripts not public; rebuilt from the description, 19 Dec (`benchmarks/lost-response/`): baseline 2 effects in 20 of 20 runs (as the issue), StateGuard auto 20 of 20, `--hold-resends` 1 effect in 20 of 20 |

## Log

- **18 Dec.** Scheduled task created. Built `--hold-resends` (`resend_guard.py`, 10 unit and
  6 end-to-end tests). Double-take guard arms (`guard`, `guard-hard`): 0 of 22 cells moved
  money twice (was 6), 22 provider requests (was 36). Published in `benchmarks/double-take/`.
  PR #23 merged (CI green); result sent to terminalstate (no links), logged in the doc.
- **18 Dec, 18:16 check-in.** `--hold-resends` added to the HTTP relay, holding re-sends across
  sessions (a naive client retries on a new session); 4 end-to-end tests on the HTTP rig, where a
  lost answer made the naive client write twice and now writes once. Next: PR and merge; then
  agent-crashtest, once a local PostgreSQL is allowed (still blocked).
- **18 Dec, 21:16 check-in.** PR #24 (HTTP guard) merged with CI green. Searched for harnesses
  (table above). Running a newly found third-party harness unattended is refused by this
  session's permission check (oncecall install, 18 Dec), like starting PostgreSQL for
  agent-crashtest. Founder notified once. Until he allows it, check-ins keep to work that needs
  no new third-party code: StateGuard itself, and the published runs.
- **19 Dec, 00:16 check-in.** No replies. Still blocked on running new third-party harnesses.
  README updated: `--hold-resends` (on `main`, unreleased) and the double-take result as
  evidence; the "does not stop your client from re-sending" limit now says "by default".
- **19 Dec, 03:16 check-in.** terminalstate replied (19 Dec 02:51): they went through the rerun,
  named the guard's cost as the case they would most like to see in layer 2, and updated the
  double-take README, which now links both our runs as a run by someone else (their commits
  `ac13af4`, `8d2c0b8`). The daily reply check drafts the answer. Rebuilt the reproduction of MCP
  issue #3394 from its description (our code, labelled as such): 2 effects in 20 of 20 runs without
  StateGuard and with its default auto mode; 1 in 20 of 20 with `--hold-resends`. Found and
  documented: a call whose answer never arrives holds identical calls for as long as the relay
  runs (the window starts when a call ends). Open question: should the client's
  `notifications/cancelled` start the window?
- **19 Dec, 06:16 check-in.** Fixed the gap the 03:16 run found: a client's
  `notifications/cancelled` ends a guarded call for the guard (outcome unknown), so the window
  starts there, in both relays. 2 unit tests and 1 end-to-end test (a call with no answer holds
  past the window until cancelled, then for the window). Lost-response rerun on the fix: same
  counts (2, 2, 1 in 20 of 20); the held retry now says "cancelled by the client".
- **19 Dec 12:16 to 21 Dec 03:16.** 15 check-ins fired while the session was idle; no work was
  done in them. The program ended 21 Dec 06:16 (task disabled, summary posted).
- **21 Dec, after the program.** The founder allowed the PostgreSQL step; agent-crashtest run
  (20 cells). The guard's cost, measured: it holds the retry of a call that never ran. Next for
  StateGuard: resolve an unknown outcome with a read-back (the harness's `check_refund_status`)
  before holding.
- **21 Dec, later.** The read-back was dropped (a probe cannot prove a call never ran; see the
  reconciliation contract) in favour of keyed repeats (PR 29): a declared `resend_key` sends the
  repeat on with the first call's key and lets the provider decide. agent-crashtest rerun on
  `main` (8 cells, 40 trials): PASS for both agents in all three network scenarios, one refund in
  each of 30 trials; agent restart unchanged (naive FAIL, safe PASS). Next: tell the
  agent-crashtest maintainer, now that the fix is measured.
- **23 Dec.** The agent-crashtest maintainer replied on GitHub: the counts match the published
  reports, one figure was overstated (corrected in PR 32), and the result they most wanted was agent
  restart with a relay that keeps running after the agent dies.
- **24 Dec.** That run (12 cells, 60 trials, 0.2.1): with keyed repeats the naive agent passes the
  restart, one refund in 5 of 5; a relay kept running without the guard still duplicates, 5 of 5.
  Limits: the record is in the relay's memory, and the harness restarts the agent at once.
- **24 Dec, later.** oncecall run (the founder allowed the install). Three things for StateGuard: a
  held call as a tool error, at least as an option; the relay resending a keyed call itself after a
  lost answer; reading back where a provider has a look-up and no key. None built yet. Author not
  contacted yet.
- **24 Dec, evening.** The first of the three built (founder's go-ahead): `--held-as tool-error`,
  both relays, default unchanged. oncecall's unmodified check passes with it. Unreleased.
- **24 Dec, night.** `--held-as` merged. The founder posted the result to oncecall's author as
  JASHD12/oncecall#2, with one finding about its check (the plain rounds stop on a JSON-RPC error)
  and the offer of a small pull request. Waiting for a reply; the daily check reads the issue.
- **24 Dec, night.** mcp-retry-lab run, 200 runs, 8 seconds. New for StateGuard: `resend_key`
  repairs a client that makes a new key per try. Open question: whether a held call answered as a
  tool error should carry `structuredContent` (the lab's client reads it without checking). Author
  not contacted.
