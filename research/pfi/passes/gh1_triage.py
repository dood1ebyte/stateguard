# ruff: noqa: E501 -- one triage row per line (data)
"""
First GitHub pass (2026-11-27), triage as data: our classification of every issue on the first
result page of each documented query (queries.md, GH-1 to GH-6). Titles are not stored: kept
records carry our own short paraphrase. Run to regenerate corpus.jsonl and the pass log.

    python research/pfi/passes/gh1_triage.py
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
PFI = HERE.parent
NA = "not available"
COLLECTED = "2026-11-27"
REPOS = {
    "py": "modelcontextprotocol/python-sdk",
    "ts": "modelcontextprotocol/typescript-sdk",
    "srv": "modelcontextprotocol/servers",
}
MONTHS = {
    m: i
    for i, m in enumerate(
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1
    )
}

#: Every reviewed issue: (repo, number, labels as shown, state, opened as shown, queries).
REVIEWED = [
    ("py", 3894, "bug v1 v2", "open", "Nov 22, 2026", "GH-1"),
    ("py", 3891, "bug v1 v2", "open", "Nov 21, 2026", "GH-1"),
    ("py", 3877, "bug v1 v2", "open", "Nov 19, 2026", "GH-1"),
    ("py", 3851, "bug spec-2026-07-28v2", "open", "Nov 13, 2026", "GH-1"),
    ("py", 3849, "bug spec-2026-07-28v2", "open", "Nov 11, 2026", "GH-1"),
    ("py", 3846, "documentation", "open", "Nov 9, 2026", "GH-1"),
    ("py", 3810, "bug v2", "open", "Nov 3, 2026", "GH-1"),
    ("py", 3808, "bug v1 v2", "open", "Nov 3, 2026", "GH-1"),
    ("py", 3806, "bug spec-2026-07-28v2", "open", "Nov 2, 2026", "GH-1"),
    ("py", 3804, "bug", "open", "Nov 2, 2026", "GH-1 GH-2"),
    ("py", 3803, "bug v2", "open", "Nov 2, 2026", "GH-1 GH-2"),
    ("py", 3792, "bug v1 v2", "open", "Oct 31, 2026", "GH-1"),
    ("py", 3788, "bug v1", "open", "Oct 30, 2026", "GH-1"),
    ("py", 3747, "bug v2", "open", "Oct 23, 2026", "GH-1"),
    ("py", 3736, "bug v1 v2", "open", "Oct 21, 2026", "GH-1"),
    ("py", 3714, "bug v2", "open", "Oct 14, 2026", "GH-1"),
    ("py", 3707, "bug v1 v2", "open", "Oct 14, 2026", "GH-1 GH-2"),
    ("py", 3692, "bug v1 v2", "open", "Oct 12, 2026", "GH-1"),
    ("py", 3674, "bug v1 v2", "open", "Oct 10, 2026", "GH-1"),
    ("py", 3639, "bug v1 v2", "open", "Oct 3, 2026", "GH-1"),
    ("py", 3605, "v1 v2", "closed", NA, "GH-1"),
    ("py", 3601, "spec-2026-07-28v2", "closed", NA, "GH-1"),
    ("py", 3586, "v2", "closed", NA, "GH-1"),
    ("py", 3560, "bug v1 v2", "open", "Sep 22, 2026", "GH-1 GH-2"),
    ("py", 3557, "bug v1 v2", "open", "Sep 21, 2026", "GH-1"),
    ("py", 3791, "bug v1 v2", "open", "Oct 31, 2026", "GH-2"),
    ("py", 3522, "bug v1 v2", "open", "Sep 17, 2026", "GH-2"),
    ("py", 3487, "v1", "closed", NA, "GH-2"),
    ("py", 3441, "bug v1", "open", "Sep 4, 2026", "GH-2"),
    ("ts", 3238, "", "open", "Nov 26, 2026", "GH-3 GH-4"),
    ("ts", 3236, "v2", "open", "Nov 25, 2026", "GH-3"),
    ("ts", 3194, "v1 v2", "open", "Nov 17, 2026", "GH-3 GH-4"),
    ("ts", 3193, "v1 v2", "open", "Nov 17, 2026", "GH-3 GH-4"),
    ("ts", 3173, "v2", "open", "Nov 11, 2026", "GH-3 GH-4"),
    ("ts", 3170, "v1 v2", "open", "Nov 10, 2026", "GH-3"),
    ("ts", 3168, "v1 v2", "open", "Nov 9, 2026", "GH-3"),
    ("ts", 3148, "v2", "open", "Nov 4, 2026", "GH-3 GH-4"),
    ("ts", 3144, "v1 v2", "open", "Nov 4, 2026", "GH-3 GH-4"),
    ("ts", 3136, "v2", "open", "Oct 30, 2026", "GH-3"),
    ("ts", 3133, "v2", "open", "Oct 30, 2026", "GH-3 GH-4"),
    ("ts", 3131, "v1 v2", "open", "Oct 29, 2026", "GH-3"),
    ("ts", 3097, "v2", "open", "Oct 25, 2026", "GH-3"),
    ("ts", 3090, "v1", "open", "Oct 23, 2026", "GH-3"),
    ("ts", 3078, "v1 v2", "open", "Oct 23, 2026", "GH-3 GH-4"),
    ("ts", 3061, "v1 v2", "open", "Oct 21, 2026", "GH-3"),
    ("ts", 3060, "v1 v2", "open", "Oct 21, 2026", "GH-3"),
    ("ts", 3056, "v1 v2", "open", "Oct 20, 2026", "GH-3 GH-4"),
    ("ts", 3053, "v1 v2", "open", "Oct 19, 2026", "GH-3 GH-4"),
    ("ts", 3045, "v1 v2", "open", "Oct 18, 2026", "GH-3"),
    ("ts", 3043, "v1", "open", "Oct 17, 2026", "GH-3"),
    ("ts", 3036, "enhancement v2", "open", "Oct 15, 2026", "GH-3 GH-4"),
    ("ts", 3027, "v1", "open", "Oct 14, 2026", "GH-3"),
    ("ts", 3025, "v1 v2", "open", "Oct 14, 2026", "GH-3"),
    ("ts", 2971, "v1 v2", "open", "Oct 8, 2026", "GH-3"),
    ("ts", 3211, "v1 v2", "open", "Nov 19, 2026", "GH-4"),
    ("ts", 3201, "v2", "open", "Nov 18, 2026", "GH-4"),
    ("ts", 3199, "v2", "open", "Nov 18, 2026", "GH-4"),
    ("ts", 3195, "v2", "open", "Nov 17, 2026", "GH-4"),
    ("ts", 3191, "v1 v2", "open", "Nov 16, 2026", "GH-4"),
    ("ts", 3159, "v2", "open", "Nov 7, 2026", "GH-4"),
    ("ts", 3124, "v2", "open", "Oct 29, 2026", "GH-4"),
    ("ts", 3058, "v1", "open", "Oct 20, 2026", "GH-4"),
    ("ts", 3037, "v2", "closed", NA, "GH-4"),
    ("ts", 3032, "v2", "closed", NA, "GH-4"),
    ("ts", 3026, "enhancement v2", "open", "Oct 14, 2026", "GH-4"),
    ("ts", 2997, "v1 v2", "closed", NA, "GH-4"),
    ("ts", 2969, "v1", "open", "Oct 8, 2026", "GH-4"),
    ("ts", 2964, "v2", "open", "Oct 6, 2026", "GH-4"),
    ("srv", 5655, "bug v2", "open", "Nov 24, 2026", "GH-6"),
    ("srv", 5654, "bug v2", "open", "Nov 24, 2026", "GH-6"),
    ("srv", 5653, "bug v2", "open", "Nov 24, 2026", "GH-6"),
    ("srv", 5648, "", "open", "Nov 22, 2026", "GH-6"),
    ("srv", 5647, "enhancement v2", "open", "Nov 21, 2026", "GH-6"),
    ("srv", 5645, "", "open", "Nov 21, 2026", "GH-6"),
    ("srv", 5644, "", "open", "Nov 21, 2026", "GH-6"),
    ("srv", 5643, "", "open", "Nov 21, 2026", "GH-6"),
    ("srv", 5642, "", "open", "Nov 21, 2026", "GH-6"),
    ("srv", 5635, "bug server-memory v2", "closed", NA, "GH-6"),
    ("srv", 5634, "chore server-memory v2", "closed", NA, "GH-6"),
    ("srv", 5624, "bug server-memory v2", "open", "Nov 18, 2026", "GH-6"),
    ("srv", 5611, "enhancement v2", "open", "Nov 18, 2026", "GH-6"),
    ("srv", 5609, "documentation server-memory v2", "open", "Nov 18, 2026", "GH-6"),
    ("srv", 5605, "enhancement server-memory v2", "closed", NA, "GH-6"),
    ("srv", 5598, "chore v2", "closed", NA, "GH-6"),
    ("srv", 5595, "bug server-memory v2", "closed", NA, "GH-6"),
    ("srv", 5593, "documentation v2", "closed", NA, "GH-6"),
    ("srv", 5588, "chore v2", "closed", NA, "GH-6"),
    ("srv", 5570, "bug server-memory v2", "closed", NA, "GH-6"),
    ("srv", 5565, "bug server-memory v2", "closed", NA, "GH-6"),
    ("srv", 5560, "bug server-memory v2", "closed", NA, "GH-6"),
    ("srv", 5558, "enhancement server-everything v2", "closed", NA, "GH-6"),
    ("srv", 5541, "chore server-memory v2", "closed", NA, "GH-6"),
    ("srv", 5540, "chore server-memory v2", "closed", NA, "GH-6"),
]

#: Rejected: (repo, number) -> classification (and why, in a word).
REJECTED = {
    ("py", 3846): ("unrelated", "documentation"),
    ("ts", 3173): ("feature request", "a new auth capability"),
    ("ts", 3170): ("unrelated", "a test-suite problem"),
    ("ts", 3168): ("feature request", "a new client feature"),
    ("ts", 3061): ("feature request", "a new API"),
    ("ts", 3060): ("feature request", "a new API"),
    ("ts", 3045): ("unrelated", "a flaky test"),
    ("ts", 3036): ("feature request", "a new option"),
    ("ts", 3027): ("feature request", "a new option"),
    ("ts", 2971): ("feature request", "a new API"),
    ("ts", 3191): ("feature request", "security guidance asked for"),
    ("ts", 3037): ("feature request", "a feature (resumability)"),
    ("ts", 3026): ("feature request", "a new capability"),
    ("srv", 5648): ("unrelated", "an invitation, not a report"),
    ("srv", 5647): ("feature request", "documentation of inputs"),
    ("srv", 5645): ("unrelated", "tests to add"),
    ("srv", 5644): ("unrelated", "tests to add"),
    ("srv", 5643): ("unrelated", "tests to add"),
    ("srv", 5635): ("unrelated", "a flaky test"),
    ("srv", 5634): ("unrelated", "a flaky test"),
    ("srv", 5611): ("feature request", "labelled enhancement"),
    ("srv", 5609): ("unrelated", "documentation"),
    ("srv", 5605): ("unrelated", "a release tracker"),
    ("srv", 5598): ("unrelated", "CI"),
    ("srv", 5593): ("unrelated", "documentation"),
    ("srv", 5588): ("unrelated", "repository process"),
    ("srv", 5570): ("unrelated", "a flaky test"),
    ("srv", 5541): ("unrelated", "tests to add"),
    ("srv", 5540): ("unrelated", "tests to add"),
    ("srv", 5558): ("feature request", "labelled enhancement"),
}

DEADLINE = (
    "detects",
    "the relays' --call-deadline answers 'outcome unknown' instead of a hang "
    "(Phase 1 hang cells); the hang itself is not fixed",
)
LOST = (
    "detects",
    "the stdio relay sees the server's stdout close and answers 'outcome "
    "unknown' to calls in flight, resending declared reads and keyed calls after a "
    "restart (Phase 1 lost_exit and crash cells)",
)
CUT = (
    "detects",
    "the HTTP relay resumes a cut event stream or resolves the call: a declared "
    "read or keyed call is resent, others are 'outcome unknown' (Phase 1 cut_stream cells)",
)
STALE = (
    "prevents",
    "the relays never act on a listing they have not confirmed (S4.1, SL1); "
    "the client's own stale view is not fixed",
)
SESSION = (
    "recovers",
    "the HTTP relay re-initializes an upstream session that answered 404 "
    "(Phase 1 session_loss cells); the client's own handling is not fixed",
)
#: S7.3's named controlled reproductions (benchmarks/evidence/s7/REPRO), replacing the S5 basis.
R3_MALFORMED = (
    "prevents",
    "S7.3 R3: the stdio relay answers a tools/call whose params is not an object with -32602, "
    "'not sent', instead of forwarding it (before the fix the client got no answer)",
)
R2_STDOUT = (
    "detects",
    "S7.3 R2: a server closing its stdout while running is answered 'outcome unknown' by the "
    "stdio relay (raw: no answer)",
)
NO = ("cannot handle", "inside the SDK or server; a relay in front neither sees nor changes it")
UNCLEAR = ("unclear", "not reproduced against a relay")

#: Kept: (repo, number) -> (category, severity, capability, controlled reproduction,
#: classification, our paraphrase, developer impact, version).
KEPT = {
    ("py", 3894): (
        "C",
        "high",
        R3_MALFORMED,
        "yes",
        "c",
        "A stdio server does not answer a request line that fails JSON validation, so the call hangs.",
        "a call hangs",
        NA,
    ),
    ("py", 3891): (
        "D",
        "medium",
        NO,
        "unknown",
        "c",
        "A race in the Streamable HTTP server transport lets two GET streams open for one session.",
        "duplicate notification streams",
        NA,
    ),
    ("py", 3877): (
        "D",
        "medium",
        NO,
        "unknown",
        "c",
        "Client session teardown is not shielded from cancellation, so its DELETE is aborted and the server session leaks.",
        "leaked server sessions",
        NA,
    ),
    ("py", 3851): (
        "D",
        "high",
        NO,
        "unknown",
        "c",
        "A dual-era stdio server refuses initialize after a failed discovery probe.",
        "a client cannot connect",
        NA,
    ),
    ("py", 3849): (
        "E",
        "low",
        NO,
        "unknown",
        "c",
        "A schema listing is not cancelled when an event-stream client disconnects.",
        "wasted server work",
        NA,
    ),
    ("py", 3810): (
        "G",
        "low",
        NO,
        "unknown",
        "c",
        "The client's tracing span is not marked as an error when a tool result is an error.",
        "misleading telemetry",
        NA,
    ),
    ("py", 3808): (
        "E",
        "medium",
        NO,
        "unknown",
        "c",
        "A stdio server cannot be cancelled or exit while the client keeps its stdin open.",
        "a server process lingers",
        NA,
    ),
    ("py", 3806): (
        "E",
        "medium",
        NO,
        "unknown",
        "c",
        "Stopping a server hangs while a subscriptions stream is open.",
        "shutdown hangs",
        NA,
    ),
    ("py", 3804): (
        "I",
        "high",
        R2_STDOUT,
        "yes",
        "c",
        "The stdio client's requests hang forever when the server closes stdout but keeps running.",
        "calls hang with an unknown outcome",
        NA,
    ),
    ("py", 3803): (
        "H",
        "high",
        UNCLEAR,
        "unknown",
        "c",
        "Tool results over 1 MiB cannot be received over event streams, and the limit is fixed.",
        "large results fail",
        NA,
    ),
    ("py", 3792): (
        "B",
        "medium",
        NO,
        "unknown",
        "c",
        "A client session group drops later pages of tools, resources and prompts without saying so.",
        "tools silently missing",
        NA,
    ),
    ("py", 3788): (
        "F",
        "medium",
        DEADLINE,
        "unknown",
        "c",
        "On Windows, a subprocess started in a tool handler hangs when it inherits the server's stdin.",
        "a call hangs",
        NA,
    ),
    ("py", 3747): (
        "J",
        "low",
        NO,
        "unknown",
        "c",
        "Progress callbacks run concurrently, out of order, and after the call has returned.",
        "out-of-order progress",
        NA,
    ),
    ("py", 3736): (
        "E",
        "medium",
        NO,
        "unknown",
        "c",
        "A HEAD request on the SSE endpoint never completes, holding connections and leaking the handler.",
        "connection and handler leaks",
        NA,
    ),
    ("py", 3714): (
        "C",
        "medium",
        NO,
        "unknown",
        "c",
        "The stdio client holds back a fatal read error until the server's stdout ends.",
        "errors surface late",
        NA,
    ),
    ("py", 3707): (
        "C",
        "high",
        LOST,
        "yes",
        "c",
        "A lone surrogate character in an outgoing message silently kills the stdio writer or the client session.",
        "a session dies silently",
        NA,
    ),
    ("py", 3692): (
        "H",
        "critical",
        NO,
        "unknown",
        "c",
        "A tool returning a list subclass loses its content blocks in the result.",
        "a result's content is silently lost",
        NA,
    ),
    ("py", 3674): (
        "E",
        "low",
        NO,
        "unknown",
        "c",
        "A stdio server never exits on stdin EOF while the client leaves stdout unread.",
        "a server process lingers",
        NA,
    ),
    ("py", 3639): (
        "C",
        "high",
        UNCLEAR,
        "unknown",
        "c",
        "The Streamable HTTP client hangs on a JSON-RPC error with a null id in a JSON answer.",
        "a call hangs",
        NA,
    ),
    ("py", 3605): (
        "D",
        "medium",
        NO,
        "unknown",
        "l",
        "The Streamable HTTP session lifecycle can keep unreachable sessions and queue session creation behind slow requests.",
        "slow or leaked sessions",
        NA,
    ),
    ("py", 3601): (
        "D",
        "medium",
        NO,
        "unknown",
        "l",
        "The automatic client falls back to the legacy protocol when interactive OAuth outlasts the discovery timeout.",
        "the wrong protocol era",
        NA,
    ),
    ("py", 3586): (
        "G",
        "high",
        DEADLINE,
        "unknown",
        "l",
        "On Windows over Streamable HTTP, after a tool raises an ordinary exception, no request is answered again.",
        "the server stops answering",
        "2.1.0 and later (as reported)",
    ),
    ("py", 3560): (
        "I",
        "high",
        UNCLEAR,
        "unknown",
        "c",
        "In the Streamable HTTP client a failed POST looks the same as a cancelled task.",
        "a failure is reported as a cancellation",
        NA,
    ),
    ("py", 3557): (
        "C",
        "low",
        NO,
        "unknown",
        "c",
        "Malformed requests get the wrong JSON-RPC error code.",
        "misleading error codes",
        NA,
    ),
    ("py", 3791): (
        "E",
        "high",
        NO,
        "unknown",
        "c",
        "Event-stream reconnects that keep succeeding build up stack frames until they fail.",
        "a long-lived client eventually fails",
        NA,
    ),
    ("py", 3522): (
        "E",
        "high",
        CUT,
        "yes",
        "c",
        "The Streamable HTTP client stays closed after an interrupted response and raises on cleanup.",
        "the session cannot be used again",
        NA,
    ),
    ("py", 3487): (
        "D",
        "medium",
        NO,
        "unknown",
        "l",
        "Server initialization options do not guard against a package version lookup returning nothing.",
        "a server fails to start",
        NA,
    ),
    ("py", 3441): (
        "I",
        "high",
        CUT,
        "yes",
        "c",
        "On 1.x, the Streamable HTTP client leaves a request unresolved when its event stream ends without an answer.",
        "a call never resolves",
        "1.x (as reported)",
    ),
    ("ts", 3238): (
        "K",
        "medium",
        NO,
        "unknown",
        "l",
        "A transient token-endpoint failure during refresh is treated as a dead refresh token and starts a new authorization.",
        "unneeded re-authorization",
        NA,
    ),
    ("ts", 3236): (
        "D",
        "medium",
        NO,
        "unknown",
        "l",
        "A stdio server falls back to the legacy protocol when a notification without metadata follows discovery.",
        "the wrong protocol era",
        NA,
    ),
    ("ts", 3194): (
        "E",
        "medium",
        NO,
        "unknown",
        "l",
        "After a failed initialize, a retried stdio connect fails with a closed connection.",
        "a retry cannot reconnect",
        NA,
    ),
    ("ts", 3193): (
        "E",
        "medium",
        NO,
        "unknown",
        "l",
        "The SSE client transport keeps reconnecting after connect has failed.",
        "runaway reconnects",
        NA,
    ),
    ("ts", 3148): (
        "E",
        "medium",
        NO,
        "unknown",
        "l",
        "A dropped GET stream blocks reconnects until the next keep-alive, so notifications stop.",
        "notifications lost for a while",
        NA,
    ),
    ("ts", 3144): (
        "C",
        "low",
        NO,
        "unknown",
        "l",
        "Streamable HTTP answers a parse error to a JSON body that is not a request.",
        "misleading error codes",
        NA,
    ),
    ("ts", 3136): (
        "E",
        "low",
        NO,
        "unknown",
        "l",
        "A handler's legacy fallback misses an abort that comes before it subscribes.",
        "an abort is ignored",
        NA,
    ),
    ("ts", 3133): (
        "F",
        "medium",
        NO,
        "unknown",
        "l",
        "The connect abort signal is ignored during the discovery probe.",
        "connect cannot be cancelled",
        NA,
    ),
    ("ts", 3131): (
        "F",
        "medium",
        NO,
        "unknown",
        "l",
        "The JSON body middleware has a size limit but no time limit, so a stalled body holds the request open.",
        "requests held open",
        NA,
    ),
    ("ts", 3097): (
        "J",
        "low",
        NO,
        "unknown",
        "l",
        "A response arriving after its request was cancelled raises an error event.",
        "spurious errors",
        NA,
    ),
    ("ts", 3090): (
        "J",
        "medium",
        NO,
        "unknown",
        "l",
        "A request keeps its abort listener after it resolved, so a later abort cancels an answered request.",
        "spurious cancellations",
        "1.30.0 (as reported)",
    ),
    ("ts", 3078): (
        "F",
        "medium",
        NO,
        "unknown",
        "l",
        "Connect's timeout and signal do not bound the initialized notification's POST.",
        "connect can hang",
        NA,
    ),
    ("ts", 3056): (
        "D",
        "high",
        SESSION,
        "yes",
        "l",
        "The Streamable HTTP client never re-initializes after the server answers 404 for a lost session.",
        "the client is stuck after a server restart",
        NA,
    ),
    ("ts", 3053): (
        "F",
        "medium",
        NO,
        "unknown",
        "l",
        "Over Streamable HTTP the POST for a cancelled request never settles.",
        "a request is held open",
        NA,
    ),
    ("ts", 3043): (
        "C",
        "low",
        NO,
        "unknown",
        "l",
        "A cancellation for request id 0 is ignored, so the first server-to-client request cannot be cancelled.",
        "a request cannot be cancelled",
        "1.32.1 (as reported)",
    ),
    ("ts", 3025): (
        "E",
        "high",
        NO,
        "unknown",
        "l",
        "Browser-hosted servers fail in Firefox after a request-body reader change.",
        "servers fail in one browser",
        NA,
    ),
    ("ts", 3211): (
        "E",
        "medium",
        NO,
        "unknown",
        "l",
        "The standalone GET stream is never primed, so notifications sent across its close are lost.",
        "notifications lost",
        NA,
    ),
    ("ts", 3201): (
        "C",
        "medium",
        NO,
        "unknown",
        "l",
        "A web-framework adapter rejects GET, HEAD, DELETE and empty-body requests that carry a JSON content type.",
        "valid requests refused",
        NA,
    ),
    ("ts", 3199): (
        "D",
        "low",
        NO,
        "unknown",
        "l",
        "A stdio server holds a subscriptions stream open when it supports nothing to subscribe to.",
        "a stream held open",
        NA,
    ),
    ("ts", 3195): (
        "B",
        "medium",
        NO,
        "unknown",
        "l",
        "After close, the client's list methods return empty lists instead of failing.",
        "an empty listing looks valid",
        NA,
    ),
    ("ts", 3159): (
        "D",
        "medium",
        NO,
        "unknown",
        "l",
        "An older protocol-version claim in request metadata is routed to the new handler and refused.",
        "valid requests refused",
        NA,
    ),
    ("ts", 3124): (
        "K",
        "low",
        NO,
        "unknown",
        "l",
        "The bearer-auth middleware sends an invalid-token error when no credentials were sent.",
        "a misleading auth error",
        NA,
    ),
    ("ts", 3058): (
        "D",
        "medium",
        UNCLEAR,
        "unknown",
        "l",
        "With one server instance per request, connect seems to return nothing and calls get 'method not found'.",
        "calls fail",
        "1.x (as reported)",
    ),
    ("ts", 3032): (
        "H",
        "high",
        NO,
        "unknown",
        "l",
        "An output schema whose root is a reference is taken for a non-object, so object results are wrapped.",
        "results change shape",
        NA,
    ),
    ("ts", 2997): (
        "Z",
        "low",
        NO,
        "unknown",
        "l",
        "The client response cache compiles every cached output schema before the first ordinary call.",
        "a slow first call",
        NA,
    ),
    ("ts", 2969): (
        "D",
        "high",
        NO,
        "unknown",
        "l",
        "The server rejects the comma-separated protocol range the client sends after negotiation.",
        "a client cannot connect",
        "1.x (as reported)",
    ),
    ("ts", 2964): (
        "B",
        "medium",
        STALE,
        "yes",
        "l",
        "The auto-opened subscriptions stream is never reopened after the server restarts or the stream drops, and the application is not told.",
        "tool-list changes missed",
        NA,
    ),
    ("srv", 5655): (
        "H",
        "low",
        NO,
        "unknown",
        "c",
        "The memory server's delete tools count a repeated request item as having matched nothing.",
        "a wrong count",
        NA,
    ),
    ("srv", 5654): (
        "H",
        "low",
        NO,
        "unknown",
        "c",
        "The memory server's create_relations returns an empty list for a relation that exists, with no notice.",
        "an unclear result",
        NA,
    ),
    ("srv", 5653): (
        "H",
        "medium",
        NO,
        "unknown",
        "c",
        "The memory server's create_entities keeps repeated observations that add_observations would drop, so a later delete reports more than it was given.",
        "inconsistent data",
        NA,
    ),
    ("srv", 5642): (
        "Z",
        "low",
        NO,
        "unknown",
        "l",
        "The everything server silently disables a documented size cap when its setting is not a number.",
        "a limit silently off",
        NA,
    ),
    ("srv", 5624): (
        "J",
        "high",
        (
            "cannot handle",
            "two server processes on one file: --serialize-tools serialises calls within one relay only (SER1)",
        ),
        "unknown",
        "c",
        "In the memory server, two processes clearing one crash-left lock guard can remove a live guard.",
        "two writers can overlap",
        NA,
    ),
    ("srv", 5595): (
        "J",
        "medium",
        NO,
        "unknown",
        "c",
        "The memory server over Streamable HTTP leaves its lock file behind when shut down during a write.",
        "a stale lock",
        NA,
    ),
    ("srv", 5565): (
        "J",
        "high",
        (
            "cannot handle",
            "a cross-process lock inside the server; --serialize-tools serialises within one relay only (SER1)",
        ),
        "unknown",
        "c",
        "The memory server's lock hand-off had remaining windows (a restore gap, a compare-then-unlink release).",
        "two writers can overlap",
        NA,
    ),
    ("srv", 5560): (
        "J",
        "critical",
        (
            "cannot handle",
            "a cross-process lock inside the server; --serialize-tools serialises within one relay only (SER1)",
        ),
        "unknown",
        "c",
        "The memory server's stale-lock breaking could delete a successor's live lock, letting two writers overlap.",
        "writes can be lost",
        NA,
    ),
}
CLASS = {"c": "confirmed technical failure", "l": "likely technical failure"}
CONF = {
    "c": (
        "medium",
        "labelled a bug by the project and the title states a concrete failure; the page itself was not opened in this pass",
    ),
    "l": (
        "low",
        "the title states a concrete failure but the project has not labelled it a bug; the page itself was not opened in this pass",
    ),
}


def _date(shown: str) -> str:
    if shown == NA:
        return NA
    month, day, year = shown.replace(",", "").split()
    return f"{year}-{MONTHS[month]:02d}-{int(day):02d}"


def build() -> tuple[list[dict], dict]:
    records, log_items = [], []
    for repo, number, labels, state, opened, queries in REVIEWED:
        url = f"https://github.com/{REPOS[repo]}/issues/{number}"
        key = (repo, number)
        if key in REJECTED:
            classification, why = REJECTED[key]
            log_items.append(
                {
                    "url": url,
                    "labels": labels.split(),
                    "state": state,
                    "queries": queries.split(),
                    "kept": False,
                    "classification": classification,
                    "why": why,
                }
            )
            continue
        category, severity, capability, controlled, cls, paraphrase, impact, version = KEPT[key]
        confidence, reason = CONF[cls]
        ident = f"PFI-{len(records) + 1:04d}"
        records.append(
            {
                "id": ident,
                "source_platform": "github",
                "urls": [url],
                "report_date": _date(opened),
                "last_activity_date": NA,
                "project": REPOS[repo],
                "version": version,
                "description": paraphrase,
                "reproduction": NA,
                "category": category,
                "status": "open" if state == "open" else "unclear",
                "severity": severity,
                "developer_impact": impact,
                "capability": capability[0],
                "capability_basis": capability[1],
                "controlled_reproduction": controlled,
                "controlled_reproduction_note": "a fault the Phase 1/2 harness can inject"
                if controlled == "yes"
                else NA,
                "classification": CLASS[cls],
                "confidence": confidence,
                "confidence_reason": reason,
                "duplicate_of": None,
                "collected": COLLECTED,
                "query": queries.split()[0],
            }
        )
        log_items.append(
            {
                "url": url,
                "labels": labels.split(),
                "state": state,
                "queries": queries.split(),
                "kept": True,
                "record": ident,
                "classification": CLASS[cls],
            }
        )
    assert len(log_items) == len(REVIEWED) and len({i["url"] for i in log_items}) == len(REVIEWED)
    return records, {"items": log_items}


def main() -> None:
    """Superseded by s7_triage.py, which writes the corpus from both passes."""
    import s7_triage  # noqa: PLC0415 -- the corpus holds both passes now

    s7_triage.main()
    return
    records, log = build()
    (PFI / "corpus.jsonl").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in records)
    )
    (HERE / "2026-11-27-github-1.items.json").write_text(json.dumps(log, indent=1) + "\n")
    print(f"reviewed {len(REVIEWED)}, kept {len(records)}")


if __name__ == "__main__":
    main()
