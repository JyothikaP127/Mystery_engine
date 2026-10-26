/**
 * Starts the application for the end-to-end run and stops it afterwards.
 *
 * The server (backend/scripts/e2e_server.py) is spawned directly, without a
 * shell, and the whole process tree is stopped in teardown. On Windows the
 * Python launcher starts a child interpreter, so `taskkill /T` is used; on
 * other systems the server gets its own process group, which is signalled.
 * (Playwright's built-in webServer left the Windows tree running and the run
 * waited minutes for it to exit.)
 */
import { spawn, spawnSync, type ChildProcess } from "node:child_process";
import { randomBytes, randomUUID } from "node:crypto";
import { createWriteStream, mkdirSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));

const PORT = Number(process.env.E2E_PORT ?? 8123);
const ROOT = path.resolve(HERE, "..", "..");
const isWindows = process.platform === "win32";
const python = process.env.E2E_PYTHON ?? (isWindows ? path.join(ROOT, "backend", ".venv", "Scripts", "python.exe") : "python");

async function waitForHealth(child: ChildProcess, timeoutMs: number): Promise<void> {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`e2e server exited early (code ${child.exitCode}); see test-results/e2e-server.log`);
    try {
      const r = await fetch(`http://127.0.0.1:${PORT}/api/health`);
      if (r.ok) return;
    } catch {
      // not listening yet
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error("e2e server did not become healthy in time; see test-results/e2e-server.log");
}

function stop(child: ChildProcess): void {
  if (child.pid === undefined || child.exitCode !== null) return;
  if (isWindows) spawnSync("taskkill", ["/pid", String(child.pid), "/T", "/F"], { stdio: "ignore" });
  else {
    try {
      process.kill(-child.pid, "SIGTERM"); // the whole group
    } catch {
      child.kill("SIGTERM");
    }
  }
}

/**
 * Legacy keyed drafts (made without an account, as in Phase 5), one per
 * browser project. In production nobody can create these any more, so the
 * server script inserts them; journey 6 claims them. Random keys per run.
 * Workers inherit process.env from global setup.
 */
function legacyDrafts(): string {
  const draft = () => ({ id: randomUUID(), token: randomBytes(32).toString("base64url") });
  return JSON.stringify({ desktop: draft(), phone: draft() });
}

export default async function globalSetup() {
  process.env.E2E_LEGACY_DRAFTS = legacyDrafts();
  try {
    const busy = await fetch(`http://127.0.0.1:${PORT}/api/health`);
    throw new Error(`Port ${PORT} is already in use (HTTP ${busy.status}). Stop that server first.`);
  } catch (error) {
    if (error instanceof Error && error.message.startsWith("Port ")) throw error;
  }
  const logDir = path.join(HERE, "..", "test-results");
  mkdirSync(logDir, { recursive: true });
  const log = createWriteStream(path.join(logDir, "e2e-server.log"));
  const child = spawn(python, [path.join(ROOT, "backend", "scripts", "e2e_server.py")], {
    cwd: path.join(ROOT, "backend"),
    env: { ...process.env, E2E_PORT: String(PORT) },
    detached: !isWindows,
    windowsHide: true,
    stdio: ["ignore", "pipe", "pipe"],
  });
  child.stdout?.pipe(log);
  child.stderr?.pipe(log);
  try {
    await waitForHealth(child, 180_000);
  } catch (error) {
    stop(child);
    throw error;
  }
  return async () => {
    stop(child);
    log.end();
  };
}
