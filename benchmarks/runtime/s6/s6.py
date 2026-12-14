"""
S6 harness (Phase 2 S6.1, TEST-ONLY): validation under the fixed statistical protocol in
``benchmarks/evidence/validation/S6/PLAN.md`` (PHASE2_PLAN.md section 6, unchanged).

    s6.py order                              the fixed order: one run per line
    s6.py batch COMMIT --cutoff ISO [--from N] [--to N]   runs in the fixed order, from a clean
                                             worktree of COMMIT; stops at a run boundary
    s6.py run N                              one run (by index), JSONL rows on stdout
    s6.py analyze                            RESULTS.json and RESULTS.md from the rows

**Runs, in the fixed order (section 6.7):** q = 5%, then 20%, then 1%. Within each: W1, W2,
W1-coop, W2-coop; within a workload, its servers in the order below; StateGuard, then raw. The run
index counts from 1 in that order, and it is the seed: session (or trial) s of run r draws its
faults from ``random.Random(f"{r}:{s}:{n}")`` for its n-th attempt.

**Workloads (section 6.3):**
- **W1 and W1-coop (stdio):** sessions of 12 calls, alternately a write and a read (6 and 6),
  4 in flight (memory: 1). StateGuard: 100 sessions (1,200 calls); raw: 50 (600). W1: sqlite,
  memory, filesystem. W1-coop: coop (Python), tscoop (TypeScript).
- **W2 and W2-coop (HTTP):** trials of 4 concurrent sessions x 6 calls, alternately a write and a
  read. StateGuard: 50 trials (1,200 calls); raw: 25 (600). W2: notes, tsnotes. W2-coop:
  coopnotes (Python), tscoop (TypeScript).
- Writes are unique (a marker each); a read must contain the session's seed record (its
  content check).

**Configurations:**
- **StateGuard:** the recommended configuration frozen at ``51f07a5``
  (``docs/runtime/RECOMMENDED_CONFIG.md``).
  - stdio: ``--retry auto --restart 2 --restart-policy after-unknown --effects E
    --trust-read-only-hints --call-deadline 2``, plus ``--serialize-tools`` (all six writing
    tools) for memory. The server is keyed by the injector or the preload as the matrices' arm
    ``sg_keyed`` does: ``--keys auto`` would read the fault shim's command, which stands between
    the relay and the server. S12 showed ``--keys auto`` and ``sg_keyed`` identical cell for cell.
    The cooperating servers key themselves.
  - HTTP: ``--retry auto --effects E --trust-read-only-hints --call-deadline 2``; notes under the
    injector, tsnotes under the preload, the cooperating servers natively.
  - E declares each server's write ``non_idempotent`` and its read ``read_only``.
- **Raw:** no StateGuard. The client talks to the shim (stdio) or the fault proxy (HTTP); the
  servers run without keys (the cooperating ones with ``--no-keys``).

**Faults (section 6.4):** every attempt (first attempts and resends, reads and writes) is faulted
independently with probability q, its class uniform over the transport's list:
- W1: kill_before, lost_exit, hang, transient, duplicate, garbage, truncated, nonconformant,
  after_begin, after_effect, after_record (``realstdio/shim.py --mode random``);
- W2: kill_before, http_503_before, lost_response, http_502_after, cut_stream, hang_after,
  rpc_internal_error, session_loss, dup_answer, garbage_answer, truncated_answer,
  nonconformant_answer, after_begin, after_effect, after_record (``http_fault_proxy.py --mode
  random``).
- **Crash points that fire repeatedly:** on an attempt carrying an idempotency key (StateGuard's
  keyed writes), the server's own crash point fires for that attempt
  (``STATEGUARD_FAULT=directed``). On an attempt without one (reads; every raw call) there is no
  key record: after_begin kills the server before the handler, after_effect and after_record
  after it, before the answer. That is the injector's documented fault-only mode, done by the
  shim (stdio) or by the proxy killing the server (HTTP).
- **session_loss (W2):** the proxy answers 404 "Session not found" without forwarding, as a
  server that lost the session does. Other sessions are unaffected. That is narrower than a
  server restart, which the crash points cover.
- HTTP servers run under ``supervise.py``, which restarts them when a crash point kills them.
  stdio servers are restarted by the relay (``--restart 2``), or not at all (raw). A client
  whose session breaks reconnects for its calls not yet started, as an application would.

**Scoring (section 6.2):** one row per client call, never dropped.
- Writes are scored by their marker's count in the server's own data (the ground truth outside
  StateGuard); reads by their answer.
- ``realstdio/driver.score`` and ``realhttp/driver.score`` give the kinds: duplicate_effect,
  false_success, false_failure, wrong_content (the safety dimension), surfaced_unknown (UNKNOWN),
  no_answer_*, error_answer, not_executed.
- A session the harness could not run makes every one of its calls a failed row.
- The client waits 8 s per call (as R1 and R2): a call it gave up on is a timeout, counted as a
  failure. The HTTP client (``--reconnect``) keeps trying to open a session within that wait (a
  crashed server takes about 1–2 s to restart), as an application reconnects. Without it, R1's
  client fails every waiting call at once, in milliseconds, while the server restarts: an
  artefact of the test client, found by the harness check before any run, that hits raw and
  StateGuard alike. A stdio session is a new process each time, so its handshake does not wait
  on a restart.

These workloads represent the defined supported scope, not production traffic.
"""

from __future__ import annotations

import concurrent.futures
import fcntl
import importlib.util
import json
import math
import os
import platform
import random
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNTIME = HERE.parent
REPO = RUNTIME.parents[1]
EVIDENCE = Path(os.environ.get("S6_EVIDENCE", str(REPO / "benchmarks/evidence/validation/S6")))
PY = os.environ.get("STATEGUARD_PYTHON", sys.executable)

Q_ORDER = (0.05, 0.20, 0.01)
WORKLOADS = (
    ("W1", "stdio", ("sqlite", "memory", "filesystem")),
    ("W2", "http", ("notes", "tsnotes")),
    ("W1-coop", "stdio", ("coop", "tscoop")),
    ("W2-coop", "http", ("coopnotes", "tscoop")),
)
CONFIGS = ("stateguard", "raw")
W1_CLASSES = ("kill_before", "lost_exit", "hang", "transient", "duplicate", "garbage",
              "truncated", "nonconformant", "after_begin", "after_effect", "after_record")
W2_CLASSES = ("kill_before", "http_503_before", "lost_response", "http_502_after", "cut_stream",
              "hang_after", "rpc_internal_error", "session_loss", "dup_answer", "garbage_answer",
              "truncated_answer", "nonconformant_answer", "after_begin", "after_effect",
              "after_record")
STDIO_CALLS, HTTP_SESSIONS, HTTP_CALLS = 12, 4, 6
UNITS = {("stdio", "stateguard"): 100, ("stdio", "raw"): 50,
         ("http", "stateguard"): 50, ("http", "raw"): 25}
MEMORY_WRITES = ("add_observations,create_entities,create_relations,delete_entities,"
                 "delete_observations,delete_relations")
CLIENT_WAIT = "8"
SAFETY = ("duplicate_effect", "false_success", "false_failure", "wrong_content")
BOOT_SEED, BOOT_N = 20261202, 10_000


def order() -> list[dict]:
    runs = []
    for q in Q_ORDER:
        for workload, transport, servers in WORKLOADS:
            for server in servers:
                for config in CONFIGS:
                    runs.append({"index": len(runs) + 1, "q": q, "workload": workload,
                                 "transport": transport, "server": server, "config": config,
                                 "units": UNITS[(transport, config)]})
    return runs


def run_name(run: dict) -> str:
    return (f"{run['index']:02d}_q{round(run['q'] * 100):02d}_{run['workload']}_{run['server']}_"
            f"{run['config']}")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(path.parent))
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(str(path.parent))
    return module


def _row(run: dict, unit: str, call: int, **fields) -> dict:
    return {"run": run["index"], "q": run["q"], "workload": run["workload"],
            "server": run["server"], "config": run["config"], "session": unit, "call": call,
            **fields}


def _failed_rows(run: dict, units: list[str], calls: int, error: str) -> list[dict]:
    return [_row(run, u, c, op="write" if c % 2 == 0 else "read", success=False,
                 kinds=["driver_error"], error=error[:300]) for u in units for c in range(calls)]


def _faults(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


# ---------------------------------------------------------------- stdio (W1, W1-coop)


def stdio_session(sd, run: dict, s: int) -> list[dict]:
    server, sg = run["server"], run["config"] == "stateguard"
    base = sd.RUNS / f"s6-{run_name(run)}-{s}-{uuid.uuid4().hex[:8]}"
    base.mkdir(parents=True)
    cmd, env, read, _, _ = sd.setup(server, base, s, "sg_keyed" if sg else "raw", "write", "none")
    directives = base / "directives"
    directives.mkdir()
    write_tool = sd.WRITE_TOOL[server]
    if sg:
        env.update(STATEGUARD_FAULT="directed", STATEGUARD_FAULT_DIR=str(directives),
                   STATEGUARD_FAULT_TOOLS=write_tool)
    calls, markers = [], {}
    for c in range(STDIO_CALLS):
        if c % 2:
            calls.append([read[0], read[1]])
            continue
        marker = f"w-{run['index']}-{s}-{c}-{uuid.uuid4().hex[:6]}"
        markers[c] = marker
        if server == "sqlite":
            args = {"query": f"INSERT INTO notes VALUES ('{marker}')"}
        elif server in ("coop", "tscoop"):
            args = {"text": marker}
        elif server == "filesystem":
            source = base / "root" / f"src-{s}-{c}.txt"
            source.write_text(f"{marker}\n")
            args = {"source": str(source), "destination": str(base / "root" / f"dst-{marker}.txt")}
        else:
            args = {"observations": [{"entityName": "seed", "contents": [marker]}]}
        calls.append([write_tool, args])
    command = [PY, sd.SHIM, "--mode", "random", "--q", str(run["q"]), "--seed",
               f"{run['index']}:{s}", "--classes", ",".join(W1_CLASSES), "--directive-dir",
               str(directives), "--fault-file", str(base / "faults.jsonl"), "--log",
               str(base / "shim.log"), "--", *cmd]
    if sg:
        effects = base / "effects.json"
        effects.write_text(json.dumps({"tools": [
            {"name": write_tool, "effect": "non_idempotent"},
            {"name": sd.READ_TOOL[server], "effect": "read_only"}]}))
        serialize = ["--serialize-tools", MEMORY_WRITES] if server == "memory" else []
        command = [*sd.RELAY, "--retry", "auto", "--restart", "2", "--restart-policy",
                   "after-unknown", "--effects", str(effects), "--trust-read-only-hints",
                   "--call-deadline", "2", *serialize, "--audit", str(base / "audit.jsonl"), "--",
                   *command]
    client = [PY, str(Path(sd.__file__).parent / "multi_client.py"), json.dumps(command), "-",
              json.dumps(calls), "--wait", CLIENT_WAIT, "--concurrency",
              "1" if server == "memory" else "4"]
    t0 = time.monotonic()
    with open(base / "client.err", "wb") as err:
        done = subprocess.run(client, stdout=subprocess.PIPE, stderr=err, env=env, timeout=900,
                              check=False)
    wall = time.monotonic() - t0
    seen = json.loads(done.stdout.decode().strip().splitlines()[-1])
    faults = _faults(base / "faults.jsonl")
    rows = []
    for c, entry in enumerate(seen["calls"]):
        final = entry["final"]
        if c in markers:
            count = sd.truth_count(server, base, markers[c])
            success, told_ok, kinds = sd.score(final, count)
            hit = [f["applied"] for f in faults if f["drawn"] and calls[c][1] == f["arguments"]]
        else:
            count = None
            success, told_ok, kinds = sd.score(final, None, read[2])
            hit = None  # reads share their arguments: faults are per session
        rows.append(_row(run, str(s), c, op="read" if count is None else "write",
                         tool=calls[c][0], success=success, kinds=kinds, told_ok=told_ok,
                         count=count, status=final["status"], code=final.get("code"),
                         message=(final.get("message") or final.get("error") or "")[:200] or None,
                         data=final.get("data"), first_status=entry["first"]["status"],
                         latency_s=final.get("latency_s"), faults_hit=hit))
    totals = {"attempts": len(faults), "faults": sum(1 for f in faults if f["drawn"]),
              "client_sessions": seen["sessions"], "wall_s": round(wall, 3)}
    for r in rows:
        r["session_totals"] = totals
    keep = os.environ.get("S6_KEEP_FAILING")
    if keep and any(not r["success"] for r in rows):
        shutil.copytree(base, Path(keep) / base.name, dirs_exist_ok=True)
    shutil.rmtree(base, ignore_errors=True)
    return rows


# ---------------------------------------------------------------- HTTP (W2, W2-coop)


def http_trial(hd, run: dict, t: int) -> list[dict]:
    server, sg = run["server"], run["config"] == "stateguard"
    base = hd.RUNS / f"s6-{run_name(run)}-{t}-{uuid.uuid4().hex[:8]}"
    base.mkdir(parents=True)
    procs = hd.Procs(base)
    directives = base / "directives"
    directives.mkdir()
    pidfile = base / "server.pid"
    texts = [[f"w-{run['index']}-{t}-{s}-{c}" for c in range(HTTP_CALLS)]
             for s in range(HTTP_SESSIONS)]
    try:
        port, cmd, env, read, _ = hd.setup(server, base, t, "sg_keyed_deadline" if sg else "raw",
                                           "write")
        if sg:
            env.update(STATEGUARD_FAULT="directed", STATEGUARD_FAULT_DIR=str(directives),
                       STATEGUARD_FAULT_TOOLS="add_note")
        procs.start("server", [PY, str(HERE / "supervise.py"), "--pidfile", str(pidfile),
                               "--log", str(base / "supervise.log"), "--", *cmd], env)
        if not hd.wait_port(port):
            raise RuntimeError("server did not listen")
        proxy_port = hd.free_port()
        procs.start("faults", [PY, hd.FAULTS, "--listen", f"127.0.0.1:{proxy_port}",
                               "--upstream", f"127.0.0.1:{port}", "--mode", "random", "--q",
                               str(run["q"]), "--seed", f"{run['index']}:{t}", "--classes",
                               ",".join(W2_CLASSES), "--directive-dir", str(directives),
                               "--server-pidfile", str(pidfile), "--fault-file",
                               str(base / "faults.jsonl"), "--log", str(base / "proxy.log")], env)
        if not hd.wait_port(proxy_port):
            raise RuntimeError("fault proxy did not listen")
        url = f"http://127.0.0.1:{proxy_port}/mcp"
        if sg:
            effects = base / "effects.json"
            effects.write_text(json.dumps({"tools": [
                {"name": "add_note", "effect": "non_idempotent"},
                {"name": "list_notes", "effect": "read_only"}]}))
            relay_port = hd.free_port()
            procs.start("relay", [*hd.RELAY, "--listen", f"127.0.0.1:{relay_port}", "--retry",
                                  "auto", "--effects", str(effects), "--trust-read-only-hints",
                                  "--call-deadline", "2", "--audit", str(base / "audit.jsonl"),
                                  "--upstream", url], env)
            if not hd.wait_port(relay_port):
                raise RuntimeError("relay did not listen")
            url = f"http://127.0.0.1:{relay_port}/mcp"
        sessions = []
        for s in range(HTTP_SESSIONS):
            calls = [["add_note", {"text": texts[s][c]}] if c % 2 == 0 else [read[0], read[1]]
                     for c in range(HTTP_CALLS)]
            argv = [PY, str(Path(hd.__file__).parent / "multi_client.py"), url, "-",
                    json.dumps(calls), "--wait", CLIENT_WAIT, "--reconnect"]
            sessions.append((calls, subprocess.Popen(
                argv, stdout=subprocess.PIPE, stderr=open(base / f"client{s}.err", "wb"),
                env=env)))
        t0 = time.monotonic()
        seen = []
        for _, proc in sessions:
            out, _ = proc.communicate(timeout=900)
            seen.append(json.loads(out.decode().strip().splitlines()[-1]))
        wall = time.monotonic() - t0
    finally:
        procs.stop_all()
    faults = _faults(base / "faults.jsonl")
    rows = []
    for s, (calls, _) in enumerate(sessions):
        for c, entry in enumerate(seen[s]["calls"]):
            final = entry["final"]
            if c % 2 == 0:
                count = _http_count(base, texts[s][c])
                success, told_ok, kinds = hd.score(final, count)
                hit = [f["applied"] for f in faults if f["drawn"] and calls[c][1] == f["arguments"]]
            else:
                count = None
                success, told_ok, kinds = hd.score(final, None, read[2])
                hit = None
            rows.append(_row(run, f"{t}.{s}", c, op="read" if count is None else "write",
                             tool=calls[c][0], success=success, kinds=kinds, told_ok=told_ok,
                             count=count, status=final["status"], code=final.get("code"),
                             message=(final.get("message") or final.get("error") or "")[:200]
                             or None, data=final.get("data"),
                             first_status=entry["first"]["status"],
                             latency_s=final.get("latency_s"), faults_hit=hit))
    restarts = (base / "supervise.log").read_text().count("start ") - 1 \
        if (base / "supervise.log").exists() else None
    totals = {"attempts": len(faults), "faults": sum(1 for f in faults if f["drawn"]),
              "server_restarts": restarts, "wall_s": round(wall, 3)}
    for r in rows:
        r["trial_totals"] = totals
    keep = os.environ.get("S6_KEEP_FAILING")
    if keep and any(not r["success"] for r in rows):
        shutil.copytree(base, Path(keep) / base.name, dirs_exist_ok=True)
    shutil.rmtree(base, ignore_errors=True)
    return rows


def _http_count(base: Path, text: str) -> int:
    import sqlite3

    db, notes = base / "notes.db", base / "notes.txt"
    if db.exists() and not notes.exists():
        with sqlite3.connect(db) as conn:
            return conn.execute("SELECT COUNT(*) FROM notes WHERE text = ?", (text,)).fetchone()[0]
    return notes.read_text().split("\n").count(text) if notes.exists() else 0


# ---------------------------------------------------------------- one run, a batch


def run_one(index: int, workers: int | None = None) -> None:
    run = dict(order()[index - 1])
    # S6_UNITS: a smoke check of the harness only (never set by ``batch``; never evidence).
    run["units"] = int(os.environ.get("S6_UNITS", run["units"]))
    if run["transport"] == "stdio":
        driver = _load("s6_stdio_driver", RUNTIME / "realstdio" / "driver.py")
        units, calls = [str(s) for s in range(run["units"])], STDIO_CALLS

        def job(u: str) -> list[dict]:
            return stdio_session(driver, run, int(u))

        width = workers or 3
    else:
        driver = _load("s6_http_driver", RUNTIME / "realhttp" / "driver.py")
        units, calls = [str(t) for t in range(run["units"])], HTTP_SESSIONS * HTTP_CALLS

        def job(u: str) -> list[dict]:
            return http_trial(driver, run, int(u))

        width = workers or 2
    with concurrent.futures.ThreadPoolExecutor(width) as pool:
        futures = {pool.submit(job, u): u for u in units}
        for fut in concurrent.futures.as_completed(futures):
            unit = futures[fut]
            try:
                rows = fut.result()
            except Exception as exc:  # the harness could not run it: every call fails
                if run["transport"] == "stdio":
                    rows = _failed_rows(run, [unit], calls, f"{type(exc).__name__}: {exc}")
                else:
                    rows = _failed_rows(run, [f"{unit}.{s}" for s in range(HTTP_SESSIONS)],
                                        HTTP_CALLS, f"{type(exc).__name__}: {exc}")
            for row in rows:
                print(json.dumps(row), flush=True)


#: Wall-clock estimates (minutes) for the cutoff check, by (transport, config); q = 20% x1.5.
ESTIMATE = {("stdio", "stateguard"): 7, ("stdio", "raw"): 3,
            ("http", "stateguard"): 7, ("http", "raw"): 4}


def _out(cmd: list[str], cwd: Path) -> str:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, check=False).stdout.strip()


def batch(commit: str, cutoff: datetime, first: int, last: int) -> int:
    if not (EVIDENCE / "PLAN.md").exists():
        raise SystemExit(f"{EVIDENCE}/PLAN.md must exist before any run")
    commit = _out(["git", "rev-parse", commit], REPO)
    worktree = Path(tempfile.gettempdir()) / f"sg-s6-{commit[:12]}"
    if not worktree.exists():
        subprocess.run(["git", "worktree", "add", "--detach", str(worktree), commit], cwd=REPO,
                       check=True)
        (worktree / "adapters/typescript/node_modules").symlink_to(
            REPO / "adapters/typescript/node_modules")
    dirty = _out(["git", "status", "--porcelain", "--", ".",
                  ":(exclude)adapters/typescript/node_modules"], worktree)
    if dirty:
        raise SystemExit(f"{worktree} is not clean:\n{dirty}")
    rows_dir = EVIDENCE / "rows"
    rows_dir.mkdir(parents=True, exist_ok=True)
    started = datetime.now().astimezone()
    state = {"commit": commit, "worktree": str(worktree), "started": started.isoformat(),
             "cutoff": cutoff.isoformat(), "python": platform.python_version(),
             "node": _out(["node", "--version"], REPO), "argv": sys.argv,
             "runs": []}
    log = EVIDENCE / f"codestate_{started.strftime('%Y%m%dT%H%M%S')}.json"
    env = {**os.environ, "STATEGUARD_CODE": str(worktree),
           "RUNS_DIR": tempfile.gettempdir() + "/s6-runs"}
    for run in order()[first - 1:last]:
        name = run_name(run)
        final = rows_dir / f"{name}.jsonl"
        if final.exists():
            state["runs"].append({"run": name, "status": "done before"})
            continue
        minutes = ESTIMATE[(run["transport"], run["config"])] * (1.5 if run["q"] >= 0.2 else 1)
        now = datetime.now().astimezone()
        if now.timestamp() + minutes * 60 > cutoff.timestamp():
            state["runs"].append({"run": name, "status": "not run (cutoff)",
                                  "at": now.isoformat()})
            log.write_text(json.dumps(state, indent=1) + "\n")
            print(f"stop before {name}: cutoff", flush=True)
            return 0
        partial = rows_dir / f"{name}.jsonl.partial"
        t0 = time.monotonic()
        with partial.open("w") as out:
            done = subprocess.run([PY, str(worktree / "benchmarks/runtime/s6/s6.py"), "run",
                                   str(run["index"])], stdout=out, env=env, check=False)
        status = "done" if done.returncode == 0 else f"exit {done.returncode}"
        if done.returncode == 0:
            partial.rename(final)
        state["runs"].append({"run": name, "status": status,
                              "minutes": round((time.monotonic() - t0) / 60, 2)})
        log.write_text(json.dumps(state, indent=1) + "\n")
        print(f"{name}: {status} ({state['runs'][-1]['minutes']} min)", flush=True)
    return 0


# ---------------------------------------------------------------- analysis (S6.3)


def wilson(failures: int, n: int, z: float = 1.959963984540054) -> tuple[float, float]:
    if n == 0:
        return (0.0, 1.0)
    p = failures / n
    centre = p + z * z / (2 * n)
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    denominator = 1 + z * z / n
    return (max(0.0, (centre - spread) / denominator), min(1.0, (centre + spread) / denominator))


def bootstrap(sessions: list[tuple[int, int]]) -> tuple[float, float]:
    """Session-level percentile 95% interval of failures/calls (10,000 resamples, fixed seed)."""
    rng = random.Random(BOOT_SEED)
    k = len(sessions)
    rates = []
    for _ in range(BOOT_N):
        f = n = 0
        for _ in range(k):
            a, b = sessions[rng.randrange(k)]
            f, n = f + a, n + b
        rates.append(f / n if n else 0.0)
    rates.sort()
    return rates[int(0.025 * BOOT_N)], rates[min(BOOT_N - 1, int(0.975 * BOOT_N))]


def _unresolved(row: dict) -> bool:
    kinds = row.get("kinds") or []
    return any(k.startswith("no_answer") or k == "surfaced_unknown" for k in kinds) or (
        row.get("status") == "mcp_error" and row.get("code") == -32000)


def _pct(values: list[float], p: float) -> float | None:
    if not values:
        return None
    values = sorted(values)
    return values[min(len(values) - 1, int(round(p * (len(values) - 1))))]


def analyze() -> dict:
    results = []
    for run in order():
        path = EVIDENCE / "rows" / f"{run_name(run)}.jsonl"
        if not path.exists():
            results.append({**run, "name": run_name(run), "status": "not run"})
            continue
        rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
        n = len(rows)
        failures = sum(not r["success"] for r in rows)
        unresolved = sum((not r["success"]) and _unresolved(r) for r in rows)
        safety = {k: sum(k in (r.get("kinds") or []) for r in rows) for k in SAFETY}
        unknown = sum("surfaced_unknown" in (r.get("kinds") or []) for r in rows)
        by_session: dict[str, list[int]] = {}
        for r in rows:
            entry = by_session.setdefault(r["session"], [0, 0])
            entry[0] += not r["success"]
            entry[1] += 1
        lo, hi = wilson(failures, n)
        blo, bhi = bootstrap([tuple(v) for v in by_session.values()])
        latencies = [r["latency_s"] for r in rows if isinstance(r.get("latency_s"), (int, float))]
        gate = run["config"] != "stateguard" or sum(safety.values()) == 0
        results.append({
            **run, "name": run_name(run), "status": "done", "calls": n,
            "expected_calls": run["units"] * (STDIO_CALLS if run["transport"] == "stdio"
                                              else HTTP_SESSIONS * HTTP_CALLS),
            "sessions": len(by_session), "failures": failures, "unresolved": unresolved,
            "failed_resolved": failures - unresolved, "unknown": unknown,
            "residual_rate": failures / n if n else None, "wilson95": [lo, hi],
            "bootstrap95": [blo, bhi], "safety": safety,
            "safety_gate": ("passed" if gate else "FAILED") if run["config"] == "stateguard"
            else "n/a (raw)", "driver_errors": sum("driver_error" in (r.get("kinds") or []) for r in rows),
            "latency_p50_s": _pct(latencies, 0.5), "latency_p95_s": _pct(latencies, 0.95),
            "below_1pct_claim": bool(run["config"] == "stateguard" and gate and hi < 0.01
                                     and bhi < 0.01),
        })
    out = {"schema": "stateguard.s6/1", "plan": "PLAN.md", "results": results,
           "label": "synthetic workloads under injected faults; the defined supported scope, "
                    "not production traffic"}
    (EVIDENCE / "RESULTS.json").write_text(json.dumps(out, indent=1) + "\n")
    lines = ["| run | q | workload | server | config | calls | residual (failed + unresolved) "
             "| Wilson 95% | bootstrap 95% | UNKNOWN | safety violations | gate | p50 / p95 s "
             "| < 1% claim |", "|" + "---|" * 14]
    for r in results:
        if r["status"] != "done":
            lines.append(f"| {r['index']} | {r['q']:.0%} | {r['workload']} | {r['server']} | "
                         f"{r['config']} | not run | | | | | | | | |")
            continue
        sv = sum(r["safety"].values())
        lines.append(
            f"| {r['index']} | {r['q']:.0%} | {r['workload']} | {r['server']} | {r['config']} | "
            f"{r['calls']} | {r['failures']} ({r['failed_resolved']} + {r['unresolved']}) = "
            f"{r['residual_rate']:.2%} | {r['wilson95'][0]:.2%}–{r['wilson95'][1]:.2%} | "
            f"{r['bootstrap95'][0]:.2%}–{r['bootstrap95'][1]:.2%} | {r['unknown']} | {sv} | "
            f"{r['safety_gate']} | {r['latency_p50_s']} / {r['latency_p95_s']} | "
            f"{'yes' if r['below_1pct_claim'] else 'no'} |")
    (EVIDENCE / "RESULTS_TABLE.md").write_text("\n".join(lines) + "\n")
    return out


def main(argv: list[str]) -> int:
    command = argv[0] if argv else "order"
    if command == "order":
        for run in order():
            print(run_name(run), run["units"])
        return 0
    if command == "run":
        run_one(int(argv[1]), int(argv[2]) if len(argv) > 2 else None)
        return 0
    if command == "batch":
        commit = argv[1]
        cutoff = datetime.fromisoformat(argv[argv.index("--cutoff") + 1])
        first = int(argv[argv.index("--from") + 1]) if "--from" in argv else 1
        last = int(argv[argv.index("--to") + 1]) if "--to" in argv else len(order())
        lock = open(EVIDENCE / ".batch.lock", "w")  # noqa: SIM115 -- held for the batch
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return batch(commit, cutoff, first, last)
    if command == "analyze":
        out = analyze()
        print(json.dumps([{k: r.get(k) for k in ("name", "status", "calls", "failures",
                                                  "safety_gate", "below_1pct_claim")}
                          for r in out["results"]], indent=0))
        return 0
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
