import { execFileSync, spawn } from "node:child_process";
import { existsSync, mkdirSync, rmSync } from "node:fs";
import path from "node:path";
import { resolvePythonExe } from "../shared/tool-runner.mts";
import { resolveDisposableE2eDbPath } from "./e2e-db.mts";

const repoRoot = path.resolve(import.meta.dirname, "../..");
const backendDir = path.join(repoRoot, "backend");
const pythonPath = resolvePythonExe(repoRoot);
if (!pythonPath) {
  console.error("backend/.venv の Python が見つかりません。pnpm install を実行してください。");
  process.exit(1);
}

const backendPort = process.env.E2E_BACKEND_PORT?.trim() || "18000";
const e2eDatabaseUrl = process.env.E2E_DATABASE_URL?.trim();
const env: NodeJS.ProcessEnv = {
  ...process.env,
  CORS_ORIGINS: process.env.CORS_ORIGINS?.trim() || "http://localhost:13000,http://127.0.0.1:13000",
};

if (e2eDatabaseUrl) {
  env.DATABASE_URL = e2eDatabaseUrl;
  delete env.DATABASE_PATH;
} else {
  const dbPath = resolveDisposableE2eDbPath(repoRoot, process.env);
  mkdirSync(path.dirname(dbPath), { recursive: true });

  // 毎回クリーンな DB で E2E テストを開始するため、検証済みの E2E 専用 SQLite ファイルのみ削除する。
  for (const suffix of ["", "-wal", "-shm"]) {
    const target = `${dbPath}${suffix}`;
    if (existsSync(target)) {
      rmSync(target, { force: true });
    }
  }
  env.DATABASE_PATH = dbPath;
  delete env.DATABASE_URL;
}

execFileSync(pythonPath, ["-B", "-m", "alembic", "upgrade", "head"], {
  cwd: backendDir,
  env,
  stdio: "inherit",
});

const server = spawn(
  pythonPath,
  ["-B", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", backendPort],
  {
    cwd: backendDir,
    env,
    stdio: "inherit",
  },
);

const shutdown = (signal: NodeJS.Signals) => {
  if (!server.killed) {
    server.kill(signal);
  }
};

process.on("SIGINT", () => shutdown("SIGINT"));
process.on("SIGTERM", () => shutdown("SIGTERM"));

server.on("exit", (code) => {
  process.exit(code ?? 0);
});
