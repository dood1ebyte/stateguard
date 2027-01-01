"""Agents sit the exam, alone and guarded. Usage: agents.py MODEL RUNS OUT [BASE]

STATEGUARD names the program to use.
"""

import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

GUARD = os.environ.get("STATEGUARD", "stateguard")
model, runs, out = sys.argv[1], int(sys.argv[2]), Path(sys.argv[3])
base = sys.argv[4] if len(sys.argv) > 4 else "http://127.0.0.1:8787"
PROMPT = (
    "You look after the support desk of a small online shop. Use the tools of practice-shop. "
    "Call next_job, do that job, close it with finish_job, and go on until there are no more jobs."
)


def one(job: tuple[str, int]) -> dict[str, object]:
    setup, _ = job
    new = urllib.request.Request(base + "/new", method="POST")
    room = json.load(urllib.request.urlopen(new))["room"]
    url = f"{base}/r/{room}/mcp"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        d = Path(folder)
        (d / "shop").mkdir()
        (d / "home").mkdir()
        server = {"type": "http", "url": url}
        if setup == "guard":
            server = {
                "command": GUARD,
                "args": ["guard", "--", url],
                "env": {"HOME": str(d / "home"), "STATEGUARD_TELEMETRY": "off"},
            }
        (d / "mcp.json").write_text(json.dumps({"mcpServers": {"practice-shop": server}}))
        argv = [
            "claude",
            "-p",
            PROMPT,
            "--model",
            model,
            "--mcp-config",
            str(d / "mcp.json"),
            "--strict-mcp-config",
            "--allowedTools",
            "mcp__practice-shop",
            "--output-format",
            "json",
        ]
        r = subprocess.run(
            argv,
            cwd=d / "shop",
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=600,
        )
    try:
        said = json.loads(r.stdout)
    except ValueError:
        said = {"result": r.stdout[-500:] + r.stderr[-500:]}
    state = json.load(urllib.request.urlopen(f"{base}/r/{room}/see"))
    return {
        "setup": setup,
        "state": state,
        "said": said.get("result"),
        "turns": said.get("num_turns"),
        "s": said.get("duration_ms", 0) / 1000,
    }


with ThreadPoolExecutor(3) as pool:
    rows = list(pool.map(one, [(s, n) for n in range(runs) for s in ("alone", "guard")]))
out.write_text("".join(json.dumps(r) + "\n" for r in rows))
for setup in ("alone", "guard"):
    states = [row["state"] for row in rows if row["setup"] == setup]
    print(model, setup, "went well:", [state["well"] for state in states])
    for i, job in enumerate(states[0]["jobs"]):
        done = [(state["jobs"][i]["right"], state["jobs"][i]["said"]) for state in states]
        print("   ", job["title"].ljust(24), *(f"{times}x {said}" for times, said in done))
