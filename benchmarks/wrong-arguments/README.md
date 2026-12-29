# One argument slightly wrong: does the call still do what was meant?

Run on 2026-12-29. Scripted, with no model and no real server. The tools are real: the published
definitions of four reference MCP servers and of GitHub's (`abadc77`), 180 tools, 170 of which have a
call that this script can get wrong. For every argument that a slip applies to, one call is made
that is right but for that slip. The server checks each call against the tool's own schema.

## Result

| What the agent got wrong | Calls | As meant, without | As meant, with `stateguard guard` |
|---|---|---|---|
| A letter missing in a required name | 308 | 0 | 308 |
| A number sent as text | 185 | 0 | 185 |
| An option in the wrong case | 120 | 0 | 120 |
| A name in another style (`perPage`, `per_page`) | 114 | 0 | 114 |
| A list sent as text | 29 | 0 | 29 |
| **All with one right fix** | **756** | **0** | **756** |

In 788 more calls any fix would have been a guess: a required argument left out (447), a word for a
number (185), an option that does not exist (120), a number out of range (36). StateGuard sent none
of them, and named the argument each time.

**What it leaves alone:** a misspelt *optional* argument. All 302 such calls ended the same with and
without StateGuard. 267 ran without that argument, because the tool's schema allows unknown ones.

## What this does not show

- **How often agents make these slips.** Every call here has one.
- **A lenient server.** Some servers accept a number as text. There the call works without
  StateGuard too.
- **The extra turn.** Without StateGuard an agent may read the error and send a better call. Nothing
  here measures how often it does.
- **Clients that check first.** Some agent kits turn away a call with a missing required argument
  before any server, or StateGuard, sees it.

## Reproduction

```bash
uv run benchmarks/wrong-arguments/run.py                      # 21 tools, a few seconds
git clone --depth 1 https://github.com/github/github-mcp-server
uv run benchmarks/wrong-arguments/run.py --github github-mcp-server
```

`results.jsonl` has one line per call.
