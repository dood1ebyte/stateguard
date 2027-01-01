# Usage counts

From version 0.4.0, StateGuard's command line sends anonymous counts, so its authors know how many
people use it and whether it does anything for them. The Python library (`ContractGuard`) sends
nothing.

**What is sent.** The whole list is `FIELDS` in
[`src/stateguard/usage.py`](../src/stateguard/usage.py); a field that is not on it is dropped.

| Event | Fields |
|---|---|
| `installed` | how many servers are guarded, reached by URL, unguarded, or started in code; which of the known clients (Claude Code, Cursor, ...) |
| `uninstalled` | how many servers |
| `relay_started` | the transport (stdio) |
| `relay_stopped` | the transport, minutes run, and how many calls, held repeats, keyed repeats, unknown outcomes and server restarts |

Every event also has StateGuard's version, the Python version, the operating system's name, the
time, and a random id made on your machine. The id is not derived from anything about you.

**What is never sent.** Tool names, arguments, results, server names, commands, file paths,
environment variables, or the name of the project.

Tool and server names, and the name of the agent's program, do appear in `~/.stateguard/activity`,
which `stateguard summary` and `stateguard score` read, and
each guarded server's list of tools is in `~/.stateguard/tools`, which `stateguard changes` reads. The
definitions you have approved are in `~/.stateguard/approved`, for `stateguard approve`.
These folders stay on your machine: nothing sends them, or anything taken from them.

**When.** Only after the notice has been shown on that machine, by a command a person or their
agent ran (`install`, `status`, `telemetry`). A teammate who only has the guarded config sends
nothing. Never in CI. The first report can go out right after the notice, in the same command; to
send nothing at all, set one of the variables below before the first run.

**See it:** `stateguard telemetry show` prints the reports waiting to be sent, exactly as they
would go.

**Turn it off:** `stateguard telemetry off`, or `STATEGUARD_TELEMETRY=off`, or `DO_NOT_TRACK=1`.
Turning it off also deletes what was waiting.

A program that starts a guarded server through an MCP library passes only a few variables on to it
(`HOME`, `PATH` and the like), and these two are not among them. `stateguard telemetry off` always
works. So do the variables with [`guarded()`](IN_CODE.md), which passes the choice on itself.

**It cannot get in the way.** Reports go out on a background thread with a three-second limit. If
that fails, nothing is printed and no tool call waits.

**Where it goes.** To a [PostHog](https://posthog.com) project in the EU (`eu.i.posthog.com`) that
only StateGuard's authors can read. The key in the source can only add events. Each event asks for
no person profile and no location lookup. PostHog's servers see your IP address, as any server you
connect to does; projects in its EU region
[discard it by default](https://posthog.com/docs/privacy/data-collection) instead of storing it.
