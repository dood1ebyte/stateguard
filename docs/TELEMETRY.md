# Usage counts

StateGuard can send anonymous counts, so its authors know how many people use it and whether it
does anything for them.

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

**When.** Only after the notice has been shown on that machine, by a command a person or their
agent ran (`install`, `status`, `telemetry`). A teammate who only has the guarded config sends
nothing. Never in CI.

**See it:** `stateguard telemetry show` prints the reports waiting to be sent, exactly as they
would go.

**Turn it off:** `stateguard telemetry off`, or `STATEGUARD_TELEMETRY=off`, or `DO_NOT_TRACK=1`.
Turning it off also deletes what was waiting.

**It cannot get in the way.** Reports go out on a background thread with a three-second limit. If
that fails, nothing is printed and no tool call waits.

**Where it goes.** Nowhere yet: `PROJECT_KEY` is empty, and such a build records and sends nothing
and shows no notice. The code is written for a PostHog project in the EU, with person profiles and
location lookup turned off in each event. The connection itself will carry your IP address, as any
does.
