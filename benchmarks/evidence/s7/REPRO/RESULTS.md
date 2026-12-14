# S7.3 reproductions: three high-priority public failures, raw against StateGuard

**What this is:** Track A and Track B meet only here, through named controlled reproductions
(PHASE2_PLAN.md §11).
- **The failures:** the three highest-priority ones that are technically reproducible
  (`research/pfi/ANALYSIS.md`), each from a public report.
- **The setup:**
  - each failure is run raw, and behind the stdio relay in the frozen configuration
    (`51f07a5`; no keys, since these servers are not keyed; the tool `wait` is declared
    `read_only`);
  - a raw JSON-RPC client over stdio waits 10 s per case;
  - the servers: `benchmarks/runtime/s7/repro_servers.py`, which are the reference Python SDK
    (mcp 2.3.0), and a plain JSON-RPC server for R2;
  - driver: `benchmarks/runtime/s7/repro.py`.
- **Synthetic and controlled.** These results show only that each failure is reproducible, and
  what the relay does with it. They are not a frequency or a rate.

| Case | Public report | Raw | StateGuard (stdio relay) |
|---|---|---|---|
| R1: ids 1 and "1" in flight together, only id 1 cancelled | PFI-0087 (python-sdk) | **Reproduced:** id 1 answered; **"1" never answered**, so the server cancelled the wrong request | **Both answered.** "1" was not answered by the server; the relay's 2 s deadline resent the declared read, and the resend was answered (`recovered`). |
| R2: the server closes its stdout and keeps running | PFI-0009 (python-sdk) | No answer (the stream ended) | **error -32000, outcome unknown** (the relay saw the server lost and answered the call in flight) |
| R3: a tools/call whose params is not an object | PFI-0001 (python-sdk) | **Reproduced:** no answer in 10 s | Before the fix: **no answer**. After it: **error -32602, "not sent"** (`results_after_fix.json`) |

## What the reproductions changed

- **R3 exposed a StateGuard defect, fixed in S7.3.**
  - Before: the relay forwarded the malformed call untracked; the server exited on it; and the
    relay stopped without answering. In shadow mode, its own client thread crashed reading the
    call's `params`.
  - Now: the relay answers the call `-32602`, "not sent", and never forwards it. Shadow mode
    only logs that it would. Every read of `params` tolerates a non-object.
  - Tests: `tests/examples/test_relay_malformed_call.py`.
- **Capabilities updated in the corpus** (`research/pfi/passes`), with each reproduction named
  as the basis:
  - PFI-0001: **prevents** (R3, after the fix);
  - PFI-0009: **detects** (R2);
  - PFI-0087: **recovers**, for declared reads and keyed calls (R1). A call that cannot be
    resent would end UNKNOWN, surfaced, never a false outcome.

## Not reproduced here (high value, with the reason)

| Public report | Why not |
|---|---|
| PFI-0078 (openai-agents-python: cancelling a run drops sibling calls' finished results) | It is a client framework's own behaviour; no relay sits between the agent and its own tasks. The same pattern was found and fixed in S6's own test client (`154bec3`). |
| PFI-0010 (1 MiB results over event streams) | An SDK client limit, not reachable from a relay. |
| PFI-0060/-0062/-0063 (the memory server's locks between processes) | Needs several server processes writing one file, outside the relays' scope. `--serialize-tools` covers one relay (SER1). |
| PFI-0065 (the SSE client waits forever) | The legacy SSE transport is outside the relays. |
