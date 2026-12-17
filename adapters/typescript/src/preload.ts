/**
 * Operator injection of the adapter into an **unmodified** TypeScript MCP
 * server (SDK 1.x), at process start:
 *
 *     STATEGUARD_IDEMPOTENCY_DB=/var/lib/sg/keys.db \
 *     STATEGUARD_IDEMPOTENCY_SCOPE=filesystem \
 *     STATEGUARD_KEYED_TOOLS=move_file \
 *       node --import /abs/path/adapters/typescript/src/preload.ts \
 *         node_modules/@modelcontextprotocol/server-filesystem/dist/index.js /data
 *
 * The server's files are not touched. The preload finds the SDK copy the
 * server itself will load (from the server entry's own `node_modules`, through
 * that package's `exports`), loads the same modules -- the ESM build and, for a
 * server written in CommonJS, the CJS build, whose `Server` is a different
 * class -- and wraps `Server.prototype.setRequestHandler` -- the SDK's public handler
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
import type { KeyedPoint, RequestHandler } from "./sdk.ts";

const FAULTS = ["before_begin", "after_begin", "after_effect", "after_record", "hang_after_record"] as const;
type Fault = (typeof FAULTS)[number];

function list(value: string | undefined): string[] {
  return (value ?? "")
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

/** The server's own copy of `@modelcontextprotocol/sdk`: the nearest one up from its entry. */
export function findSdk(entry: string): string {
  let dir = dirname(realpathSync(entry));
  for (;;) {
    const candidate = join(dir, "node_modules", "@modelcontextprotocol", "sdk");
    if (existsSync(join(candidate, "package.json"))) return candidate;
    const parent = dirname(dir);
    if (parent === dir) throw new Error(`stateguard preload: no @modelcontextprotocol/sdk above ${entry}`);
    dir = parent;
  }
}

/** Resolve a subpath of the SDK the way its `exports` map does for `import` or `require` (the `./*` pattern). */
export function sdkModule(sdkRoot: string, subpath: string, condition: "import" | "require" = "import"): string {
  const pkg = JSON.parse(readFileSync(join(sdkRoot, "package.json"), "utf8")) as {
    exports?: Record<string, unknown>;
  };
  const exact = pkg.exports?.[`./${subpath}`];
  const pattern = pkg.exports?.["./*"];
  const target = (exact ?? pattern) as { import?: unknown; require?: unknown } | string | undefined;
  const mapped = typeof target === "string" ? target : target?.[condition];
  if (typeof mapped !== "string") throw new Error(`stateguard preload: cannot resolve ${subpath} in ${sdkRoot}`);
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
  const sdkRoot = findSdk(entry);
  const { Server } = (await import(pathToFileURL(sdkModule(sdkRoot, "server/index.js")).href)) as {
    Server: { prototype: { setRequestHandler: (schema: unknown, handler: RequestHandler) => void } };
  };
  let wrap: (schema: unknown, handler: RequestHandler) => RequestHandler;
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
    wrap = (schema, handler) => keyed.wrapFor(schema, handler);
    const declared = idempotentTools.length > 0 ? `, declared idempotent ${idempotentTools.join(",")}` : "";
    const checked = check !== undefined ? `, recovery check ${recoverySpec}` : "";
    process.stderr.write(`stateguard preload: keyed ${keyedTools.join(",")} (store ${db}, scope ${store.scope}${declared}${checked})\n`);
  } else {
    // Fault-only: the same crash points around the unmodified handler, no keys.
    wrap = (schema, handler) =>
      methodOf(schema) !== "tools/call"
        ? handler
        : async (request, extra) => {
            const params = (request as { params?: { name?: unknown } } | undefined)?.params;
            const tool = typeof params?.name === "string" ? params.name : "";
            await atPoint("before_begin", tool);
            await atPoint("after_begin", tool);
            const result = await handler(request, extra);
            await atPoint("after_effect", tool);
            await atPoint("after_record", tool);
            await atPoint("hang_after_record", tool);
            return result;
          };
  }
  // A CommonJS server (`require("@modelcontextprotocol/sdk/...")`, as @adyen/mcp is built) loads the SDK's
  // CJS build: a different Server class from the ESM one imported above. Wrap that one too, once each.
  type ServerClass = { prototype: { setRequestHandler: (schema: unknown, handler: RequestHandler) => void } };
  const classes: ServerClass[] = [Server];
  let cjsPath: string | undefined;
  try {
    cjsPath = sdkModule(sdkRoot, "server/index.js", "require");
  } catch {
    cjsPath = undefined; // the SDK publishes no CommonJS build: nothing more to wrap
  }
  if (cjsPath !== undefined && existsSync(cjsPath)) {
    const required = (createRequire(import.meta.url)(cjsPath) as { Server?: ServerClass }).Server;
    if (required !== undefined && !classes.includes(required)) classes.push(required);
  }
  for (const cls of classes) {
    const original = cls.prototype.setRequestHandler;
    cls.prototype.setRequestHandler = function (this: unknown, schema: unknown, handler: RequestHandler) {
      return original.call(this, schema, wrap(schema, handler));
    };
  }
}
