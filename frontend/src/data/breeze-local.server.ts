import "@tanstack/react-start/server-only";
import { execFile, spawn } from "node:child_process";
import { existsSync } from "node:fs";
import path from "node:path";
import { z } from "zod";
import { collectionDefaults, istToday } from "@/lib/collection-dates";
import type { CollectionConfig } from "@/lib/collection";

const operation = z.object({
  operation_id: z.string().uuid(),
  job_id: z.string().uuid(),
  stock_id: z.string().uuid(),
  status: z.enum([
    "prepared",
    "submitting",
    "queued",
    "running",
    "downloading",
    "verified",
    "importing",
    "completed",
    "waiting_retry",
    "failed",
    "attention_required",
  ]),
  remote_status: z.enum(["queued", "running", "completed", "failed"]).nullable(),
  replacement_policy: z.enum(["reject", "replace-breeze", "replace-any"]),
  updated_at: z.string(),
  rows_processed: z.number().int().nonnegative().nullable(),
  error: z
    .object({ code: z.string().regex(/^[a-z_]{1,40}$/), message: z.string().max(250) })
    .nullable(),
});
const envelope = z.object({ ok: z.literal(true), operation });
export type LocalOperation = z.infer<typeof operation>;
const failure = (operationId?: string) => ({
  ok: false as const,
  error: {
    code: "local_error",
    message:
      "Local collection could not complete. Check private configuration and operation status.",
  },
  ...(operationId ? { operation_id: operationId } : {}),
});

function runtime() {
  if (process.env["LOCAL_BREEZE_COLLECTION_ENABLED"] !== "true")
    throw new Error("Collection is disabled.");
  const root = process.env["STOCK_RESEARCH_PROJECT_ROOT"];
  if (!root || !path.isAbsolute(root)) throw new Error("Configure the project root.");
  const script = path.join(root, "scripts", "local_breeze.py");
  const python = path.join(
    root,
    ".venv",
    process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
  );
  if (
    !existsSync(script) ||
    !existsSync(python) ||
    !existsSync(path.join(root, "pyproject.toml"))
  ) {
    throw new Error("Local runtime unavailable.");
  }
  // Root .env supplies the Python pipeline's database settings. Do not inherit the
  // frontend's read-only DATABASE_URL or any Breeze SDK credentials.
  const env: NodeJS.ProcessEnv = {};
  for (const [key, value] of Object.entries(process.env)) {
    if (
      ["SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP", "LANG", "LC_ALL"].includes(
        key.toUpperCase(),
      ) ||
      key.startsWith("LOCAL_BREEZE_") ||
      ["BREEZE_BRIDGE_URL", "BREEZE_BRIDGE_TOKEN"].includes(key)
    ) {
      env[key] = value;
    }
  }
  return { root, script, python, env };
}

function rawRequest(
  command: "prepare" | "status" | "capabilities",
  data: unknown,
): Promise<unknown> {
  const config = runtime();
  return new Promise((resolve, reject) => {
    const child = execFile(
      config.python,
      [config.script, command],
      {
        cwd: config.root,
        env: config.env,
        windowsHide: true,
        shell: false,
        timeout: 15000,
        maxBuffer: 65536,
        encoding: "utf8",
      },
      (error, stdout) => {
        try {
          if (error) throw new Error("Local command failed.");
          resolve(JSON.parse(stdout));
        } catch {
          reject(new Error("Local command failed."));
        }
      },
    );
    child.stdin?.on("error", () => {});
    child.stdin?.end(JSON.stringify(data));
  });
}

async function request(command: "prepare" | "status", data: unknown): Promise<LocalOperation> {
  const expected =
    command === "status"
      ? z.object({ operation_id: z.string().uuid() }).parse(data)
      : z
          .object({
            stock_id: z.string().uuid(),
            replacement_policy: z
              .enum(["reject", "replace-breeze", "replace-any"])
              .default("reject"),
          })
          .parse(data);
  const value = envelope.parse(await rawRequest(command, data)).operation;
  if (
    ("operation_id" in expected && value.operation_id !== expected.operation_id) ||
    ("stock_id" in expected &&
      (value.stock_id !== expected.stock_id ||
        value.replacement_policy !== expected.replacement_policy))
  ) {
    throw new Error("Operation identity mismatch.");
  }
  return value;
}

export async function historicalCollectionConfig(): Promise<CollectionConfig> {
  const base = { today: istToday(), defaults: collectionDefaults(), max_range_days: 1097 };
  if (process.env["LOCAL_BREEZE_COLLECTION_ENABLED"] !== "true")
    return { ...base, enabled: false, supported_symbols: [] };
  try {
    const result = z
      .object({
        ok: z.literal(true),
        capabilities: z.object({
          supported_symbols: z.array(z.string()),
          max_range_days: z.number().int().positive(),
        }),
      })
      .parse(await rawRequest("capabilities", {}));
    return { ...base, ...result.capabilities, enabled: true };
  } catch {
    return { ...base, enabled: false, supported_symbols: [] };
  }
}

function launch(operationId: string): Promise<void> {
  const config = runtime();
  return new Promise((resolve, reject) => {
    const child = spawn(config.python, [config.script, "run"], {
      cwd: config.root,
      env: config.env,
      windowsHide: true,
      shell: false,
      detached: true,
      stdio: ["pipe", "ignore", "ignore"],
    });
    child.stdin?.on("error", () => {});
    child.once("error", () => reject(new Error("Worker could not start.")));
    child.once("spawn", () => {
      child.stdin?.end(JSON.stringify({ operation_id: operationId }));
      child.unref();
      resolve();
    });
  });
}

async function startWorker(value: LocalOperation) {
  if (!["completed", "failed", "attention_required"].includes(value.status))
    await launch(value.operation_id);
  return { ok: true as const, operation: value };
}

export async function prepareLocalCollection(input: unknown) {
  let value: LocalOperation | undefined;
  try {
    value = await request("prepare", input);
    return await startWorker(value);
  } catch {
    return failure(value?.operation_id);
  }
}
export async function readLocalCollection(operationId: string) {
  try {
    return { ok: true as const, operation: await request("status", { operation_id: operationId }) };
  } catch {
    return failure();
  }
}
export async function resumeLocalCollection(operationId: string) {
  try {
    return await startWorker(await request("status", { operation_id: operationId }));
  } catch {
    return failure(operationId);
  }
}
