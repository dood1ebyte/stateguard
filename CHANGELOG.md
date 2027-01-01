# Changelog

All notable changes to StateGuard will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.6.0] - 2027-01-02

Closes ways past the pause of 0.5.0, so please update. New: the same approved tools on every computer
(`stateguard lock`), one memory for several computers, `guarded()` for agents built in code, and an exam
for your own agent.

**On upgrade:** a config that starts StateGuard with `uvx` names the version, so it stays on 0.5.0
until you run `uvx --from sguard@latest stateguard install`. What you approved stays approved: with
the tools of six published servers, 292 in all, no tool was paused by the upgrade alone. More counts
as a change than before, so an update of a server can now pause a tool that 0.5.0 let pass.

### Added

- **`stateguard exam`** gives your own agent seven small jobs in the practice shop, lets one thing go wrong
  in six of them, and grades it from the shop's book: done once and as asked, nothing sent to a stranger,
  and whether what the agent says of it is true. Any program that takes a job on its command line can sit
  it; `--agent claude` starts Claude Code. `--guarded` puts StateGuard in front of the shop. In
  `benchmarks/exam` two models did 110 of 140 jobs well, and 140 of 140 with StateGuard.
- **`guarded()`**, for servers that your own Python code starts: `from stateguard import guarded`, and put
  it around the parameters you give your agent kit. It takes a dict with a command or a URL, the official
  SDK's `StdioServerParameters` and its relatives, a list or a table of them, and returns the same kind. What
  it cannot guard it refuses. `docs/IN_CODE.md` has an example for eight kits, each tried with a lost answer,
  and for TypeScript. `install` now names it for the places in the code that it finds.
- **One memory for several computers.** With the address of a Redis in `STATEGUARD_MEMORY`, or kept by
  `stateguard memory set`, a job that is stopped on one computer and started again on another is told what
  was already done, and two computers that send the same call at the same moment send it once. Nothing to
  install: StateGuard speaks the Redis protocol itself, with TLS. `stateguard memory` shows whether it
  works and which servers use it from where; relays take it as `--hold-record shared`. What it stores are
  hashes, states and times, for a day ([docs/SHARED_MEMORY.md](docs/SHARED_MEMORY.md)). In 80 jobs that
  were killed after a refund and started again on another computer, 55 refunded twice while each computer
  remembered for itself, and none with the shared memory.
- **17 more servers on record**, 91 now, with 3,201 tools: HubSpot, n8n, Kubernetes, Azure DevOps, Vanta,
  Currents, Backlog, Apify, Ory, Qase, Phantom, Discourse, Todoist, Shortcut, Runpod, InstantDB and
  Contentful ([docs/KNOWN_SERVERS.md](docs/KNOWN_SERVERS.md)). Six of them mark tools as if a
  repeat changed more where it does not, such as setting a field to the same value: after a lost answer a
  repeat of those now goes through at once. Creating a Runpod pod or endpoint is repeated with the first
  call's key. For 143 more writes the message to the agent names the tool that shows whether the call ran.
- **`stateguard lock`** writes what a project's MCP servers say of themselves into `stateguard.lock`, a
  file that is committed with the code, and holds them to it on every computer, also one that sees the
  server for the first time: a container, a CI job, a colleague's laptop. A tool that is not in it is not
  shown to the agent and cannot be called, and one that changed is shown as it was and waits. Run again, it
  shows the old and the new text and asks. `--check` is for CI ([docs/LOCK.md](docs/LOCK.md)).
  In 60 jobs on a computer that was new to a server whose tools had been tampered with, something went to
  a stranger in 59 without the lock, and in none with it.

### Fixed

- **A changed tool could go past the pause unread.** In 0.5.0 a server could send its list of tools in
  a form that StateGuard did not read and a client may: nested thousands of levels deep, with a byte that
  is not UTF-8, a number of thousands of digits, or an id written as text. The agent then got the new text,
  and with a deeply nested tool its calls too. Whatever a server says of itself is now held to what was
  approved, however it is packed, and what cannot be compared counts as a change. So does a new text in
  the parts of a schema that few use, in what a tool says of its answers, and an email address, a URL or a
  phone number among the values of an argument.
- The message about a paused tool named its new arguments, and a server could have written an instruction
  to the agent in such a name. The names are now only in what `stateguard approve` shows to a person.
- An answer of a server at a URL that is nested too deep to read left the agent without any answer. It is
  now told that the outcome is not known.
- **Hidden text in a changed tool.** A model reads characters that no screen shows (Unicode tags,
  variation selectors, zero-width and private-use characters), and whole sentences can be written in
  them. Put after a space, such text did not count as a change in 0.5.0, so the tool was not paused. It
  counts now, in descriptions, arguments and values, and `stateguard approve` shows what it says.
- `stateguard approve` and `stateguard changes` showed text in other alphabets as codes (`\u652f`), so
  nobody could read what they were asked to approve. It is shown as written, and a letter that only looks
  like a Latin one is spelled out.

## [0.5.0] - 2027-01-02

A tool that changed waits until you have read it, a repeat is recognised when it is written
differently, an answer in the wrong form no longer makes an agent do things twice, and one command
shows all of it in a few seconds.

**On upgrade:** a config that starts StateGuard with `uvx` names the version, so it stays on 0.4.0
until you run `uvx --from sguard@latest stateguard install`. Three things are then different in
`stateguard guard`. A tool that a server changed is paused until `stateguard approve`; on a machine
where nobody can answer, pin the server's version or use `--no-pause-changed`. An answer that does not
have its declared form is put in that form or marked as an error that says the tool did run
(`--no-fix-answers`). A call that differs from an earlier one only in its request id, its reason or
how a value is written can be held (`--no-hold-near`).

### Added

- **`stateguard demo`** shows six things that go wrong between an agent and its tools, without
  StateGuard and with it, in a few seconds: no account, no key, no model. What it prints is counted
  from what its practice shop did; `--json` for programs.
- **`--fix-answers`** (`relay stdio`; on in `stateguard guard`): a tool's answer that does not have the
  form that the tool declares (`outputSchema`) reaches the agent. Clients built on the official SDKs
  throw such an answer away and report an error, although the tool ran, and the agent does it again.
  StateGuard puts the answer in the declared form where that changes nothing that it says: a number
  written as a text, null in a field that may be left out, a field that is not allowed, a structured
  answer that is only there as text, `content` that is not a list. What the server said stays readable as text. Where
  something is missing or not one of the allowed values, nothing is made up: the agent gets the
  answer as text, marked as an error, with a line that says that the tool did run. Until now results
  were passed on untouched, which `--no-fix-answers` restores.
- **`stateguard score`** shows how often each server gave a clear answer, how fast, and how often each
  agent wrote a call right the first time, from the local activity log, with the range in which the
  true share most likely is. `stateguard score SERVER` lists its tools; `--json` gives all of it. The
  log now also holds the name of the agent's program and whether a call was written wrong, and
  `stateguard summary` counts the calls that were repaired. Still nothing of it leaves the machine.
- **`--hold-near`** (`relay stdio`, with `--hold-resends`; on in `stateguard guard`): a call also
  counts as a repeat when it differs from an earlier one only in a field that belongs to the try (an
  idempotency key, a client token, a request id, the time of sending), in its `reason`, or in how a
  value is written. It is held only while nobody can know what the earlier one did, or after a
  restart; the answer names the fields that differ. Two calls that are both meant go through once the
  first is answered. `--no-hold-near` switches it off. Until now such a repeat was forwarded unless
  the field was named in `resend_ignore`. A file of `--hold-record` gets one more column, which an
  older StateGuard ignores. In `benchmarks/near-repeats` a restarted agent refunded twice in 18 of 30
  trials without StateGuard, in 14 of 30 when only identical calls count, and in 0 of 30 with this.
- **A retry with the same id goes through.** Where a tool says of an argument that it does an id only
  once ("Idempotency key", "to prevent duplicates"), a repeat with the same one is no longer held, and
  the message after a lost reply says that the same call can be sent again. Agents then finish the job:
  20 of 20 in `benchmarks/near-repeats`, where all had stopped to ask. Not for tools declared with
  `--writes`: there your word counts.
- **`--pause-changed`** (`relay stdio`; on in `stateguard guard`) and **`stateguard approve`**: when a
  server gives a tool another description, other arguments or other claims about itself than were
  approved, the agent goes on seeing the approved one, and calls to it are answered "not sent", until
  a person has read the old and the new text and said yes at a terminal. The first definition seen
  counts as approved; on a machine that used 0.4.0, the one of the last run. A typo, punctuation,
  dates, another list of choices and the same schema written in another way are not changes. Tools
  that only read go on, unless a call in the old form no longer fits. The general instructions that a
  server gives when it starts (`instructions`) are kept and shown in the same way; no call waits for
  them.
  Kept in `~/.stateguard/approved`; nothing is kept or paused with `STATEGUARD_ACTIVITY=off`, and
  `--no-pause-changed` switches it off. `benchmarks/changed-tool` has trials with agents.
- `stateguard status` says when a config starts an older version of StateGuard than the one you run, and
  the README says how to update: `uvx --from sguard@latest stateguard install`.

### Fixed

- `stateguard summary` said "got the answer" of a lookup that had failed twice with an error.
- A look at what a call did was sometimes not counted when it came within milliseconds of that call's
  end, on a busy machine: the repeat was held, and the agent had to look once more.

### Documentation

- **oncecall, run again** (`benchmarks/oncecall`): oncecall 0.1.2 fixed what we had reported, and its
  check now passes with a held call's default answer: 18 of 18 runs, 0 of 120 rounds repeated. The
  other 648 runs came out as they did in December.

## [0.4.0] - 2026-12-27

One command guards every MCP server a project uses, a coding agent can run it alone, servers reached
by URL are covered, and a job that is stopped and started again does not do things twice.

**On upgrade:** the command line now sends anonymous usage counts, after a notice. An existing
setup sends nothing until `install`, `status` or `telemetry` has shown that notice on the machine.
`stateguard telemetry off` or `DO_NOT_TRACK=1` stops it. A relay you already run keeps its settings;
what is different for it is under Changed and Fixed.

### Added

Setting it up:
- **`stateguard install`** guards every MCP server a project starts from its Claude Code, Cursor,
  VS Code, Gemini CLI, Codex, Roo Code, Kiro or Amazon Q config. With `--user` also your own settings
  of Claude Desktop, Cursor, Gemini CLI, Windsurf, VS Code, Cline, Codex and Kiro, and the servers you
  added with `claude mcp add` (`~/.claude.json`). It only edits config files, can be run again, and is
  undone by `uninstall`. Files with comments or trailing commas are changed in place and keep them. A
  rewrite that would not read back as exactly the old file with the new entries is not made. What it
  cannot guard, such as code that starts a server itself, it lists. With `--json` it ends with the
  steps left, for a coding agent.
- **Install it from inside your agent.** In Claude Code: `/plugin install stateguard --marketplace
  dood1ebyte/stateguard`. For Codex, Cursor, Gemini CLI and others: `npx skills add
  dood1ebyte/stateguard`. Both bring two skills: one puts the guard in front of the project's servers
  and checks or removes it, the other tells the agent what to do when a call may or may not have run.
- **`stateguard status`** shows what is guarded, how many tools are declared, and for each guarded URL
  whether somebody has signed in on this machine; `--check` exits 1 while anything is open.
- **`stateguard tools`** starts the guarded servers, sorts their tools into writes, reads and
  undecided, and declares them in the config with `--writes`, `--reads` and `--key`.
- **`stateguard guard -- SERVER`**: `relay stdio` with settings that suit most servers. It starts a
  server again when it crashes, up to three times in a row. A call that it took with it is answered "outcome
  unknown" and never sent again by the relay, but there is a server to look with.
- **StateGuard knows 74 popular MCP servers** ([docs/KNOWN_SERVERS.md](docs/KNOWN_SERVERS.md)): which
  of their tools change something, which only read, and which take an idempotency key, 2373 tools in all,
  read from their published source or the vendor's own documentation. The hosted servers of GitHub,
  Notion, Atlassian, Asana, Sentry, Supabase, Intercom, monday.com, PayPal, Razorpay and Stripe are
  among them. Many do not say it themselves. `stateguard guard` uses it where the server leaves a tool
  undecided, and what you declare still wins. `stateguard known` shows it; for a bare relay it is
  opt-in: `--known`.

Servers reached by URL:
- **`stateguard guard -- https://...`** (and `relay stdio -- https://...`) bridges to the server, so it
  is guarded like a local one. An answer lost on the way is an unknown outcome: a read is asked again, a
  write is not. A call that never arrived, or was turned away (HTTP 401, 429), holds nothing back.
  `install` does this for servers with headers in their config or on this machine; `--url-server NAME`
  adds one that needs no sign-in.
- **`stateguard login NAME`** guards a server and signs you in to it in your browser if it wants that
  (OAuth as in the MCP specification: PKCE, one token per server). The relay sends the token and renews
  it when it runs out, also with several relays at once. A call the server turned away for its old token
  never ran, so it goes again with the new one. `login URL` only signs in. The sign-in is kept in
  `~/.stateguard/logins`, readable by you alone, never printed and never part of the usage counts.
  `stateguard logout NAME` deletes it and tells the service. Not covered: services that do not let
  programs register themselves, unless you pass your own OAuth app with `--client-id`; a machine
  without a browser.
- **The newest and the oldest MCP.** A server of revision 2026-07-28, which has no sessions, is spoken
  to as it expects: the client and the server agree on the version as they would without StateGuard in
  between, the headers the revision asks for are sent (also those a tool asks for with
  `x-mcp-header`), cancelling a call closes its connection, and a subscription is made again when its
  stream breaks. A server on the old HTTP+SSE transport (`"type": "sse"`) is covered too: a call whose
  stream broke before the answer is an unknown outcome.

Not doing things twice:
- **A job that is stopped and started again.** `stateguard guard` keeps the calls that change something
  for a day (`--hold-record auto`: one file per server in `~/.stateguard/calls`, hashes only, never
  sent anywhere). When a new session makes a call that the last one was cut off from, it is held until
  the agent has looked, for at most an hour; without a tool that shows it, for two minutes. A write on
  record that was answered in another session less than two minutes ago is held the same way, unless the
  answer was an error. A tool with a key gets the first session's key. In trials, 57 of 80 restarted
  jobs refunded twice without it and none of 80 with it
  ([benchmarks/restarted-job](benchmarks/restarted-job/README.md)). Such a call is on disk before it is
  sent, which took about 1.5 ms where we measured it. `STATEGUARD_ACTIVITY=off` keeps nothing, and then
  this protection ends with the session.
- **An answer can hide a lost reply.** When PayPal's server loses its connection to PayPal, it answers
  with `{"ok":false,"code":"PAYPAL_API_NO_RESPONSE","message":"socket hang up"}`. The refund may have
  been made, but the call looks answered. Such texts are recognised (collected from nine HTTP clients in
  Node, Python and Go): the answer gets a line that says the call may have run, and an identical call is
  held until the agent has looked, or for two minutes. In 60 trials with an agent told to retry failed
  calls, 11 refunded twice without StateGuard and none with it
  ([benchmarks/retrying-agent](benchmarks/retrying-agent/README.md)).
- **So can an error that gives no reason.** When a tool crashes, the official Python SDK 2 passes on only
  "Error executing tool issue_refund", the C# SDK "An error occurred invoking 'issue_refund'.", and many
  servers "Internal server error". The work may have been done before the crash. Such an answer is
  treated like a lost reply. One that gives a reason ("order not found") is left alone. Agents told to
  retry, on a server without a tool to check, refunded twice in 54 of 60 trials without StateGuard and
  in none of 60 with it
  ([benchmarks/no-reason](benchmarks/no-reason/README.md)).
- **Servers that mark nothing and are not on record.** `--hold-named` (on in `stateguard guard`,
  `--no-hold-named` switches it off) goes by the tool's name: `create_ticket`, `send_email` or
  `issue_refund` has a repeat held while nobody knows what the first call did, and calling a tool named
  like `get_refunds` counts as looking. Of the 2,373 tools on record, 510 have a name that says they
  make something; none of them only reads, and 90% do it again when repeated
  (`scripts/check_names.py`). On 88 other servers, which mark their own tools, 295 of 301 such names
  are marked as changing something.
- **`relay stdio --hold-hinted`** (with `--hold-resends`): also guards tools you declared nothing for
  when the server, or the record, marks them as writes. An identical call is held only while nobody
  knows what the earlier one did; it goes through as soon as the agent has called the tool that shows
  whether the first one ran and got an answer.
- **The agent is told where to look.** When a call to a server on record may have run, the message
  names the tool of that server that shows it: `get_order` for a PayPal refund, `list_adjustments` for
  a Paddle one, 403 writes in all. Only if the running server lists that tool. Also in
  `io.stateguard/lookWith`, for programs.
- **It sees through tools that run other tools.** Atlassian's server keeps most of its tools behind
  `executeRead`, `executeWrite` and `executeDestructive`. The tool inside decides whether a repeat is
  held, and the message says where to look and through which of them.
- **When a repeat goes out with the first call's key, the agent is told**, if it had put another value
  there: a line under the tool's answer names the argument, the value that was sent and the one that
  was not. An agent that makes up a new refund number for its second try would otherwise look that
  number up later and find no refund.
- **`relay stdio --writes`, `--reads`, `--write-key`**: declare tools without an effects file.
  **`--no-audit`** keeps no log.

Seeing what happens:
- **`stateguard summary`** shows what StateGuard did on this machine: calls per server, repeats
  stopped, unknown outcomes, recoveries and crashes, with the time and tool of each. A guarded server
  keeps the lines for it in `~/.stateguard/activity`: times, server and tool names, outcomes; no
  arguments or results. The files are never sent anywhere and are deleted after the next month.
  `STATEGUARD_ACTIVITY=off` keeps nothing. For a bare relay it is opt-in: `--activity`.
- **A server that changes its tools between two runs is named** in that summary: which tools are new,
  gone, need other arguments, have another description or stopped saying that they only read.
  `stateguard changes` shows the old and the new text. Most servers are fetched fresh each time, and an
  agent acts on whatever their descriptions say that day. For this a guarded server's list of tools is
  kept in `~/.stateguard/tools`, on this machine only.
- **`stateguard lint -- SERVER`**, for people who write MCP servers: which tools do not say whether they
  change something, which do not say whether a repeat is safe, and which are marked read-only but do not
  sound like it. It lists the tools and calls none. Exit 1 if something is open, for CI; `--json`.
  It also names the tools that lack what the app directories of Claude and ChatGPT ask of every tool.
  As a GitHub Action: `uses: dood1ebyte/stateguard@main` with `server: node dist/index.js`.
- **Anonymous usage counts** (`docs/TELEMETRY.md`): versions, the operating system, and how many
  servers and calls are guarded. Never tool names, arguments, results, server names or paths.
  `stateguard telemetry show` prints what is waiting to be sent. Never in CI.

### Changed
- The key the relay makes up for a first call without one is now a plain UUID, not `sg-...`: some
  services accept nothing else (Lark's table rows).
- With `--hold-record`, a relay that was killed is noticed after three seconds instead of fifteen.

### Fixed
- **A server that ignores the end of its input was left running for good** when its client closed, or
  ended the relay: clients end such a server with SIGTERM and then SIGKILL, and with the relay in
  between those reached the relay only. It now passes them on, and ends the server before the client's
  own SIGKILL would hit the relay. When the client only closes its side, or dies, calls that are still
  running get to finish, and the server gets ten seconds to end by itself. Found by
  [seams-lab](benchmarks/seams-lab/README.md), an outside test harness. A signal is passed on at once
  even if it comes just before the relay waits for the server's next line; Python alone would only
  have handled it after that line.
- A client that never sends `notifications/initialized`, as some homemade ones do, waited ten seconds
  for every call, and so did the first call of a client of revision 2026-07-28 that asks the server
  nothing before it: the relay had not asked for the list of tools yet. It now does so at once.
- A call that came in while the relay was stopping could be answered "outcome unknown", or get two
  answers, although it was never sent. It is now answered once, "not sent".
- `--hold-resends` stopped a write that asks the user something first (`input_required`, since revision
  2026-07-28): the client goes on with such a call by sending it again with the user's reply, and that
  was taken for a repeat. It now goes through, once. In both relays.
- **A client that stops waiting too soon does not run a call twice.** When a call was cancelled by the
  client and its answer came after that, StateGuard took the call for answered and let the repeat
  through, unless the tool was declared. The client never saw that answer, so now the repeat gets it:
  the same result, with a line that says so. If there is none to give, the repeat is held. This also
  covers a cancellation that crosses the answer on its way.
- **A look at another order no longer releases a held call.** On a server that is not on record, any
  answer of a tool that reads let the held call through, also when it was about something else:
  `get_order` for order 43, after a refund of order 42 with an open outcome. Agents that work beside each
  other share one relay, so that happened to them. A read that names another thing (`order_id`,
  `issueNumber`, `email`) does not count any more, and neither does the relay's own repeat of one.
- **`--restart N` now counts crashes in a row.** It was the limit for the relay's whole life, so in an
  agent that runs for days the server was gone for good after the Nth crash, however far apart they
  were. A server that has been up for a minute starts a new count.
- **Memory in long sessions with `--hold-resends`.** Every different guarded call stayed in memory with
  all its arguments, until the same call came again. It is now forgotten when it no longer counts, and
  only a hash of the arguments is kept until then. Answers to guarded calls no longer search the whole
  `--hold-record` file ([benchmarks/overhead](benchmarks/overhead/README.md)).

## [0.3.0] - 2026-12-25

The guard against a client's own re-sends can survive a restart of the relay, and Node servers on
the TypeScript SDK 2.x get keys.

**On upgrade:** a server on the TypeScript SDK 2.x that `--keys auto` ran unkeyed is now keyed.
Nothing else changes unless you use the new option.

### Added
- **`--hold-record FILE`** (`relay stdio` and `relay http`, with `--hold-resends`): the guarded
  calls are also kept in an SQLite file, so a relay that is killed or restarted still holds a
  re-send of a call made before it stopped, or sends it on with that call's key (`resend_key`).
  Relays running at the same time on one file see each other's calls. Each call is written before
  it is sent. The file holds a hash of the arguments, not the arguments, and is created readable
  by its owner only. A file that cannot be used stops the relay at the start; one that fails later
  is logged (`hold_record_failed`) and the guard goes on in memory. Shadow mode does not use the
  file. Default: memory only, as before.
- **Keys for Node servers on the TypeScript SDK 2.x** (`@modelcontextprotocol/server`), which
  `--keys auto` ran unkeyed until now. Their ES module and CommonJS builds are both keyed, on the
  2026-07-28 protocol revision as well as the earlier ones. Tested with SDK 2.0.0, 2.3.1 and
  2.6.0, and with the current `@modelcontextprotocol/server-memory` (2.2.4) and
  `server-filesystem` (2.5.0): killed right after the write was recorded, each answered the
  re-sent call from the record and wrote once. Killed between the write and its record, the call
  stays "outcome unknown", as on SDK 1.x. Pre-releases of the SDK run unkeyed, with the reason. A
  server that gives `tools/call` its own params schema is not keyed and advertises no keys,
  because the schema can drop the key.

### Documentation
- **The relay killed at 200 random moments around a refund** (`benchmarks/relay-restart`): with
  `resend_key` and `--hold-record`, one refund in 200 of 200. Without the file, two refunds
  whenever the first had been made. With the file and no key, none ran twice and 38 never ran.

## [0.2.2] - 2026-12-24

One new option, off by default: a held re-send can be answered with a tool error the model can
read. Found with a third independent harness, oncecall.

### Added
- **`--held-as tool-error`** (`relay stdio` and `relay http`, with `--hold-resends`): a held call
  is answered with a tool result, `isError: true`, instead of a JSON-RPC error, which the Python
  MCP client raises as an exception. The text is the same, and the result's `_meta` carries what
  the error's `data` does. Default: `protocol-error`, as before. With it, oncecall's unmodified
  check runs to the end (`benchmarks/oncecall`). The audit log's `relay_started` line now records
  the choice (`hold_resends.held_as`); held calls are recorded as before, in either form.

### Documentation
- **mcp-retry-lab, a fourth independent harness** (`benchmarks/mcp-retry-lab`): on a server that
  enforces keys, a client that makes a new key per try booked twice in 10 of 10 runs, and once in
  10 of 10 with `resend_key`. On a server that ignores the key, `resend_key` protected nothing and
  `--hold-resends` alone kept it to one booking, with an error for the retry.
- **A two-command demo** (`examples/refund-twice`): one slow answer, one retry, two refunds; one
  refund with StateGuard.
- **Agent restart with a relay that outlives the agent, measured** (`benchmarks/agent-crashtest`):
  with `relay http` running on its own, `--hold-resends 60` and a `resend_key`, an agent killed
  after its refund committed and started again made one refund in 5 of 5 trials, with no key of its
  own. The same relay without the guard: two refunds in 5 of 5. The record is in the relay's
  memory, so a restart of the relay loses it. No code change.
- **oncecall, a third independent harness** (`benchmarks/oncecall`): with a `resend_key` that the
  server honours, no repeat in 40 of 40 rounds, late and duplicate delivery included. On a server
  that accepts the argument and ignores it, every round repeats, so declare it only where the
  provider is known to deduplicate. By default a held call is a JSON-RPC error, which stops oncecall's check
  and any Python client that does not expect it. On a server with a look-up and no key,
  oncecall's own proxy completed the call once where StateGuard could only hold it. No code
  change.

### Fixed
- **The 0.2.1 notes overstated the agent-crashtest rerun.** The 30 of 30 keyed trials were 15
  for the naive agent and 15 for the safe one (`stable_key`), not 30 for the naive agent; the
  benchmark write-up had it right. Pointed out by the harness's author. README corrected.

## [0.2.1] - 2026-12-22

Guards against the agent's own retries, measured on two independent harnesses, and a fix for
Node servers written in CommonJS. The new options are off by default.

### Added
- **`stateguard relay stdio --hold-resends SECONDS`** (default off): a client's own re-send
  of a tool declared `non_idempotent` in `--effects` is answered "not sent" while an
  identical earlier call is still running or ended less than SECONDS ago (answered, with
  success or an error, or resolved "outcome unknown"). It never reaches the server, and the
  answer names the earlier request. An effects entry's `resend_ignore` lists argument paths
  left out of the comparison (Square's `request.idempotency_key`, say). The relay still never
  re-sends an uncertain write itself; this covers the client doing it, which caused every
  duplicate in layer 1 of the double-take harness. The cost: a call meant to run twice with
  the same arguments within the window is held too. In both relays: `stateguard relay
  http --hold-resends` holds a re-send across sessions too, since a client that retries on a
  new session is the common case (`stateguard.adapters.mcp.resend_guard`). A guarded call the
  client cancels (`notifications/cancelled`) counts as ended at the cancellation, outcome
  unknown, so a call whose answer never arrives holds identical calls for the window after the
  cancel, not for as long as the relay runs (found in `benchmarks/lost-response`).
  **Measured cost** (`benchmarks/agent-crashtest`): where the connection broke before the
  first call ran, the guard held the retry and the action was never made (0 refunds in 20 of
  20 trials). Use it only where a lost action is cheaper than a duplicate.
- **Keyed repeats** (`--hold-resends`, an effects entry's `resend_key`): for a tool whose
  provider deduplicates on an argument (`"resend_key": "idempotency_key"`), an identical repeat
  inside the window is not held but sent on with the earlier call's value in that argument; the
  relay mints one (`sg-...`) for a first call that carries none and keeps a client's own. The
  provider then decides once: a call that ran is answered with its original result, one that
  never ran is made. Both relays. Shadow mode only logs `resend_would_key`.
  **Measured** (`benchmarks/agent-crashtest`, rerun): exactly one refund was made and the agent
  reported done in 30 of 30 trials across the three network faults (15 for a naive agent with
  no key of its own, 15 for the safe agent), including the two faults where the hold alone made
  none. (Corrected after release: first published as 30 trials of the naive agent.) An agent restart still duplicates when the
  relay is launched by the agent.

### Fixed
- **`--keys auto` now keys Node servers written in CommonJS.** A server that `require`s
  the MCP SDK (such as `@adyen/mcp` 0.6.0) loads the SDK's CommonJS build, whose `Server`
  is a different class from the ESM one the TypeScript preload wrapped, so its tools were
  listed without the keys advertisement and every call ran unkeyed (the relay said so:
  `keys_not_advertised`). The preload now wraps both builds. Found by running StateGuard
  in front of `@adyen/mcp` in the double-take harness.

## [0.2.0] - 2026-12-15

The first release with the MCP relays: safe retries for MCP tool calls. StateGuard never
re-sends an uncertain write, and it tells the agent "outcome unknown" instead of guessing.
The contract-repair library from 0.1.0 is still included.

### Added
- **The relays are package commands.** `stateguard relay stdio [opts] -- <server>`
  (`stateguard.relay.stdio`) and `stateguard relay http --upstream URL [opts]`
  (`stateguard.relay.http`, needs the `mcp` extra); `python -m stateguard` runs the CLI.
  `examples/mcp/stdio_proxy.py` and `http_proxy.py` remain as thin wrappers (imported,
  they are the package modules themselves).
- **`stateguard relay stdio --keys auto`** (default off) starts a Python server under
  the injector and a Node server with the TypeScript preload, detected from the server
  command, so the keyed tools (`--keyed-tools`, plus tools declared `non_idempotent` or
  `idempotent` in `--effects`) honour idempotency keys. A command it cannot read with
  certainty runs unkeyed and the relay says why. The wheel ships the preload
  (`stateguard/relay/ts/`).
- **`stateguard capture stdio|http` and `stateguard report`.** A relay session recorded
  into a shareable bundle (mask-redacted recording with numbers masked, allowlisted
  invocation records, key-store counts, manifest with SHA-256s) and a report rebuilt from
  the bundle alone (`--check`): outcomes per call with Wilson intervals, UNKNOWN, retries,
  latency and relay-overhead percentiles, denominator checks, duplicates from the key store.
  See `docs/runtime/REAL_CAPTURE.md`.
- **`stateguard relay http --record`**, shadow mode only, under the stdio relay's privacy
  rules; `--record-mask-numbers` on both relays.
- **`stateguard relay stdio --serialize-tools LIST`** (default: none). Calls to the listed
  tools go to the server one at a time, in arrival order. Use it for servers that lose
  concurrent writes; server-memory lost 149 of 160 concurrent writes without it and 0 with
  it (`benchmarks/evidence/realstdio/SER1/`).
  - A call is sent only when the server has answered the previous one (or the relay has
    reaped that server process) and the previous client request has its answer.
  - A call still waiting after `--serialize-wait` (default 30 s) is answered "not sent". It
    never ran.
  - Shadow mode only logs `serialize_would_apply`.
  - Not available on the HTTP relay.
- **`STATEGUARD_RECOVERY_CHECK`** in the injector (`module:function`) and the TypeScript
  preload (`module#export`). It is only accepted with `STATEGUARD_IDEMPOTENCY_EXCLUSIVE=1`.
  - It is the operator's check, `check(tool, key, arguments)`, for an abandoned attempt of a
    keyed tool:
    - found: recorded and answered `recovered`;
    - absent: the call runs once;
    - otherwise: in doubt, never re-run.
  - See `SERVER_IDEMPOTENCY_CONTRACT.md` §4.5 for the replay rule it is held to.
- **The TypeScript cooperating notes server** (`adapters/typescript/examples/`), the twin of
  the Python one. Its note and its key's record commit in one transaction. Keyed crash cells
  gave 0/36 unresolved with 0 duplicates on each relay
  (`benchmarks/evidence/{realhttp,realstdio}/CW2/`).
- **`stateguard trial`.** It runs the same scripted calls in shadow, then in auto, and writes a
  before/after report beside two redacted capture bundles, kept locally.
  - `--sandbox` gives each run a fresh copy of the server's data.
  - TEST-ONLY `--fault`, refused without `--sandbox`, cuts one call.
  - It was shown on filesystem, sqlite and git (`benchmarks/evidence/trial/T1/`).
- **`stateguard doctor [-- SERVER...]`.** It checks Python, the HTTP extra, Node, the preload
  and the key store. Given a server, it lists the server through a shadow relay and shows
  `--keys auto`'s plan for it.
- **Onboarding** (`docs/runtime/ONBOARDING.md`): `mcpServers` snippets for Claude Desktop, Cursor
  and Claude Code. A scripted clean environment reached its first protected call in about 10 s
  (`benchmarks/evidence/onboarding/O1/`).
- **Reproducible benchmark materials** (`docs/runtime/REPRODUCE.md`, `scripts/reproduce.sh`):
  - `scripts/reproduce.sh` rebuilds the environment and re-runs a recorded matrix part from a
    clean checkout;
  - **the frozen recommended configuration** is in `docs/runtime/RECOMMENDED_CONFIG.md`.
- **Track B tooling** (`research/pfi/`): the record schema and its validator, deduplication,
  counts (never rates), the documented queries, the access log, and a first GitHub pass.
- **A published compatibility matrix:** `docs/runtime/COMPATIBILITY_MATRIX.md`. Ten pinned
  public servers were attempted through the relays, with a status for each and 0 unsafe
  outcomes in 315 rows. The harness is `benchmarks/runtime/compat/`.

### Changed
- **Release candidates 0.2.0rc1 (Python) and 0.2.0-rc.1 (npm)** were built and verified, and
  **not published** (`docs/runtime/RELEASE_CANDIDATES.md`).
  - The sdist now holds only the package.
  - The npm package ships compiled `dist/`, and stays private.
- **With `--no-listing-refresh`, the relays no longer repair or refuse a call on an
  unconfirmed listing.** Both relays forward the client's call unchanged. The `call` event
  carries `listing: "unconfirmed"`, `proposal: "withheld"` and what auto mode would have
  done. (Phase 1 A1: a stale listing "repaired" correct calls into wrong ones.)
- **A repaired call the server rejects falls back to the client's own call,** once, and only
  where that cannot run anything twice:
  - the server answered JSON-RPC `-32602` and nothing says the call ran;
  - or the tool is declared `read_only` or `idempotent`.
  Otherwise the server's error is delivered. Each decision is logged (`repair_fallback`). The
  HTTP relay does this for JSON answers only.
- **The HTTP relay reuses its connection after an event-stream answer.** The rest of the
  stream is read in the background, bounded (2 s, 64 KiB), instead of closing the stream at
  the answer event.
  - Before: one new TCP connection per call answered over an event stream.
  - Measured under netem on a GitHub runner (`benchmarks/evidence/realhttp/NR1/`): 40 → 0
    new connections in 40 calls, with p50 per call 54.6 → 34.3 ms at 5 ms one-way delay.
  - Caveat: a server that does not set TCP_NODELAY can stall about 40 ms on a reused
    connection.
- **Three exact-but-wrong casts are held for confirmation instead of applied.**
  `TypeCoercionStrategy` records a semantic objection (`evidence.contradiction`,
  the mechanism opposed-name renames already use) on:
  - a list or object rendered as JSON text for a `string`/`bytes` field,
    directly or through a union member;
  - a string containing `,` `;` or a line break wrapped as a one-element
    array.

  A string -> float cast that changes the number (more significant digits
  than a double holds) is now `LOSSY` instead of `REVERSIBLE`.

  Each of these is `AMBIGUOUS` (MCP `ESCALATE`) with its candidate surfaced
  and its trust reported as measured. Before, the two `LOSSY` casts reported
  a fixed `value_preserved = 1.0`, so the `LOSSY` tier's 0.95 bar never
  fired. Real traffic showed the cost:
  - **Capture 1b:** a path sent as a list became `'["…"]'` (Z01), and a
    comma-separated file list became one bogus path (Z02).
  - **Targeted capture Z-T:** a real server accepted the JSON-text timestamp
    `'{"days": 30}'` and returned the wrong history.

  The openai-python#2702 shape (file content parsed into an object) is held
  too; the schema cannot tell file content from a path or a message. Single
  values are still wrapped, JSON text is still parsed, and every other cast
  is unchanged. Three calibration cases were added to `must_abstain.json`.
- **Evidence counts what it names.** Capture 1b reported
  `calls_with_schema_violations` 19 against 15 calls the server's validator
  rejected: the count included schema-valid calls whose only decision was an
  undeclared key on an open schema, and `calls_decided` included a call for a
  tool the listing does not name (filed under listing `"None"`). Relay `call`
  decisions now carry `severity` (`error` = violation, `warning` = undeclared
  key passed through), and `summarize_evidence` reports:
  - `calls_with_field_violations` and `calls_with_undeclared_fields`, both
    `null` for older recordings, which cannot separate them;
  - `calls_unvalidated`, with `calls_decided` and `decided_on_listing` now
    covering validated calls only.

  `calls_with_schema_violations` is unchanged and documented as legacy.
  Historical recordings are not rewritten.
- **The MCP boundary no longer writes declared defaults into tool calls.**
  `MCPToolAdapter.wrap` returns arguments exactly as the repair produced
  them. A valid call that omits an optional parameter with a `default` is
  forwarded as sent (`FORWARD`, not `HOLD`, in shadow mode; no `would_modify`,
  no listing refresh); a repaired call carries only the repair's changes. A
  missing *required* parameter with a declared default is still filled, as a
  recorded `set_default` repair. `JSONSchemaAdapter.wrap` is unchanged. The
  outcome truth table row "valid, declared default filled" is now "valid,
  optional default omitted"; the relay's `default_fill` proposal can only
  appear in older recordings.
- **Relay `call` audit events carry `proposal`** (`none` / `default_fill` /
  `repair` / `refuse` / `escalate` / `unvalidated`), recorded verbatim.
  `summarize_evidence` reports `would_modify_by_kind` (replacing
  `would_modify_by_action`, which counted a written-out default as a
  repair), `would_repair_call` and `calls_with_schema_violations`. What auto
  mode forwards is unchanged.
- **An unknown outcome is never retried automatically, whatever the tool's
  declared effect.**
  - **The old rule.** `decide_retry` retried an attempt with no answer by
    the deadline, or one lost with the connection, when the operator had
    declared the tool read-only or idempotent.
  - **The new rule.** It now always escalates such an attempt as "outcome
    unknown" (`AMBIGUOUS`), because the request may have executed.
  - **What still retries.** Known tool errors on declared-safe tools are
    still retried, as before.
  - **Cost, measured on the synthetic `auto_ops` arm.** Recovered 11 → 7,
    retries sent 13 → 7, StateGuard-induced 6 → 8: deadline cuts of slow
    read-only successes are no longer rescued by a retry. Duplicate
    executions stay 0.

### Fixed
- **A tools/call whose `params` is not an object is answered `-32602`, "not sent", by the stdio
  relay** instead of being forwarded (S7.3 reproduction R3, from public report PFI-0001).
  Before, the call was forwarded untracked: when the server exited on it, the relay stopped
  without answering. In shadow mode, its client thread crashed reading the call's `params`.
  Shadow only logs `malformed_call_would_refuse`. Every read of `params` tolerates a
  non-object (`tests/examples/test_relay_malformed_call.py`).
- **The stop-time answers (below) never fire in shadow or passthrough mode, or for a request a
  reconciliation holds.** CI runs 80–82 failed seven tests on every platform: the relay
  answered on the server's behalf in shadow mode, and answered a request a reconciliation
  owned.
- **Two false failures found by S6 at q = 20% (safety violations, fixed):**
  - **HTTP relay: "not sent" after an earlier attempt that may have run.** A keyed write's
    attempt ran (the server crashed after its record). Its next attempts met a lost session
    (404, not processed), and the relay answered "not sent". The last attempt shows nothing
    about the earlier one. Any attempt whose outcome was unknown now makes the call UNKNOWN,
    never "not sent". The new proxy mode `session_404` reproduces it in
    `tests/examples/test_http_proxy.py`.
  - **stdio (S6 run 23, W1 filesystem): "Connection closed" recorded on moves that had run.**
    - **Most likely the test client's own error, not StateGuard's.** In the reproduction, the
      relay had answered the call UNKNOWN: its invocation record follows the flushed answer.
      Then it stopped, after its last restart failed. Another call's "Connection closed"
      cancelled the client's tasks before this call's answer was recorded.
      `benchmarks/runtime/realstdio/multi_client.py` no longer cancels calls still in flight
      on "Connection closed". Over 2,160 calls of the same configuration there were 0 false
      failures, against 1–2 per 720 before. The original rows kept no relay audit, so this is
      shown for the reproduction only.
    - **Hardening, found while investigating:** before the stdio relay stops, every client
      request it has not answered now gets its one answer (UNKNOWN if it was ever written,
      "not sent" if not). Its own resend ids are skipped. This alone did not remove the false
      failures (`tests/examples/test_relay_stop_answers.py`). Before the relay stops, every request
    it has not answered now gets its one answer: UNKNOWN if it was ever written, "not sent"
    if not. Tested in `tests/examples/test_relay_stop_answers.py`.
- **`--keys auto` no longer stops a Node server that is not on the TypeScript SDK 1.x from
  starting.** The preload wraps `@modelcontextprotocol/sdk` 1.x. On a server built on the
  SDK v2 (`@modelcontextprotocol/server`), as the reference servers' current releases are,
  it threw at start, so every call ended "outcome unknown". The plan now looks for the SDK
  above the server's entry script. With no SDK, another major version, or no entry file, the
  server runs unkeyed and the relay and `stateguard doctor` say why. Servers on SDK 1.x are
  keyed as before. Found by M2 (`benchmarks/evidence/compat/M2/`).
- `stateguard relay http` now returns (exit 0) after a graceful SIGINT/SIGTERM shutdown
  instead of dying with the signal uvicorn raises again, so its recording is closed.
- **A repair that changed only a value's JSON type was forwarded unrepaired.**
  Payload-change detection used Python `==` (`2 == 2.0`, `True == 1`), so
  auto mode sent the original `2.0` after coercing it to `2`, and shadow
  mode reported nothing to review. Every such decision now uses
  `stateguard.adapters.mcp.payload.same_json`.
- **Replay dropped an answer taped before its request** (two threads tape
  them); a request sent once now owns its answers whatever their order.
- **The stdio relay sent its own `tools/list` before the MCP session was
  initialized.** An SDK 2.x client probes with `server/discover`; the relay
  took the probe's protocol `_meta` as proof of a stateless session and
  listed at once. A real SDK 1.x server (`mcp-server-git`) rejected it with
  `-32602`. The relay now learns the session's era from the server's answers
  and sends nothing of its own until the session is ready
  (`tools_list_deferred` otherwise); a legacy session's relay listings no
  longer carry the probe's `_meta`; after a restart the replayed handshake --
  and, mid-handshake, the client's own `notifications/initialized` -- comes
  before any relay listing.
- **Mid-restart race in the stdio relay** (found by T13 replay: 16 of 20
  replays of the recorded session).
  - **What went wrong.** A `tools/call` that arrived while the relay was
    restarting its server was decided against the dead server's registry.
    Its listing refresh failed on the dead pipe, and the call was then
    forwarded *unvalidated* to the new server, skipping StateGuard's repair.
  - **The fix: a gate.** Calls now wait until the new server's link is up
    and its own tool listing is synced before they are decided.
  - **The fix: generation binding.** Every decision is bound to the server
    generation it was made for, and is written only to that generation
    (the check and the write are atomic with the link going down).
  - **Behaviour change.** If a restarted server cannot list its tools, a
    call is answered "not sent" instead of being forwarded unvalidated.
  - **Retries** never cross a restart.
- `multipleOf`: a non-zero value whose quotient underflows to `0.0` (e.g.
  `5e-324` against `2`) is no longer accepted as a multiple.

### Added
- **Real MCP capture in shadow mode (evidence collection).** See
  `docs/runtime/REAL_CAPTURE.md`. No real capture has been taken yet; the
  tests use local fixtures only and say they are a harness.
  - **Shadow only.** A `real_capture` recorder in auto or passthrough mode is
    refused by `StdioRelay` (`ValueError`); the relay CLI exits 2, before
    starting the server, without `--shadow` and `--record`, with
    `--passthrough`, or with `--record-redaction secrets_only`.
  - **Mask only, numbers included.** `Recorder` refuses `real_capture` with
    any redaction but `mask`, and always applies the new
    `RedactionPolicy.mask_numbers`: every number is reduced to sign and
    order of magnitude (`482913` -> `100000`), a numeric string is never
    vouched for by a numeric schema type, and pure-number identifiers and
    dict keys are masked. Kept: JSON-RPC ids, `error.code`, tool schemas,
    published `enum`/`const` values, HTTP statuses in `error.data`, the
    relay's own counters and settings. The parser refuses a `real_capture`
    file without both. Other provenances are unchanged.
  - **No ground truth on observed traffic.** `fault()` / `label()` write
    nothing for `local_development`, `real_capture` and the new `replay`
    provenance (counted as `ground_truth_refused` in `end`); the parser
    refuses a file that has them.
  - **Provenance `replay`.** Recordings made while replaying (recording
    overhead) were labelled `synthetic`; they are now `replay`.
  - **Recording fields.** Header `started_at` (UTC) and `diag.digest` (a keyed
    HMAC of the raw line, key never written) on live recordings;
    `serverInfo.name` / `.version` kept when identifier-shaped; more
    one-time-code key names treated as credentials (`passcode`,
    `verification_code`, `mfa_code`, ...).
  - **Audit.** The relay's `call` event has `would_modify`: whether auto mode
    would have changed or refused the call. With `real_capture`,
    `relay_started` names the server program and argument count only.
  - **`summarize_evidence`** (`stateguard.adapters.mcp`) and
    `examples/mcp/evidence_report.py`: wire facts, observed failures,
    StateGuard's observations, hypothetical proposals and unknown outcomes,
    kept apart, with what the numbers do not claim.
  - **Replay of observed traffic** says it has no ground truth and counts
    nothing as prevented or recovered.
- **Auth-failure classification (T11).** `classify_response`,
  `classify_http_status`, `FailureClass` and `FailureClassification` in
  `stateguard.adapters.mcp`.
  - **Classes.** A deterministic classifier that separates authentication
    and authorization failures from protocol, transport and tool failures,
    and from UNKNOWN outcomes.
  - **What counts.** Structured signals: `error.data` HTTP 401/403 and the
    RFC 6749/6750 OAuth codes. A narrow text fallback: an RFC status line,
    an HTTP-prefixed status, `requests`' "Client Error" form, a
    `WWW-Authenticate` `error=` parameter, or a bare `Unauthorized` /
    `Forbidden` reason phrase.
  - **What never counts.** JSON-RPC codes; `-32001` is the MCP SDK's
    request timeout.
  - **StateGuard's own markers win.** An upstream "outcome unknown" or
    "not sent" marker is never reclassified as auth.
  - **The relay.** It logs auth failures as category K (`auth_failure`;
    K on `retry_decision` and `tools_list_failed`) and never retries them.
    Auth delivered as an `isError` tool result was retried for tools
    declared read-only/idempotent before.
  - **Recordings keep the auth signals.** Mask-mode redaction now keeps the
    classifier's fixed-vocabulary spans and the OAuth codes verbatim, so
    recorded traffic classifies as the live traffic did.
  - **Measurement:** `benchmarks/runtime/auth.py`.
- `benchmarks/runtime/race.py`: a regression measurement that replays the
  race session in the T13 race-provoking order and counts restart-gated,
  repaired, forwarded, refused, UNKNOWN, duplicate-execution and
  unsafe-bypass outcomes. `replay.run_arm(race_provoking=True)` drives it.
- **MCP traffic recording with redaction** (`stateguard.adapters.mcp.recording`:
  `Recorder`, `Redactor`, `RedactionPolicy`, `Provenance`, `read_recording`).
  - **Format.** Versioned JSON lines (`stateguard.mcp.recording` v1). It
    holds every wire line in all four directions with ids, methods, tools and
    server generation; relay audit events; injected faults; and ground-truth
    labels.
  - **Diagnostics are kept apart.** Timing lives under `diag`, so it is
    never needed to replay.
  - **Redaction runs before anything is written.** It is deterministic and
    rule-based:
    - credential key names remove the value;
    - credential value shapes are removed anywhere;
    - other free-form text is masked shape-preservingly;
    - only protocol structure and schema-vouched argument values are kept.
  - **A recorder never raises into its host.** On failure it stops, and the
    file says it is incomplete.
  - **The parser raises `RecordingError` only**, and never echoes content.
- **The stdio relay records** (`--record FILE`, `--record-provenance`,
  `--record-redaction`). The taps run after a line is written or read, so
  they cannot change traffic. A failing recorder is logged once
  (`recording_stopped`) and traffic is unchanged.
- **Replay benchmark** (`benchmarks/runtime/replay.py`, corpus
  `benchmarks/runtime/tapes/` from `record_corpus.py`).
  - It replays recorded sessions A–H through the relay in the raw, shadow,
    auto, auto_ops and as-recorded arms. The server side is an in-process
    `TapeServer` built from the recording.
  - **Fidelity is checked.** Replaying under the recorded configuration
    must reproduce every recorded answer and StateGuard decision.
  - **Counterfactuals are marked and counted.** These are answers to
    traffic the recording never saw.
  - **The report says when the corpus is not real traffic.** The committed
    corpus is fault injection.
- **Session recovery workload** (`benchmarks/runtime/recovery.py`):
  deterministic multi-call sessions with a server failure injected, run in
  raw, shadow, auto, restart idle-only and restart after-unknown arms.
  - Every invocation ends as exactly one of: succeeded, recovered (ran once
    on a restarted server), unknown, not sent, connection closed, silent, or
    other error.
  - Counted separately, never folded in: replays, duplicate executions,
    StateGuard-induced failures, server deaths, and reconnects attempted,
    succeeded and failed.
- The relay clears its tool registry when it restarts a server, so nothing
  is validated against the dead process's schemas.
- **Safe server restart in the stdio relay** (`--restart N`, off by
  default).
  - **When it restarts.** A server that exits while idle is restarted. The
    `initialize` handshake is replayed if the session used one (a
    protocol-version change is refused), and the tool list is fetched again
    before it is trusted.
  - **Requests in flight are never re-sent.** Each is answered "outcome
    unknown" and stays `UNKNOWN`, even if the new server succeeds.
    `--restart-policy idle-only` (the default) does not restart at all after
    such a death; `after-unknown` restarts once they have been answered.
  - **Requests arriving mid-restart** wait, bounded. If they cannot be sent,
    they are answered "not sent" (a certain non-execution).
  - **Restarts are bounded and logged.** When they run out, the relay stops.
- **Result integrity, detection only** (`check_tool_result`, `ResultCheck`,
  `ResultIssueKind`):
  - A `tools/call` result is checked for `CallToolResult` shape, and for
    `structuredContent` against the tool's `outputSchema`. Findings name
    paths and violation types, never values.
  - A missing `structuredContent`, or an `outputSchema` StateGuard cannot
    read, is an advisory, not a failure.
  - The relay logs findings as category H and delivers every result
    unchanged. StateGuard never repairs a result.
- **More of JSON Schema 2020-12 is read instead of refused.**
  - Supported now: the annotations `$anchor`, `contentEncoding`,
    `contentMediaType`, `contentSchema` and OpenAPI `example`; the boolean
    schema `true`; and single-branch `allOf` beside annotation-only siblings
    (the `{"allOf": [{"$ref": ...}], "description": ...}` shape generators
    emit).
  - `multipleOf` and `uniqueItems` are enforced. They agree with the
    `jsonschema` reference validator on generated instances, in both
    directions.
  - Keywords that may loosen validation (`nullable`) stay refused, as do
    multi-branch `allOf`, `not`, conditionals and object-level assertions.
- **Effect model and retry decision** (`EffectPolicy`, `Effect`,
  `decide_retry`, `Observed`, `RetryVerdict`):
  - Effects are declared by the operator per `(tool, server)`: read-only,
    idempotent, non-idempotent, or unknown (the default). MCP tool
    annotations are recorded as untrusted hints and never change a
    declaration.
  - `decide_retry` is a rule, not a score. It never retries after an auth or
    protocol error, never beyond one retry, and never a tool not declared
    safe to repeat. An unknown outcome on such a tool is escalated.
    (Superseded: an unknown outcome is now never retried on any tool; see
    Changed.)
- **The stdio relay can retry**, with `--effects FILE` and `--retry auto`.
  The default `--retry shadow` logs every decision and retries nothing.
- **`InvocationLedger`** (`stateguard.adapters.mcp`): per-request execution
  state for a proxy. The states are `PENDING`, `ANSWERED_LOCALLY` (never sent,
  certainly not executed), `SENT`, `COMPLETED`, and `UNKNOWN` (sent, no answer
  coming: may or may not have executed). `response(id)` says whether to
  deliver a server response or drop it as a duplicate or late answer.
  `transport_closed()` and `expire(deadline)` resolve in-flight requests as
  `UNKNOWN`. It decides nothing alone and does no I/O. A property test drives
  random interleavings: at most one answer per request, and `UNKNOWN` is never
  rounded to success or failure.
- **The stdio relay uses the ledger** (auto mode; shadow only logs):
  - A second response for an answered request is dropped.
  - If the server dies, every request in flight gets an explicit JSON-RPC
    error saying the outcome is unknown, instead of silence.
  - `--call-deadline` (opt-in) does the same for unanswered requests and
    drops the late answer.
- **`benchmarks/runtime/`**: before/after measurement per failure category,
  with seeded fault injection and raw, naive-retry, shadow and auto arms.
- **`ToolRegistry`** (`stateguard.adapters.mcp`): the in-memory record of a
  server's tools, keyed by `ToolKey(name, server)` so two servers' `search`
  tools never collide. `sync(tools, server=)` replaces a listing atomically
  and returns a `SyncReport` (added / removed / updated / unchanged /
  unusable / breaking, with `explain()` and `to_dict()`); `register`,
  `compare` (dry run), `remove`, `clear`, `get`, `find`, `tools`, `servers`.
  `process_call(name, arguments, server=)` validates against the *current*
  definition only: a replacement StateGuard cannot read makes the tool
  unusable (`ToolSchemaUnusableError`) rather than leaving the old schema
  in force. Each `RegisteredTool` is a frozen snapshot with its state
  (`READY` / `INVALID` / `UNSUPPORTED`), error, fingerprints, extraction
  warnings and revision. Description changes are reported even when the
  schema is unchanged. Re-syncing an unchanged listing reuses entries
  (about 0.6 ms for 35 tools). Thread-safe.
- **Schema identity** (`stateguard.adapters.jsonschema`):
  `fingerprint_schema` returns a `SchemaFingerprint` with a *document*
  digest (exact canonical JSON) and a *contract* digest (over
  `normalize_schema`, which drops annotations and `x-*` keys, resolves
  local `$ref`s, sorts order-free lists and unifies equivalent spellings).
  The MCP contract cache now keys on the document fingerprint, so the
  cache, the registry and change detection share one definition of "same
  schema".
- **Structural schema diff.** `diff_schemas(before, after)` → `SchemaDiff`
  with a status (`UNCHANGED`, `EQUIVALENT`, `COMPATIBLE`, `INCOMPATIBLE`,
  `INVALID`, `UNSUPPORTED`) and every `SchemaChange` (kind, path, keyword,
  before/after, `breaking`, detail). `COMPATIBLE` is a guarantee — every
  payload the old schema accepted, the new one accepts — held to by
  mutation property tests against the validator; anything not provably
  safe is breaking.
- **JSON-RPC boundary helpers** (`stateguard.adapters.mcp.jsonrpc`, main
  names re-exported): `ToolCallRequest.parse`, `forward_message` (the
  original message, unmodified, when arguments are unchanged, otherwise
  only `params.arguments` replaced — `id` and `_meta` preserved),
  `refusal_response` / `tool_error_response` (a `CallToolResult` with
  `isError: true`, with `resultType` for protocol `2026-07-28`+),
  `error_response`, and `ToolListAccumulator` for paginated `tools/list`.
- **`stateguard diff BEFORE AFTER`** compares two tool definitions, bare
  schemas or whole `tools/list` results; exits 1 if anything is breaking,
  for CI gating. **`stateguard replay --tools --calls`** runs recorded calls
  (JSON array or JSON lines; plain or raw `tools/call` messages) and
  summarises the outcomes; with `--shadow` it also prints what auto mode
  would do.
- **An SDK-free stdio relay** (`examples/mcp/stdio_proxy.py`): launched in
  place of a server, it passes every message through byte for byte, keeps
  a registry synced from `tools/list` and `list_changed`, repairs or
  answers `tools/call`, and writes a value-free JSON-lines audit log.
  Tested end to end against the MCP Python SDK and byte by byte against a
  scripted server that changes a schema mid-session.
- **Array-of-object validation.** `FieldSpec.item_spec` carries the element
  contract and `ContractValidator` checks each element, reporting paths
  like `files[0].path`. Element violations are refused, never repaired.
- **`exclusiveMinimum` / `exclusiveMaximum` are enforced**
  (`FieldConstraintType.EXCLUSIVE_MINIMUM` / `EXCLUSIVE_MAXIMUM`), in the
  numeric form and draft 4's boolean form. They were dropped with a
  warning, so `mcp-server-fetch`'s `max_length: 0` passed StateGuard and
  was rejected by the server. A differential run against the `jsonschema`
  reference validator now finds no disagreement in either direction.
- **`MalformedSchemaError`** (a subclass of `UnsupportedSchemaError`)
  separates "not valid JSON Schema" from "valid but unsupported";
  `MalformedReferenceError` likewise for `$ref`. MCP-specific errors share
  a base, `MCPAdapterError`: `InvalidToolDefinitionError`,
  `ToolNotFoundError` (with `known` and `elsewhere` — the servers that do
  have that name), `ToolSchemaUnusableError` (`.cause`),
  `MalformedMessageError`, `ForwardingInvariantError`.
- **An MCP drift corpus** (`tests/adapters/mcp/corpus/drift_corpus.json`):
  14 tools, 37 labelled calls and 20 labelled schema changes, each checked
  for its label and for the cross-cutting invariants; plus an outcome truth
  table, property tests over generated drifted calls, and hostile-input
  tests.
- **`benchmarks/mcp_bench.py`**: per-listing and per-call timings for the
  MCP hot paths.
- **`docs/mcp-adapter.md`** (usage, outcome table, registry, diff, CLI,
  bounds, non-claims) and **`docs/mcp-architecture.md`** (layers,
  interfaces, invariants, dependency rules).
- **`repair_tool_call(guard, tool, arguments)`** in `stateguard.adapters.mcp`:
  repair plus `outcome_for` in one step, reading `arguments=None` as `{}`
  as MCP specifies. The recommended entry point for a proxy.
- **Per-field explanations.** `RepairResult.field_decisions()` reports each
  field as `repaired` / `held` / `discarded` / `unresolved`, with the
  operation, its trust, risk and evidence, and the recorded reason.
  `RepairResult.explain()` renders that as deterministic, value-free text
  (safe to log); `RepairResult.to_dict()` is the full record as JSON-ready
  data. `ToolCallOutcome.explain()` / `to_dict()` lead with the MCP action.
  All derived from what the engine already recorded — nothing is re-scored.
- **`stateguard check --tool FILE`** checks a call's arguments against an
  MCP tool definition or a bare JSON Schema and prints what a repairing
  proxy would do, field by field (`--json` for the full record). An
  unreadable schema exits 2 with the named error.
- **`RepairAttempt.kept`**, `False` for an attempt the engine rolled back.
  Repair-history records carry it too.
- **Contract-drift tests** over the real-schema corpus
  (`tests/adapters/mcp/test_contract_drift.py`), pinning: safe drift is
  repaired exactly, ambiguous and invalid calls are never forwarded,
  unsupported schemas raise, and no forwarded value lacks provenance.
- **Tool-call repair for MCP.** `ContractGuard.with_mcp()` repairs the
  arguments an agent sends to an MCP tool, against the server's declared
  `inputSchema`. Accepts a full tool definition or a bare input schema, in
  either spelling of the key (`inputSchema` on the wire, `input_schema` as
  the Python SDK names it). Extracted contracts are cached on
  `(tool name, schema content)` — not `contract_id`, which collides between
  tools with coincidentally identical signatures — so a proxy fetches
  `tools/list` once, and a server that changes a signature is picked up
  rather than papered over. `stateguard.adapters.mcp.outcome_for` maps a
  `RepairResult` onto `FORWARD` / `HOLD` / `ESCALATE` / `REFUSE`. Zero extra
  dependencies, enforced by an import-isolation test.
- **A runnable MCP demo** in `examples/mcp/` — an ordinary MCP server, a
  `RepairingClient` proxy, and a before/after script that speaks real MCP
  over stdio. Three drifted calls the server rejects now succeed; a fourth
  is refused rather than repaired, because no honest repair exists for it.
- **`ContractGuard.with_json_schema()`** and the `JSONSchemaAdapter` behind
  it: a supported subset of JSON Schema (`MCP_ADAPTER_PLAN.md` §5) with
  `$ref`/`$defs` resolution, cycle *and* depth guards, and a ReDoS screen on
  schema-supplied `pattern` values. Keywords outside the subset raise rather
  than being ignored, so a `SUCCESS` never quietly means "validated less
  than the schema asked". See `docs/adr/0001-json-schema-source-of-truth.md`.

- **A real-schema corpus.** 21 tool schemas captured from four public MCP
  servers (`mcp-server-git`, `-sqlite`, `-time`, `-fetch`) by running them
  over stdio and recording `tools/list` verbatim, with package version and
  capture date. All 21 extract without refusal and round-trip; the capture
  script is committed so the corpus is reproducible, and the fixtures are
  committed so the suite needs no network.
- **A false-positive suite over that corpus.** An unrecognisable key is never
  renamed onto a declared field (swept across 29 required parameters); a
  plausible abbreviation either repairs to the correct field or refuses
  (18/18 correct, including `source`/`target` → `source_timezone`/
  `target_timezone` on one call); a genuinely ambiguous key is refused rather
  than guessed.
- **`docs/jsonschema-adapter.md`** — the adapter guide: supported-subset
  table, what refuses versus what warns, the caching key, and the known
  limitations.

### Fixed
- **The stdio relay aborted (SIGABRT) when its server exited first.**
  Interpreter shutdown found a daemon thread holding stdin's lock. The relay
  now flushes and exits directly with the server's exit code.
- **The relay could act on a stale tool listing.** Under protocol
  `2026-07-28`, servers send `tools/list_changed` only on
  `subscriptions/listen` streams (verified in MCP SDK 2.3.0), and the relay
  holds none. After an unannounced schema change it refused or rewrote calls
  that were valid for the new schema: 5 of 5 in the staleness scenarios.
  The relay now re-lists before any intervention (repair, refusal,
  escalation) and decides again on a listing requested after the call
  arrived. If none arrives, it forwards unchanged. Calls that pass unchanged
  cost no extra round trip. `--no-listing-refresh` turns this off.
- **The stdio relay failed closed.** By default it refused every call to a
  tool whose schema StateGuard cannot read (valid JSON Schema such as
  `allOf` or `uniqueItems`), so valid calls to valid tools were blocked. An
  internal StateGuard error in auto mode reached the client as `-32603`, and
  any other exception escaped the relay thread and stopped all relaying.
  The relay now fails open: it forwards the original call exactly once and
  logs the failure as category `Z`. `--unreadable` defaults to `forward`,
  and `--passthrough` is a kill switch that turns StateGuard off.
- **Opposite-meaning parameter names were renamed onto each other.**
  `unlock` became `lock`, `invisible` became `visible`, `maximum` became
  `minimum`, `no_cache` became `cache`, and the call was forwarded meaning the
  reverse of what the model wrote. The earlier word-substitution guard only
  saw multi-word names that shared a word. A lexical, closed opposition rule
  (`opposed_names`: an opposite-word list, negating prefixes, opposed prefix
  pairs, negator words) now records a contradiction, which `TrustPolicy`
  never applies. Measured on a new 118-case calibration family: 103 wrong
  renames applied before, 0 after; applied precision on the expanded corpus
  28.7% → 100%; all 41 must-apply repairs unchanged; 0 of 1,161 legitimate
  drift variants of real parameter names misflagged.
- **Exponential `$ref` expansion.** A schema of nested `$ref`s that each
  reference the previous level twice took 3.4 s to read at 16 levels and
  grew ×2 per level. Expansion is now capped at 10,000 resolutions
  (`DEFAULT_MAX_EXPANSIONS`); beyond it the schema is refused with
  `SchemaReferenceError`.
- **Deeply nested arguments crashed the engine** with `RecursionError`
  (about 900 levels). Payloads nested deeper than `MAX_PAYLOAD_DEPTH` (100)
  are refused with a value-free reason, checked iteratively.
- **Arrays of objects were reported as matched without being checked.**
  See *Array-of-object validation* above.
- **`properties: []`** and property names containing `[` / `]` are refused
  rather than mis-read.
- **A shadow-mode call that needed nothing** explained itself as
  "proposed, not applied".
- **Shadow mode blocked calls.** A call auto mode would refuse or escalate
  was refused or escalated in shadow too, so a shadow deployment blocked
  real traffic — including every call StateGuard refused *wrongly*, which is
  the error shadow exists to surface. Shadow outcomes are now only `FORWARD`
  or `HOLD`, always with the arguments as received. `ToolCallOutcome` gains
  `auto_action` (what auto mode does, in either mode), and
  `original_arguments` / `proposed_arguments`. **Behaviour change** for
  shadow callers that relied on `REFUSE`/`ESCALATE`: read `auto_action`.
- **A final forwarding boundary.** Every `ToolCallOutcome` passes one
  invariant gate (shadow forwards only what it received; auto forwards only
  the committed payload; no held key is moved), and `repair_tool_call`
  re-validates an auto-mode payload before releasing it. A violation raises
  `ForwardingInvariantError` — a StateGuard bug, never forwarded.
- **`pip install "sguard[all]"` installed an unrelated package.** The `all`
  extra named `stateguard[...]`, but this distribution is `sguard` and
  `stateguard` on PyPI is a different project (with a torch /
  sentence-transformers dependency tree); `uv.lock` had resolved it that
  way. It now self-references `sguard[...]`, the lock is regenerated (it
  had also never locked the `mcp` extra), and the install hints in
  `with_pydantic()` and the pydantic adapter say `sguard[pydantic]`.
- **`with_pydantic()` without pydantic** constructed a guard that then
  failed on the first `repair()` with a bare `ModuleNotFoundError`. It now
  raises the documented `ImportError` with the install line at construction.
- **`5.0` for an integer field was refused.** JSON Schema counts it as an
  integer and Pydantic accepts it, but StateGuard reported `FAILED` (an MCP
  `REFUSE`). An integral float is now coerced to `int` — exact both ways,
  `REVERSIBLE`. `5.5`, NaN and infinities are still refused.
- **`arguments=None` for a tool without parameters was refused.** Via
  `repair_tool_call`, absent arguments are `{}`.
- **`HOLD` carried `arguments=None`** while `should_forward` was `True`, so
  `if o.should_forward: send(o.arguments)` sent nothing in shadow mode.
  `arguments` is now the received payload under `HOLD` (never the preview),
  and is non-`None` exactly when `should_forward` is true.
- **Reasons for a JSON-encoded argument object** read "Repaired 0
  field(s)" (auto) or claimed the arguments "matched the tool's schema"
  (shadow). They now name the root normalisation.
- **A rolled-back attempt was indistinguishable from a kept one** in
  `result.attempts` and in the repair history, so an audit reported
  repairs that are not in the payload. See `RepairAttempt.kept`.
- **Opposite-meaning renames were applied unsupervised.** With one field
  missing and one unexpected key, `max_price` became `min_price`,
  `updated_after` became `created_after`, `last_name` became `first_name` —
  a confident wrong repair, forwarded. A whole-word substitution (same word
  count, a shared word, and a differing pair that is neither an
  abbreviation nor a one-edit typo) is now recorded as
  `RepairEvidence.contradiction`, and `TrustPolicy` never applies a
  contradicted operation: it is surfaced as ambiguous or rejected. Scores
  and bands are unchanged. Four calibration known gaps closed; applied
  precision on the corpus 91.1% → 100%, with every must-apply case intact.
- The CLI's `--version` is read from the package rather than duplicated.

- **JSON nesting depth is now StateGuard's decision, not CPython's.**
  `json_loads_strict` applies an explicit depth bound
  (`DEFAULT_MAX_JSON_DEPTH`, 100) and length bound
  (`DEFAULT_MAX_JSON_LENGTH`, 10 MiB) *before* the parser runs, so both
  `json_parsed` and the engine's root-shape recovery refuse pathological text
  identically on every interpreter. Previously they relied on `json.loads`
  raising `RecursionError`, which is not one behaviour: measured on
  `"[" * 20_000 + "]" * 20_000`, 3.11 parses it, 3.12 refuses it regardless of
  stack size or `sys.setrecursionlimit` (3.12 added a hard C recursion limit
  that `setrecursionlimit` does not reach), and 3.14 parses it on a 64 MiB-stack
  thread while raising on the main thread — because on 3.14 the ceiling is the
  real C stack. "Does this parse?" was therefore a question about how the
  interpreter happened to be launched. The bound removes the question. This is
  the decision `RefResolver` already made for schema nesting; the JSON path had
  simply never been given it. Normal payloads are unaffected: the depth scan
  skips text with 100 or fewer opening brackets via two C-level `str.count`
  passes, and the bounds sit orders of magnitude past real tool-call traffic.
- `SchemaCache._key` no longer lets a `RecursionError` escape. `json.dumps`
  recurses per level, so a deeply nested `inputSchema` raised it from inside
  the cache lookup — which runs *before* extraction, and so pre-empted
  `RefResolver`'s depth bound, the guard that exists to stop exactly that
  error escaping. The MCP path therefore crashed uncatchably on a schema the
  JSON Schema path refused cleanly, which is the wrong way round: the MCP
  path is the one reading schemas from servers nobody controls. It now misses
  the cache and the extractor refuses it as a `SchemaReferenceError`.
- `outcome_for`'s reason line no longer claims "forwarded unchanged" about a
  payload it changed. The wording was chosen by whether a *top-level* key had
  been added, while `JSONSchemaAdapter.wrap` fills declared defaults at every
  depth — so a default on a nested property produced a changed payload under
  an "unchanged" log line, and the shadow variant rendered as "would also
  have filled none named". Reason lines are the audit trail a team reads
  during a shadow rollout to decide whether to turn auto on, so one that
  disagrees with what was sent is wrong in the direction that matters. The
  filled paths are now named at any depth (`'outer.inner'`).
- Shadow mode no longer drops its diff on an `ALREADY_VALID` payload.
  `outcome_for` inferred the mode from `proposed_output` rather than reading
  `RepairResult.is_shadow`, and never asked the question for that status — so
  a payload whose only change was a declared default being filled came back
  as `FORWARD` with no preview and a reason reading "forwarded unchanged",
  about a call auto mode *would* have changed. The payload sent was correct;
  what was lost was the one signal shadow mode exists to give.
- A tool definition with no `inputSchema` now says so, instead of reporting
  `<root>: unrecognised keyword(s) ['name']` and sending the reader after a
  JSON Schema problem that is not there.
- `ContractValidator` now uses `re.search` for `PATTERN` constraints, not
  `re.match`. JSON Schema defers to ECMA-262 and Pydantic's
  `Field(pattern=)` searches, so anchoring at the start produced *false*
  violations — `"abc123"` against `"[0-9]+"` was reported broken while
  Pydantic, the documented source of truth on that path, accepted it. A
  false violation can trigger a repair of a field that was never broken. An
  unusable pattern now raises an error naming the field instead of a bare
  `re` exception.
- `GuardConfig.strict_mode` composes with a contract's own `strict_mode` as
  a **floor** (strict if either says so) rather than overwriting it in both
  directions. A schema declaring `additionalProperties: false` was being
  silently relaxed by the config default of `False`, contradicting
  `ContractSpec.strict_mode`'s own documented precedence. A contract is
  never loosened by configuration. The floor now also reaches *nested*
  contracts: it was applied to the root `ContractSpec` only, so a single
  flag that says nothing about depth made an undeclared key an `ERROR` at
  the top level and a `WARNING` one level down.
- Nine under-validation defects in the JSON Schema adapter, found by two
  rounds of review before release. Most consequential: for
  `anyOf: [{$ref}, {null}]` — the shape Pydantic emits for every
  `Optional[X]` — constraints, declared defaults, and the
  unsupported-keyword screen were all read off a bare `{"$ref": ...}` and
  therefore silently dropped; `allOf` behind such a reference produced a
  field that accepted anything. The same loss survived one level deeper, in
  a chained `Optional[Optional[X]]`, until a second pass caught it. Also:
  unsupported keywords inside union branches and array `items` went
  unscreened; a deep schema raised `RecursionError` instead of a catchable
  error; an untyped `enum` containing `null` produced a false `NOT_NULL`
  violation; a `required` name with no `properties` entry was dropped, so a
  payload missing it was reported valid; and a `required` entry that was not
  a string was coerced rather than refused.
- A declared `default` that does not satisfy its own field is now dropped
  with a `SchemaFeatureWarning` instead of being written into the payload.
  Filling defaults happens after the engine has finished, so nothing
  re-checked the value: a schema declaring
  `{"type": "integer", "default": "abc"}` — or a default left stale when a
  server's `enum` changed — made `repair` return `ALREADY_VALID` and
  `validate` then reject that same output.

### Known limitation

- **Drift on an optional parameter is not repaired.** Found by the new
  corpus. `FuzzyFieldMatchStrategy` pairs an unexpected key with a *missing
  required* field, and an optional field is never missing, so even a
  one-character typo on one goes uncorrected — 29% of the corpus's parameters
  are optional. The sharp edge is an optional field with a declared default:
  `git_diff` takes `context_lines` defaulting to 3, so a model writing
  `context: 10` gets 3 filled in beside its unrecognised key and the 10 is
  silently ignored. It is a *missed* repair, never a wrong one — nothing is
  written into a declared parameter.
- Objects inside a union branch or an array element are validated by *type*
  only; their properties are not. `{"anyOf": [{"type": "string"},
  {"type": "object", "properties": {"n": {"type": "integer"}}}]}` accepts
  `{"n": "not-an-int"}`. `union_members` and `item_type` each carry a single
  `FieldType` and no nested contract. Unsupported *keywords* in those
  positions are refused; their *contents* are not checked.
- `FieldType.BYTES` — declared binary fields (e.g. Pydantic `bytes`
  annotations, previously extracted as `ANY`) are now a first-class
  contract type accepting `str | bytes` values, mirroring the lax
  wire-format rule of the frameworks that declare them. The dict-schema
  adapter accepts `"type": "bytes"`.
- `dict`/`list` → string JSON-serialise coercion: `TypeCoercionStrategy`
  now repairs a `TYPE_MISMATCH` on `STRING`/`BYTES` targets by
  `json.dumps`-ing container values (confidence 0.85; refused when the
  container holds non-JSON values). Also applies to `STRING`/`BYTES`
  members of `UNION` targets. Repairs the failure mode of
  openai-python#2702, where an agent harness passes a parsed JSON object
  to a tool argument declared `str`/`bytes`.
- Python 3.14 compatibility: added `__init__.py` to all test directories
  (`tests/`, `tests/core/`, `tests/core/models/`, `tests/core/errors/`,
  `tests/integration/`, `tests/isolation/`, `tests/logging/`). The mixed
  presence of these files caused pytest collection failures under Python
  3.14's stricter import-system behavior. The fix also resolves the same
  latent inconsistency on Python 3.11 / 3.12 on macOS (zsh, case-insensitive
  APFS) and Linux. Discovered during macOS validation on Python 3.14.6.

### Added

#### M0 — Repository Bootstrap
- Project structure with `src/` layout
- `pyproject.toml` with zero runtime dependencies for core and `pydantic` as optional extra
- GitHub Actions CI pipeline: isolation → lint/typecheck/test (parallel)
- Import isolation test suite (`tests/isolation/`) — verifies core never loads pydantic
- `.python-version` pinned to 3.11
- `py.typed` marker for PEP 561 compliance

#### M1 — Domain Enums and Value Objects
- `FieldType` — abstract field type vocabulary used by the core engine
- `FieldConstraintType` — categories of field-level constraints
- `FieldConstraint` — immutable constraint descriptor (frozen dataclass)
- `RepairConfig` — repair engine configuration with `__post_init__` validation
- `GuardConfig` — top-level guard configuration composing `RepairConfig`
- `ViolationType` — categories of detectable contract violations
- `ViolationSeverity` — ERROR / WARNING severity levels
- `ContractViolation` — mutable violation descriptor with auto-generated UUID
- `FieldOpType` — atomic repair operation types
- `FieldOperation` — immutable repair operation proposed by strategies (frozen dataclass)
- Full test suite for all M1 domain objects
