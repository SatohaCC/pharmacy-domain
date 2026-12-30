import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { runBackendFormatting } from "./format-backend.mts";

const repoRoot = path.resolve(import.meta.dirname, "../..");
const formatFileScript = path.join(repoRoot, "scripts", "shared", "format-file.mts");

test("単一ファイルは整形のみ、一括処理は両環境とも安全な修正を行う", () => {
  const root = JSON.parse(readFileSync(new URL("../../package.json", import.meta.url), "utf8"));
  const frontend = JSON.parse(
    readFileSync(new URL("../../frontend/package.json", import.meta.url), "utf8"),
  );

  assert.equal(
    root.scripts.format,
    "pnpm format:frontend && pnpm format:backend && pnpm format:scripts",
  );
  assert.equal(root.scripts["format:frontend"], "pnpm --filter frontend format");
  assert.equal(
    root.scripts["format:file:frontend"],
    "node scripts/shared/format-file.mts frontend",
  );
  assert.equal(root.scripts["format:file:backend"], "node scripts/shared/format-file.mts backend");
  assert.equal(frontend.scripts["format:file"], "biome format --write");
  assert.match(frontend.scripts.format, /\bbiome check --write\b/);
  assert.equal(root.scripts["format:backend"], "node scripts/backend/format-backend.mts");
  assert.match(root.scripts["format:scripts"], /\bbiome check --write\b/);
  assert.doesNotMatch(frontend.scripts.format, /--unsafe/);
  assert.doesNotMatch(root.scripts["format:scripts"], /--unsafe/);
});

test("Ruff formatter runs after a lint failure and the combined command still fails", () => {
  const calls: string[][] = [];
  const result = runBackendFormatting((args) => {
    calls.push([...args]);
    return calls.length === 1
      ? { status: 1, output: "lint diagnostic\n" }
      : { status: 0, output: "formatted files\n" };
  });

  assert.deepEqual(calls, [
    ["check", "--fix", "--output-format", "concise", ".", "../scripts", "../.agents/skills"],
    ["format", ".", "../scripts", "../.agents/skills"],
  ]);
  assert.equal(result.exitCode, 1);
  assert.equal(result.output, "lint diagnostic\nformatted files\n");
});

test("root format:file commands format one root-relative file in each package", () => {
  const frontendDir = mkdtempSync(path.join(repoRoot, "frontend", "format-file-probe-"));
  const backendDir = mkdtempSync(path.join(repoRoot, "backend", "format-file-probe-"));
  const frontendFile = path.join(frontendDir, "probe.ts");
  const backendFile = path.join(backendDir, "probe.py");
  const frontendRelative = path.relative(repoRoot, frontendFile).replaceAll("\\", "/");
  const backendRelative = path.relative(repoRoot, backendFile).replaceAll("\\", "/");
  try {
    writeFileSync(frontendFile, "export const formatProbe={value:1}\n", "utf8");
    writeFileSync(backendFile, "format_probe={'value':1}\n", "utf8");

    const frontend = spawnSync(
      process.execPath,
      [formatFileScript, "frontend", "--", frontendRelative],
      {
        cwd: repoRoot,
        encoding: "utf8",
        timeout: 30_000,
      },
    );
    assert.equal(frontend.status, 0, (frontend.stdout ?? "") + (frontend.stderr ?? ""));
    assert.match(readFileSync(frontendFile, "utf8"), /formatProbe = \{ value: 1 \}/);

    const backend = spawnSync(
      process.execPath,
      [formatFileScript, "backend", "--", backendRelative],
      {
        cwd: repoRoot,
        encoding: "utf8",
        timeout: 30_000,
      },
    );
    assert.equal(backend.status, 0, (backend.stdout ?? "") + (backend.stderr ?? ""));
    assert.equal(readFileSync(backendFile, "utf8"), 'format_probe = {"value": 1}\n');
  } finally {
    rmSync(frontendDir, { recursive: true, force: true });
    rmSync(backendDir, { recursive: true, force: true });
  }
});
