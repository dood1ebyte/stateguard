/**
 * Operator injection of the adapter into an **unmodified** TypeScript MCP
 * server (SDK 1.x or 2.x), at process start:
 *
 *     STATEGUARD_IDEMPOTENCY_DB=/var/lib/sg/keys.db \
 *     STATEGUARD_IDEMPOTENCY_SCOPE=filesystem \
 *     STATEGUARD_KEYED_TOOLS=move_file \
 *       node --import /abs/path/adapters/typescript/src/preload.ts \
 *         node_modules/@modelcontextprotocol/server-filesystem/dist/index.js /data
 *
 * The server's files are not touched. The preload finds the SDK copy the
 * server itself will load (`@modelcontextprotocol/sdk` for 1.x,
 * `@modelcontextprotocol/server` for 2.x, from the server entry's own
 * `node_modules`, through that package's `exports`; both, if both are there),
 * loads the same modules -- the ESM build and, for a server written in
 * CommonJS, the CJS build, whose `Server` is a different class -- and wraps `Server.prototype.setRequestHandler` -- the SDK's public handler
 * registration, which `McpServer.registerTool` uses -- so the server's
 * `tools/list` advertises the keyed tools and its `tools/call` honours keys.
 * This is an *adopting deployment*, not an unmodified server.
 *
 * Keyed tools are two-phase, with no recovery check: the tools' own effects
 * (a rename, a rewritten file) carry no key, so a crash between the effect and
 * its record leaves the key **in doubt** -- reported as unknown, never re-run.
 * The store need not be exclusive (exclusivity only serves recovery), but
 * `STATEGUARD_IDEMPOTENCY_EXCLUSIVE=1` makes it so.
 *
 * `STATEGUARD_IDEMPOTENT_TOOLS=<list>` (keyed tools only, and only with
 * `STATEGUARD_IDEMPOTENCY_EXCLUSIVE=1`) is the operator's declaration that a
 * tool is idempotent: running it twice leaves the state running it once would.
 * An abandoned attempt of such a tool -- its process died between claiming the
 * key and recording it -- is run again by the next process (`Recovery.rerun`),
 * instead of staying in doubt. The declaration is the evidence: declare only a
 * tool whose repeat is harmless.
 *
 * `STATEGUARD_RECOVERY_CHECK=<module>#<export>` (only with `STATEGUARD_IDEMPOTENCY_EXCLUSIVE=1`;
 * the default export without `#`; a path is resolved from the working directory) is the
 * operator's recovery check (Phase 2 S3.2), for keyed tools not declared idempotent. An
 * abandoned attempt -- its process died, which the exclusive store proves -- is settled by
 * `check(tool, key, args)`, returning a `Recovery` or a plain `{ applied, result, note }`:
 *   - found (`applied: true`): this key's own effect is present; recorded and answered
 *     `recovered`, never run again (`result`: text or a tools/call result);
 *   - absent (`applied: false`): it is not, and nothing partial remains; it runs now, once;
 *   - anything else, or a thrown error: the key stays in doubt (unknown), never re-run.
 * The replay rule holds the check to its promise: "absent" may run the call only because the
 * original executor is proven gone, and only if the check is about this key's own effect (a
 * token the call carries), not a postcondition another request could produce. An effect the
 * check cannot see must answer "cannot tell".
 *
 * TEST-ONLY fault injection (labelled faults, never in production):
 *   STATEGUARD_FAULT=before_begin|after_begin|after_effect|after_record|hang_after_record
 *   STATEGUARD_FAULT_FILE=<path>   the fault fires once per file (whatever the process generation)
 *   STATEGUARD_FAULT_TOOLS=<list>  tools it applies to (default: the keyed tools)
 *
 *   STATEGUARD_FAULT=directed      repeatable, per attempt (Phase 2 S6): a point fires for a keyed
 *   STATEGUARD_FAULT_DIR=<dir>     call when <dir>/<sha256(its key), first 32 hex> holds that
 *                                  point's name; the file is consumed as it fires.
 * The process kills itself (SIGKILL, as a crash would) at the point; hang_after_record
 * never answers. Without STATEGUARD_IDEMPOTENCY_DB the same points wrap the
 * unmodified handler with no keys at all (before_* = before the handler,
 * after_* = after it): the same faults, for arms without the adapter.
 */

import { createHash } from "node:crypto";
import { existsSync, readFileSync, realpathSync, unlinkSync, writeFileSync } from "node:fs";
import { dirname, isAbsolute, join, resolve } from "node:path";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

import { IdempotencyStore } from "./store.ts";
import { KeyedTools, Recovery, methodOf, pointKey } from "./sdk.ts";
import type { KeyedPoint, Registration, RequestHandler } from "./sdk.ts";

const FAULTS = ["before_begin", "after_begin", "after_effect", "after_record", "hang_after_record"] as const;
type Fault = (typeof FAULTS)[number];

function list(value: string | undefined): string[] {
  return (value ?? "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

/** The packages a server's `Server` class comes from, and the subpath that exports it. */
const SDKS = [
  { name: "sdk", subpath: "server/index.js" }, // 1.x
  { name: "server", subpath: "." }, // 2.x
] as const;
type Sdk = { root: string; subpath: string };

/** The server's own SDK copies: for 1.x and for 2.x, the nearest one up from its entry. */
export function findSdks(entry: string): Sdk[] {
  const found: Sdk[] = [];
  for (const { name, subpath } of SDKS) {
    for (let dir = dirname(realpathSync(entry)); ; dir = dirname(dir)) {
      const root = join(dir, "node_modules", "@modelcontextprotocol", name);
      if (existsSync(join(root, "package.json"))) {
        found.push({ root, subpath });
        break;
      }
      if (dirname(dir) === dir) break;
    }
  }
  if (found.length === 0)
    throw new Error(`stateguard preload: no @modelcontextprotocol/sdk or @modelcontextprotocol/server above ${entry}`);
  return found;
}

/** The file an `exports` entry gives for *condition*, through nested conditions, first match first. */
function target(entry: unknown, condition: "import" | "require"): string | undefined {
  if (typeof entry === "string") return entry;
  if (typeof entry !== "object" || entry === null) return undefined;
  for (const [key, value] of Object.entries(entry)) {
    if (key !== condition && key !== "node" && key !== "default") continue;
    const mapped = target(value, condition);
    if (mapped !== undefined) return mapped;
  }
  return undefined;
}

/** Resolve a subpath of the SDK the way its `exports` map does for `import` or `require` (the `./*` pattern). */
export function sdkModule(sdkRoot: string, subpath: string, condition: "import" | "require" = "import"): string {
  const pkg = JSON.parse(readFileSync(join(sdkRoot, "package.json"), "utf8")) as {
    exports?: Record<string, unknown>;
  };
  const exact = pkg.exports?.[subpath === "." ? "." : `./${subpath}`];
  const mapped = target(exact ?? pkg.exports?.["./*"], condition);
  if (mapped === undefined) throw new Error(`stateguard preload: cannot resolve ${subpath} in ${sdkRoot}`);
  return join(sdkRoot, exact ? mapped : mapped.replace("*", subpath));
}

const fault = process.env["STATEGUARD_FAULT"] as Fault | "directed" | undefined;
if (fault !== undefined && fault !== "directed" && !FAULTS.includes(fault)) throw new Error(`stateguard preload: unknown fault ${fault}`);
const faultFile = process.env["STATEGUARD_FAULT_FILE"];
const faultDir = process.env["STATEGUARD_FAULT_DIR"];
if (fault === "directed" && faultDir === undefined) throw new Error("stateguard preload: STATEGUARD_FAULT=directed needs STATEGUARD_FAULT_DIR");
const db = process.env["STATEGUARD_IDEMPOTENCY_DB"];
const keyedTools = list(process.env["STATEGUARD_KEYED_TOOLS"]);
const idempotentTools = list(process.env["STATEGUARD_IDEMPOTENT_TOOLS"]);
const recoverySpec = process.env["STATEGUARD_RECOVERY_CHECK"];

type OperatorCheck = (tool: string, key: string, args: Record<string, unknown>) => unknown;

/** `<module>#<export>` (default export without `#`); a path is resolved from the cwd. */
async function loadCheck(spec: string): Promise<OperatorCheck> {
  const at = spec.lastIndexOf("#");
  const target = at >= 0 ? spec.slice(0, at) : spec;
  const name = at >= 0 ? spec.slice(at + 1) : "default";
  const looksLikePath = target.startsWith(".") || isAbsolute(target) || /\.[cm]?[jt]s$/.test(target);
  const url = looksLikePath ? pathToFileURL(resolve(target)).href : target;
  const module = (await import(url)) as Record<string, unknown>;
  const check = module[name];
  if (typeof check !== "function") throw new Error(`stateguard preload: STATEGUARD_RECOVERY_CHECK=${spec}: ${name} is not a function`);
  return check as OperatorCheck;
}

/** The operator's answer as a `Recovery`; anything it cannot read is "cannot tell". */
function asRecovery(value: unknown): Recovery {
  if (value instanceof Recovery) return value;
  if (typeof value === "object" && value !== null) {
    const { applied, result, note } = value as { applied?: unknown; result?: unknown; note?: unknown };
    if (applied === true)
      return Recovery.found(typeof result === "string" ? { content: [{ type: "text", text: result }] } : result);
    if (applied === false) return Recovery.absent();
    return Recovery.unknown(typeof note === "string" ? note : "the check could not tell");
  }
  return Recovery.unknown("not a Recovery");
}
const faultTools = new Set(list(process.env["STATEGUARD_FAULT_TOOLS"]).length ? list(process.env["STATEGUARD_FAULT_TOOLS"]) : keyedTools);

/** Directed (TEST-ONLY): this attempt's directive names `point`; consume it and fire. */
function directed(point: Fault, tool: string): boolean {
  const key = pointKey();
  if (faultDir === undefined || key === undefined || !faultTools.has(tool)) return false;
  const path = join(faultDir, createHash("sha256").update(key).digest("hex").slice(0, 32));
  try {
    if (readFileSync(path, "utf8").trim() !== point) return false;
    unlinkSync(path);
  } catch {
    return false; // no directive for this attempt
  }
  return true;
}

function fires(point: Fault, tool: string): boolean {
  if (fault === "directed") return directed(point, tool);
  if (fault !== point || faultFile === undefined || !faultTools.has(tool) || existsSync(faultFile)) return false;
  writeFileSync(faultFile, point);
  return true;
}

async function atPoint(point: Fault, tool: string): Promise<void> {
  if (!fires(point, tool)) return;
  if (point === "hang_after_record") await new Promise<never>(() => {}); // never answer
  process.kill(process.pid, "SIGKILL"); // as a crash would: no cleanup, no answer
}

if (db !== undefined || fault !== undefined) {
  const entry = process.argv[1];
  if (entry === undefined) throw new Error("stateguard preload: no server entry in argv");
  const sdks = findSdks(entry);
  let wrap: (server: object, registration: Registration) => Registration;
  if (db !== undefined) {
    if (keyedTools.length === 0) throw new Error("stateguard preload: STATEGUARD_KEYED_TOOLS is empty");
    const exclusive = process.env["STATEGUARD_IDEMPOTENCY_EXCLUSIVE"] === "1";
    // Without an exclusive store a dead process's key is never abandoned, so the declaration
    // would do nothing: refuse rather than let it look as if it did.
    if (idempotentTools.length > 0 && !exclusive)
      throw new Error("stateguard preload: STATEGUARD_IDEMPOTENT_TOOLS needs STATEGUARD_IDEMPOTENCY_EXCLUSIVE=1");
    // The replay rule: "absent" may run the call only when the original executor is proven
    // gone, which is what the exclusive store establishes.
    if (recoverySpec !== undefined && recoverySpec !== "" && !exclusive)
      throw new Error("stateguard preload: STATEGUARD_RECOVERY_CHECK needs STATEGUARD_IDEMPOTENCY_EXCLUSIVE=1");
    const check = recoverySpec ? await loadCheck(recoverySpec) : undefined;
    const notKeyed = idempotentTools.filter((name) => !keyedTools.includes(name));
    if (notKeyed.length > 0)
      throw new Error(`stateguard preload: STATEGUARD_IDEMPOTENT_TOOLS must be keyed tools: ${notKeyed.join(",")}`);
    const store = new IdempotencyStore(db, {
      scope: process.env["STATEGUARD_IDEMPOTENCY_SCOPE"] ?? "default",
      exclusive,
    });
    const keyed = new KeyedTools(store, {
      onPoint: async (point: KeyedPoint, tool: string) => {
        await atPoint(point, tool);
        if (point === "after_record") await atPoint("hang_after_record", tool);
      },
    });
    const plain = keyedTools.filter((name) => !idempotentTools.includes(name));
    if (plain.length > 0 && check === undefined) keyed.twoPhase(plain);
    for (const name of check === undefined ? [] : plain)
      keyed.twoPhase(name, { recover: async (key, args) => asRecovery(await check!(name, key, args)) });
    if (idempotentTools.length > 0) keyed.twoPhase(idempotentTools, { recover: () => Recovery.rerun() });
    wrap = (server, registration) => keyed.registration(server, registration);
    const declared = idempotentTools.length > 0 ? `, declared idempotent ${idempotentTools.join(",")}` : "";
    const checked = check !== undefined ? `, recovery check ${recoverySpec}` : "";
    process.stderr.write(`stateguard preload: keyed ${keyedTools.join(",")} (store ${db}, scope ${store.scope}${declared}${checked})\n`);
  } else {
    // Fault-only: the same crash points around the unmodified handler, no keys.
    wrap = (_server, registration) => {
      const [schema, handler] = registration;
      if (methodOf(schema) !== "tools/call" || typeof handler !== "function") return registration;
      const faulty: RequestHandler = async (request, extra) => {
        const params = (request as { params?: { name?: unknown } } | undefined)?.params;
        const tool = typeof params?.name === "string" ? params.name : "";
        await atPoint("before_begin", tool);
        await atPoint("after_begin", tool);
        const result: unknown = await (handler as RequestHandler)(request, extra);
        await atPoint("after_effect", tool);
        await atPoint("after_record", tool);
        await atPoint("hang_after_record", tool);
        return result;
      };
      return [schema, faulty];
    };
  }
  // A CommonJS server (as @adyen/mcp is built) loads the SDK's CJS build: a different Server class
  // from the ESM one. Wrap both, once each, of every SDK copy found.
  type ServerClass = { prototype: { setRequestHandler: (...registration: Registration) => void } };
  const classes = new Set<ServerClass>();
  for (const { root, subpath } of sdks) {
    try {
      const { Server } = (await import(pathToFileURL(sdkModule(root, subpath)).href)) as { Server: ServerClass };
      if (Server === undefined) throw new Error(`no Server in ${root}`);
      classes.add(Server);
    } catch (error) {
      // With both SDKs installed, the server may never load the one that does not load here.
      if (sdks.length === 1) throw error;
      process.stderr.write(`stateguard preload: skipped ${root}: ${String(error)}\n`);
      continue;
    }
    let cjsPath: string | undefined;
    try {
      cjsPath = sdkModule(root, subpath, "require");
    } catch {
      cjsPath = undefined; // the SDK publishes no CommonJS build: nothing more to wrap
    }
    if (cjsPath !== undefined && existsSync(cjsPath)) {
      const required = (createRequire(import.meta.url)(cjsPath) as { Server?: ServerClass }).Server;
      if (required !== undefined) classes.add(required);
    }
  }
  if (classes.size === 0) throw new Error("stateguard preload: no MCP SDK could be loaded");
  for (const cls of classes) {
    const original = cls.prototype.setRequestHandler; // 2.x inherits it: this puts one on Server itself
    cls.prototype.setRequestHandler = function (this: object, ...registration: Registration) {
      return original.apply(this, wrap(this, registration));
    };
  }
}
