// @vitest-environment node
import { EventEmitter } from "node:events";
import fs from "node:fs";
import path from "node:path";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const mocks = vi.hoisted(() => ({ execFile: vi.fn(), spawn: vi.fn(), existsSync: vi.fn() }));
vi.mock("@tanstack/react-start/server-only", () => ({}));
vi.mock("node:child_process", () => ({ execFile: mocks.execFile, spawn: mocks.spawn }));
vi.mock("node:fs", async (original) => ({
  ...(await original<typeof import("node:fs")>()),
  existsSync: mocks.existsSync,
}));

import {
  historicalCollectionConfig,
  prepareLocalCollection,
  readLocalCollection,
  resumeLocalCollection,
} from "@/data/breeze-local.server";

const id = "00000000-0000-4000-8000-000000000001";
const value = {
  operation_id: id,
  job_id: id,
  stock_id: id,
  status: "prepared",
  remote_status: null,
  replacement_policy: "reject",
  updated_at: "2026-12-01T00:00:00+00:00",
  rows_processed: null,
  error: null,
};
function child() {
  return Object.assign(new EventEmitter(), {
    stdin: { on: vi.fn(), end: vi.fn() },
    unref: vi.fn(),
  });
}

beforeEach(() => {
  vi.stubEnv("LOCAL_BREEZE_COLLECTION_ENABLED", "true");
  vi.stubEnv("STOCK_RESEARCH_PROJECT_ROOT", path.resolve(".."));
  vi.stubEnv("DATABASE_URL", "DO_NOT_FORWARD_READONLY_FRONTEND_URL");
  vi.stubEnv("BREEZE_API_SECRET", "DO_NOT_FORWARD_SDK_SECRET");
  mocks.existsSync.mockReturnValue(true);
  mocks.execFile.mockImplementation((_python, _args, _options, callback) => {
    const process = child();
    queueMicrotask(() => callback(null, JSON.stringify({ ok: true, operation: value })));
    return process;
  });
  mocks.spawn.mockImplementation(() => {
    const process = child();
    queueMicrotask(() => process.emit("spawn"));
    return process;
  });
});
afterEach(() => {
  vi.unstubAllEnvs();
  vi.clearAllMocks();
});

describe("local Python operation boundary", () => {
  it("retains the prepared operation reference if the background launcher fails", async () => {
    mocks.spawn.mockImplementation(() => {
      const process = child();
      queueMicrotask(() => process.emit("error", new Error("PRIVATE_LAUNCH_DETAIL")));
      return process;
    });
    const result = await prepareLocalCollection({ stock_id: id, replacement_policy: "reject" });
    expect(result.ok).toBe(false);
    expect(result).toHaveProperty("operation_id", id);
    expect(JSON.stringify(result)).not.toContain("PRIVATE_LAUNCH_DETAIL");
  });
  it("reads disabled capabilities without spawning Python or reading database configuration", async () => {
    vi.stubEnv("LOCAL_BREEZE_COLLECTION_ENABLED", "false");
    expect((await historicalCollectionConfig()).enabled).toBe(false);
    expect(mocks.execFile).not.toHaveBeenCalled();
  });
  it("uses fixed paths, stdin JSON and hidden shell-free subprocesses", async () => {
    const input = {
      stock_id: id,
      from_date: "2023-11-28",
      to_date: "2026-11-27",
      replacement_policy: "reject",
    };
    const result = await prepareLocalCollection(input);
    expect(result.ok).toBe(true);
    const [python, args, options] = mocks.execFile.mock.calls[0]!;
    expect(python).toBe(
      path.join(
        path.resolve(".."),
        ".venv",
        process.platform === "win32" ? "Scripts/python.exe" : "bin/python",
      ),
    );
    expect(args).toEqual([path.join(path.resolve(".."), "scripts", "local_breeze.py"), "prepare"]);
    expect(options.shell).toBe(false);
    expect(options.windowsHide).toBe(true);
    expect(options.env["DATABASE_URL"]).toBeUndefined();
    expect(options.env["BREEZE_API_SECRET"]).toBeUndefined();
    expect(mocks.execFile.mock.results[0]!.value.stdin.end).toHaveBeenCalledWith(
      JSON.stringify(input),
    );
    expect(mocks.spawn.mock.calls[0]![1]).toEqual([args[0], "run"]);
    expect(mocks.spawn.mock.calls[0]![2]).toMatchObject({
      detached: true,
      shell: false,
      windowsHide: true,
    });
  });

  it("reads operation status without launching another worker", async () => {
    expect((await readLocalCollection(id)).ok).toBe(true);
    expect(mocks.execFile.mock.calls[0]![1][1]).toBe("status");
    expect(mocks.spawn).not.toHaveBeenCalled();
  });

  it("does not restart completed or uncertain imports", async () => {
    for (const state of ["completed", "attention_required"]) {
      mocks.execFile.mockImplementation((_p, _a, _o, callback) => {
        queueMicrotask(() =>
          callback(null, JSON.stringify({ ok: true, operation: { ...value, status: state } })),
        );
        return child();
      });
      expect((await resumeLocalCollection(id)).ok).toBe(true);
    }
    expect(mocks.spawn).not.toHaveBeenCalled();
  });

  it("is disabled by default and never forwards subprocess errors", async () => {
    vi.stubEnv("LOCAL_BREEZE_COLLECTION_ENABLED", "false");
    expect((await prepareLocalCollection({ stock_id: id, replacement_policy: "reject" })).ok).toBe(
      false,
    );
    expect(mocks.execFile).not.toHaveBeenCalled();
    vi.stubEnv("LOCAL_BREEZE_COLLECTION_ENABLED", "true");
    mocks.execFile.mockImplementation((_p, _a, _o, callback) => {
      queueMicrotask(() => callback(new Error("SECRET_FROM_PROCESS"), "SECRET_FROM_PROCESS"));
      return child();
    });
    expect(JSON.stringify(await readLocalCollection(id))).not.toContain("SECRET_FROM_PROCESS");
  });

  it("keeps the query pool read-only and collection actions server-side", () => {
    const database = fs.readFileSync(path.resolve("src/data/database.server.ts"), "utf8");
    const actions = fs.readFileSync(path.resolve("src/data/stock-functions.ts"), "utf8");
    const local = fs.readFileSync(path.resolve("src/data/breeze-local.server.ts"), "utf8");
    expect(database).toContain("default_transaction_read_only=on");
    expect(actions).toContain('startHistoricalCollection = createServerFn({ method: "POST" })');
    expect(actions).toContain('await import("./breeze-local.server")');
    expect(local).toContain("@tanstack/react-start/server-only");
    expect(local).not.toMatch(/INSERT\s+INTO|UPDATE\s+daily_prices|DELETE\s+FROM/i);
    expect(local).not.toContain('from "pg"');
  });
});

it("rejects mismatched IPC operation identities and replacement policies before launching", async () => {
  const input = { stock_id: id, replacement_policy: "reject" };
  mocks.execFile.mockImplementation((_python, _args, _options, callback) => {
    queueMicrotask(() =>
      callback(
        null,
        JSON.stringify({ ok: true, operation: { ...value, replacement_policy: "replace-any" } }),
      ),
    );
    return child();
  });
  expect((await prepareLocalCollection(input)).ok).toBe(false);
  expect(mocks.spawn).not.toHaveBeenCalled();
  expect((await readLocalCollection("00000000-0000-4000-8000-000000000099")).ok).toBe(false);
  expect((await resumeLocalCollection("00000000-0000-4000-8000-000000000099")).ok).toBe(false);
  expect(mocks.spawn).not.toHaveBeenCalled();
});
