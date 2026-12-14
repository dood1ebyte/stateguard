# ruff: noqa: E501 -- one triage row per line (data)
"""
S7.1 pass (2026-12-02), triage as data: the GitHub refresh (GH-1r..GH-6r, created on or after
2026-11-27) and GH-7..GH-10 (queries.md), the first result page of each, read once through public
web access. As in the S5 pass, titles are not stored: kept records carry our own short paraphrase.

Run to regenerate corpus.jsonl from both passes (S5's records first, then these):

    python research/pfi/passes/s7_triage.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import gh1_triage as gh1  # noqa: E402

NA = gh1.NA
COLLECTED = "2026-12-02"
REPOS = {
    "py": "modelcontextprotocol/python-sdk",
    "srv": "modelcontextprotocol/servers",
    "insp": "modelcontextprotocol/inspector",
    "oai": "openai/openai-agents-python",
}

#: Every issue on the pages read: (repo, number, labels as shown, state, opened as shown, queries).
REVIEWED = [
    ("py", 3954, "", "open", "Nov 30, 2026", "GH-1r"),
    ("py", 3950, "", "open", "Nov 29, 2026", "GH-1r GH-2r"),
    ("srv", 5737, "", "open", "Dec 1, 2026", "GH-6r"),
    ("srv", 5736, "chore dependencies v2", "open", "Dec 1, 2026", "GH-6r"),
    ("srv", 5735, "", "open", "Dec 1, 2026", "GH-6r"),
    ("srv", 5731, "", "open", "Nov 30, 2026", "GH-6r"),
    ("srv", 5700, "chore server-everything server-memory server-sequentialthinking v2", "closed", NA, "GH-6r"),
    ("srv", 5696, "enhancement server-memory v2", "closed", NA, "GH-6r"),
    ("srv", 5693, "enhancement server-memory v2", "closed", NA, "GH-6r"),
    ("srv", 5689, "bug server-memory v2", "closed", NA, "GH-6r"),
    ("srv", 5683, "chore server-memory v2", "closed", NA, "GH-6r"),
    ("srv", 5681, "chore v2", "closed", NA, "GH-6r"),
    ("srv", 5680, "bug server-memory v2", "closed", NA, "GH-6r"),
    ("srv", 5668, "bug server-memory v2", "closed", NA, "GH-6r"),
    ("insp", 3111, "", "open", "Dec 1, 2026", "GH-7"),
    ("insp", 3107, "bug v2", "closed", NA, "GH-7"),
    ("insp", 3072, "bug v2", "closed", NA, "GH-7"),
    ("insp", 3071, "bug v2", "closed", NA, "GH-7"),
    ("insp", 3035, "bug v2", "closed", NA, "GH-7"),
    ("insp", 3029, "enhancement v2", "closed", NA, "GH-7"),
    ("insp", 3026, "enhancement v2", "closed", NA, "GH-7"),
    ("insp", 2866, "bug v2", "closed", NA, "GH-7"),
    ("insp", 2847, "bug v2", "closed", NA, "GH-7"),
    ("insp", 2842, "bug v2", "closed", NA, "GH-7"),
    ("insp", 2834, "bug v2", "closed", NA, "GH-7"),
    ("insp", 2748, "bug v2", "closed", NA, "GH-7"),
    ("insp", 2744, "enhancement v2", "closed", NA, "GH-7"),
    ("insp", 2722, "bug v2", "closed", NA, "GH-7"),
    ("insp", 2682, "cli enhancement v2", "closed", NA, "GH-7"),
    ("insp", 2625, "bug v2", "closed", NA, "GH-7"),
    ("insp", 2624, "bug v2", "closed", NA, "GH-7"),
    ("insp", 2615, "bug v2", "closed", NA, "GH-7"),
    ("insp", 2605, "bug v2", "closed", NA, "GH-7"),
    ("insp", 2580, "bug v2", "closed", NA, "GH-7"),
    ("insp", 2566, "chore v2", "closed", NA, "GH-7"),
    ("insp", 2557, "chore dependabot v2", "closed", NA, "GH-7"),
    ("insp", 2545, "chore v2", "closed", NA, "GH-7"),
    ("insp", 2531, "bug v2", "closed", NA, "GH-7"),
    ("insp", 2517, "bug v2", "closed", NA, "GH-7"),
    ("oai", 6091, "", "open", "Nov 19, 2026", "GH-9"),
    ("oai", 5653, "enhancement", "closed", NA, "GH-9"),
    ("oai", 5405, "", "closed", NA, "GH-9"),
    ("oai", 5343, "", "closed", NA, "GH-9"),
    ("oai", 5315, "", "closed", NA, "GH-9"),
    ("oai", 5054, "feature:mcp needs-more-info", "closed", NA, "GH-9"),
    ("py", 3962, "", "closed", NA, "GH-10"),
    ("py", 3944, "", "open", "Nov 28, 2026", "GH-10"),
    ("py", 3878, "enhancement", "open", "Nov 19, 2026", "GH-10"),
    ("py", 3863, "bug spec-2026-07-28 v2", "open", "Nov 16, 2026", "GH-10"),
    ("py", 3855, "bug spec-2026-07-28 v2", "open", "Nov 13, 2026", "GH-10"),
    ("py", 3852, "bug v2", "open", "Nov 13, 2026", "GH-10"),
    ("py", 3837, "bug v2", "open", "Nov 8, 2026", "GH-10"),
    ("py", 3813, "bug v1 v2", "open", "Nov 3, 2026", "GH-10"),
    ("py", 3807, "bug v2", "open", "Nov 2, 2026", "GH-10"),
    ("py", 3782, "", "closed", NA, "GH-10"),
    ("py", 3763, "bug spec-2026-07-28 v2", "open", "Oct 25, 2026", "GH-10"),
    ("py", 3729, "bug v1 v2", "open", "Oct 18, 2026", "GH-10"),
    ("py", 3713, "bug v1 v2", "open", "Oct 14, 2026", "GH-10"),
    ("py", 3712, "bug v1 v2", "open", "Oct 14, 2026", "GH-10"),
    ("py", 3709, "bug v2", "open", "Oct 14, 2026", "GH-10"),
    ("py", 3702, "enhancement", "closed", NA, "GH-10"),
    ("py", 3668, "bug v1 v2", "open", "Oct 9, 2026", "GH-10"),
]

#: Seen in the S5 pass already (same URL): not reviewed again, not counted again.
SEEN_IN_S5 = [("py", 3849, "GH-10"), ("py", 3846, "GH-10"), ("py", 3808, "GH-10"), ("py", 3788, "GH-10")]

#: Closed by the project as duplicates of reports this pass did not identify: not counted.
PROJECT_DUPLICATES = [("py", 3651, "GH-10"), ("py", 3648, "GH-10"), ("py", 3644, "GH-10"), ("py", 3641, "GH-10")]

REJECTED = {
    ("srv", 5737): ("unrelated", "a write-up, not a defect report"),
    ("srv", 5736): ("unrelated", "dependencies"),
    ("srv", 5731): ("unrelated", "a tool description's wording"),
    ("srv", 5700): ("unrelated", "packaging"),
    ("srv", 5696): ("unrelated", "a release tracker"),
    ("srv", 5693): ("feature request", "labelled enhancement"),
    ("srv", 5681): ("unrelated", "a release tracker"),
    ("srv", 5680): ("unrelated", "a flaky test"),
    ("insp", 3111): ("feature request", "a proposal"),
    ("insp", 3035): ("unrelated", "a test"),
    ("insp", 3029): ("feature request", "labelled enhancement"),
    ("insp", 3026): ("feature request", "labelled enhancement"),
    ("insp", 2866): ("unrelated", "a tool's report formatting"),
    ("insp", 2834): ("unrelated", "a tool's interrupted-run output"),
    ("insp", 2748): ("unrelated", "developer tooling"),
    ("insp", 2744): ("feature request", "labelled enhancement"),
    ("insp", 2682): ("unrelated", "a release tracker"),
    ("insp", 2625): ("unrelated", "a browser test"),
    ("insp", 2624): ("unrelated", "developer tooling"),
    ("insp", 2615): ("unrelated", "an error message's wording"),
    ("insp", 2605): ("unrelated", "tests"),
    ("insp", 2580): ("unrelated", "a flaky test"),
    ("insp", 2566): ("unrelated", "repository process"),
    ("insp", 2557): ("unrelated", "dependencies"),
    ("insp", 2545): ("unrelated", "repository process"),
    ("oai", 5653): ("feature request", "labelled enhancement"),
    ("oai", 5405): ("unrelated", "documentation"),
    ("oai", 5315): ("feature request", "a request"),
    ("py", 3944): ("unrelated", "a tracker"),
    ("py", 3878): ("feature request", "labelled enhancement"),
    ("py", 3702): ("feature request", "labelled enhancement"),
}


#: Hacker News (HN-1, HN-3 through the Algolia API; HN-2 had 0 results): every unique item on the
#: first result page: (item id, story or comment, created, queries). Only ids are kept.
HN_REVIEWED = [("50724650", "comment", "2026-12-02", "HN-1 HN-3"), ("50723745", "comment", "2026-12-02", "HN-1"), ("50716130", "comment", "2026-12-01", "HN-1"), ("50628702", "comment", "2026-11-24", "HN-1"), ("50595969", "comment", "2026-11-22", "HN-1"), ("50589229", "story", "2026-11-21", "HN-1"), ("50549279", "comment", "2026-11-18", "HN-1"), ("50503982", "comment", "2026-11-15", "HN-1"), ("50495077", "comment", "2026-11-14", "HN-1"), ("50456774", "story", "2026-11-11", "HN-1"), ("50447365", "comment", "2026-11-10", "HN-1"), ("50414901", "comment", "2026-11-08", "HN-1"), ("50340102", "comment", "2026-11-02", "HN-1"), ("50244417", "comment", "2026-10-26", "HN-1"), ("50192366", "story", "2026-10-22", "HN-1"), ("50156290", "comment", "2026-10-19", "HN-1"), ("50129707", "comment", "2026-10-17", "HN-1"), ("50034488", "comment", "2026-10-10", "HN-1"), ("49980399", "story", "2026-10-06", "HN-1"), ("49924943", "story", "2026-10-01", "HN-1"), ("49903653", "comment", "2026-09-30", "HN-1"), ("49865959", "comment", "2026-09-27", "HN-1"), ("49850612", "comment", "2026-09-25", "HN-1"), ("49839832", "story", "2026-09-25", "HN-1"), ("49835255", "comment", "2026-09-24", "HN-1"), ("50718120", "comment", "2026-12-01", "HN-3"), ("50712236", "comment", "2026-12-01", "HN-3"), ("50711268", "comment", "2026-12-01", "HN-3"), ("50707369", "comment", "2026-11-30", "HN-3"), ("50703392", "comment", "2026-11-30", "HN-3"), ("50703323", "comment", "2026-11-30", "HN-3"), ("50528034", "comment", "2026-11-17", "HN-3"), ("50496813", "comment", "2026-11-14", "HN-3"), ("50373034", "comment", "2026-11-04", "HN-3"), ("50288550", "comment", "2026-10-29", "HN-3"), ("50214578", "story", "2026-10-23", "HN-3"), ("50117598", "story", "2026-10-16", "HN-3"), ("50054009", "comment", "2026-10-12", "HN-3"), ("50032828", "comment", "2026-10-10", "HN-3"), ("49996175", "comment", "2026-10-07", "HN-3"), ("49961209", "comment", "2026-10-05", "HN-3"), ("49957445", "comment", "2026-10-04", "HN-3"), ("49911672", "comment", "2026-09-30", "HN-3"), ("49833185", "comment", "2026-09-24", "HN-3"), ("49797410", "comment", "2026-09-22", "HN-3"), ("49770130", "comment", "2026-09-19", "HN-3"), ("49738572", "comment", "2026-09-17", "HN-3"), ("49738128", "comment", "2026-09-17", "HN-3"), ("49698743", "comment", "2026-09-14", "HN-3")]
HN_OPINION = {"50528034", "49911672"}  # views on MCP as such, no failure reported
HN_KEPT = {
    "49996175": ("D", "medium", gh1.UNCLEAR, "no", "An agent product loses its MCP tool access partway through a session and treats everything as read-only.", "tools become unavailable mid-session"),
}

NO = gh1.NO
UNCLEAR = gh1.UNCLEAR
ABSORBED = (
    "recovers",
    "a lost upstream connection or session is absorbed by the relays (stdio restart, HTTP "
    "session re-initialization; Phase 1 lost_exit and session_loss cells); a drop between the "
    "client and the relay is not",
)
SSE = ("cannot handle", "the legacy SSE transport is outside the relays (stdio and Streamable HTTP)")

#: Kept: (repo, number) -> (category, severity, capability, controlled reproduction,
#: classification, our paraphrase, developer impact, version).
KEPT = {
    ("py", 3954): ("E", "medium", ABSORBED, "yes", "l", "A dropped connection ends the client's whole session instead of failing only the call it carried.", "every later call fails", NA),
    ("py", 3950): ("F", "high", SSE, "no", "l", "Over the SSE transport the client waits forever when a posted message gets an error status, and the session dies.", "a call hangs forever", NA),
    ("srv", 5735): ("outside the taxonomy", "low", NO, "no", "l", "The memory server on Windows still resolves a home-relative path wrongly after an earlier fix.", "data in the wrong place", NA),
    ("srv", 5689): ("G", "low", NO, "no", "c", "The memory server's writes fail with a raw lock error when the parent directory is missing.", "writes fail", NA),
    ("srv", 5683): ("G", "low", NO, "no", "l", "The memory server's lock retry miscounts a Windows refusal, so writes fail intermittently.", "writes fail intermittently", NA),
    ("srv", 5668): ("outside the taxonomy", "critical", NO, "no", "c", "A race in the memory server's temporary save file can change permissions of files outside its path (security advisory).", "security exposure", NA),
    ("insp", 3107): ("E", "low", NO, "no", "c", "The reference client cannot open a second session from another tab: per-tab streams hit the connection cap.", "a client cannot connect", NA),
    ("insp", 3072): ("F", "medium", UNCLEAR, "no", "c", "An empty timeout value silently disables the reference client's timeout, so a run never finishes.", "a run hangs", NA),
    ("insp", 3071): ("F", "medium", NO, "no", "c", "A very large timeout wraps to one millisecond in the reference client.", "every call times out", NA),
    ("insp", 2847): ("K", "high", NO, "no", "c", "The reference client's OAuth callback accepts whichever request arrives first, whatever its state.", "authorization can be hijacked", NA),
    ("insp", 2842): ("K", "low", NO, "no", "c", "The reference client's CLI exits with the same code for an authorization denial as for a usage error.", "scripts misread denials", NA),
    ("insp", 2722): ("K", "medium", NO, "no", "c", "A subscription refused with HTTP 403 is retried many times with no output.", "silent retry loop", NA),
    ("insp", 2531): ("outside the taxonomy", "low", NO, "no", "c", "The reference client's CLI crashes when it cannot start a browser.", "the client crashes", NA),
    ("insp", 2517): ("K", "low", NO, "no", "c", "The reference client misses stored tokens saved under another key layout.", "authorization fails", NA),
    ("oai", 6091): ("I", "high", NO, "yes", "l", "Cancelling an agent run drops sibling tool calls that were in flight or had already finished.", "finished calls' results are lost", NA),
    ("oai", 5343): ("H", "medium", NO, "no", "l", "A resumed streamed run emits a tool output with no tool name.", "a result cannot be attributed", NA),
    ("oai", 5054): ("I", "medium", UNCLEAR, "yes", "l", "Cancelling an MCP server's work task does not stop the worker.", "work continues after cancellation", NA),
    ("py", 3962): ("C", "low", NO, "no", "l", "The Streamable HTTP server accepts look-alike JSON media types for request bodies.", "non-conformant input accepted", NA),
    ("py", 3863): ("D", "medium", NO, "no", "c", "Requests under the newer protocol are served as the legacy version when the version header is old or missing.", "wrong protocol behaviour", NA),
    ("py", 3855): ("C", "medium", NO, "no", "c", "A handler's invalid-params error is sent with HTTP 400 instead of 200.", "clients misread a tool error as a transport error", NA),
    ("py", 3852): ("G", "low", NO, "no", "c", "URI template matching mis-parses one variable form.", "wrong resource matched", NA),
    ("py", 3837): ("G", "low", NO, "no", "c", "A resource template value failing a type check is logged as a crash and answered as an internal error.", "misleading internal errors", NA),
    ("py", 3813): ("B", "medium", NO, "no", "c", "Adding a template ignores the duplicate warning and silently overwrites an existing one.", "a resource silently replaced", NA),
    ("py", 3807): ("J", "high", ("recovers", "S7.3 R1: reproduced raw (the server cancelled request '1' when id 1 was cancelled); through the stdio relay the declared read was resent at its deadline and answered ('recovered'); a call that cannot be resent would end UNKNOWN"), "yes", "c", "Cancelling a numeric request id also cancels a concurrent request whose id is the same number as a string.", "the wrong call is cancelled", NA),
    ("py", 3782): ("K", "low", NO, "no", "l", "OAuth scope selection falls back to server-advertised scopes, against the specification.", "wrong scopes requested", NA),
    ("py", 3763): ("C", "low", NO, "no", "c", "The Streamable HTTP server rejects an Mcp-Name header with surrounding whitespace.", "valid requests refused", NA),
    ("py", 3729): ("K", "low", NO, "no", "c", "An OAuth token expiry boundary check fails intermittently.", "intermittent auth failures", NA),
    ("py", 3713): ("B", "medium", UNCLEAR, "no", "c", "Disconnecting a re-registered session leaves its old tools in the group.", "stale tools offered", NA),
    ("py", 3712): ("H", "medium", UNCLEAR, "no", "c", "Plain-class structured outputs ignore annotated field constraints and accept invalid values.", "invalid results accepted", NA),
    ("py", 3709): ("H", "low", NO, "no", "c", "A synchronous prompt callback returning an awaitable is rendered as coroutine text.", "wrong content", NA),
    ("py", 3668): ("outside the taxonomy", "low", NO, "no", "c", "The tool decorator fails on types defined later in the module on newer Python.", "a server does not start", NA),
}


def _label_class(labels: str, cls: str) -> str:
    """'c' needs a bug label (README's rule); otherwise 'likely'."""
    return "c" if cls == "c" and "bug" in labels.split() else "l"


def build(start: int) -> tuple[list[dict], dict]:
    records, items = [], []
    for repo, number, labels, state, opened, queries in REVIEWED:
        url = f"https://github.com/{REPOS[repo]}/issues/{number}"
        key = (repo, number)
        if key in REJECTED:
            classification, why = REJECTED[key]
            items.append({"url": url, "labels": labels.split(), "state": state,
                          "queries": queries.split(), "kept": False,
                          "classification": classification, "why": why})
            continue
        category, severity, capability, controlled, cls, paraphrase, impact, version = KEPT[key]
        cls = _label_class(labels, cls)
        confidence, reason = gh1.CONF[cls]
        ident = f"PFI-{start + len(records):04d}"
        records.append({
            "id": ident, "source_platform": "github", "urls": [url],
            "report_date": gh1._date(opened), "last_activity_date": NA,
            "project": REPOS[repo], "version": version, "description": paraphrase,
            "reproduction": NA, "category": category,
            "status": "open" if state == "open" else "unclear", "severity": severity,
            "developer_impact": impact, "capability": capability[0],
            "capability_basis": capability[1], "controlled_reproduction": controlled,
            "controlled_reproduction_note": "a fault the Phase 1/2 harness can inject"
            if controlled == "yes" else NA,
            "classification": gh1.CLASS[cls], "confidence": confidence,
            "confidence_reason": reason, "duplicate_of": None, "collected": COLLECTED,
            "query": queries.split()[0],
        })
        items.append({"url": url, "labels": labels.split(), "state": state,
                      "queries": queries.split(), "kept": True, "record": ident,
                      "classification": gh1.CLASS[cls]})
    for item, kind, created, queries in HN_REVIEWED:
        url = f"https://news.ycombinator.com/item?id={item}"
        if item not in HN_KEPT:
            classification = "opinion" if item in HN_OPINION else "unrelated"
            items.append({"url": url, "kind": kind, "queries": queries.split(), "kept": False,
                          "classification": classification})
            continue
        category, severity, capability, controlled, paraphrase, impact = HN_KEPT[item]
        ident = f"PFI-{start + len(records):04d}"
        records.append({
            "id": ident, "source_platform": "hackernews", "urls": [url], "report_date": created,
            "last_activity_date": NA, "project": NA, "version": NA, "description": paraphrase,
            "reproduction": NA, "category": category, "status": "unclear", "severity": severity,
            "developer_impact": impact, "capability": capability[0],
            "capability_basis": capability[1], "controlled_reproduction": controlled,
            "controlled_reproduction_note": NA, "classification": "likely technical failure",
            "confidence": "low",
            "confidence_reason": "one developer's comment in a discussion, not a bug report; no project, version or reproduction",
            "duplicate_of": None, "collected": COLLECTED, "query": queries.split()[0],
        })
        items.append({"url": url, "kind": kind, "queries": queries.split(), "kept": True,
                      "record": ident, "classification": "likely technical failure"})
    for repo, number, query in SEEN_IN_S5:
        items.append({"url": f"https://github.com/{REPOS[repo]}/issues/{number}", "queries": [query],
                      "kept": False, "classification": "seen in the S5 pass", "why": "not counted again"})
    for repo, number, query in PROJECT_DUPLICATES:
        items.append({"url": f"https://github.com/{REPOS[repo]}/issues/{number}", "queries": [query],
                      "kept": False, "classification": "closed as a duplicate by the project",
                      "why": "its original was not identified in this pass; not counted"})
    assert len({i["url"] for i in items}) == len(items)
    return records, {"items": items}


def main() -> None:
    s5_records, s5_log = gh1.build()
    records, log = build(len(s5_records) + 1)
    (gh1.PFI / "corpus.jsonl").write_text(
        "".join(json.dumps(r, sort_keys=True) + "\n" for r in [*s5_records, *records])
    )
    (gh1.HERE / "2026-11-27-github-1.items.json").write_text(json.dumps(s5_log, indent=1) + "\n")
    (HERE / "2026-12-02-github-2.items.json").write_text(json.dumps(log, indent=1) + "\n")
    print(f"S5 kept {len(s5_records)}; S7.1 GitHub reviewed {len(REVIEWED)}, HN reviewed "
          f"{len(HN_REVIEWED)}, kept {len(records)} in all")


if __name__ == "__main__":
    main()
