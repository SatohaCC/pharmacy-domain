import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { fileURLToPath } from "node:url";

const SCRIPT_PATH = fileURLToPath(new URL("./check-dependencies.mts", import.meta.url));

function withTempRoot(run: (root: string) => void): void {
  const root = mkdtempSync(path.join(os.tmpdir(), "deps-test-"));
  try {
    run(root);
  } finally {
    assert.equal(path.dirname(root), os.tmpdir());
    rmSync(root, { recursive: true, force: true });
  }
}

function writeJson(root: string, relPath: string, value: unknown): void {
  const fullPath = path.join(root, relPath);
  mkdirSync(path.dirname(fullPath), { recursive: true });
  writeFileSync(fullPath, JSON.stringify(value, null, 2), "utf8");
}

function runCli(args: readonly string[]) {
  return spawnSync(process.execPath, [SCRIPT_PATH, ...args], { encoding: "utf8" });
}

test("TC-03: カスタム設定のワークスペース不足依存・Biome不一致を検出し、解消後に成功する", () => {
  withTempRoot((root) => {
    writeJson(root, ".agents/project/config/dependencies.config.json", {
      workspaces: [".", "packages/app"],
      biomeChecks: [{ configPath: "packages/app/biome.json", packageDir: "packages/app" }],
    });
    writeJson(root, "package.json", { devDependencies: { concurrently: "*" } });
    writeJson(root, "packages/app/package.json", {
      dependencies: { zod: "*", optional: "*" },
      devDependencies: { "@types/node": "*" },
      optionalDependencies: { optional: "*" },
    });

    const missing = runCli([
      "--root",
      root,
      "--config",
      ".agents/project/config/dependencies.config.json",
    ]);
    assert.equal(missing.status, 1);
    assert.match(missing.stderr, /^package\.json: concurrently が未インストールです。$/m);
    assert.match(
      missing.stderr,
      /^packages\/app\/package\.json: @types\/node が未インストールです。$/m,
    );
    assert.match(missing.stderr, /^packages\/app\/package\.json: zod が未インストールです。$/m);
    assert.doesNotMatch(missing.stderr, /optional/);
    assert.match(missing.stderr, /pnpm install --frozen-lockfile/);

    for (const pkg of [
      "node_modules/concurrently",
      "packages/app/node_modules/zod",
      "packages/app/node_modules/@types/node",
    ]) {
      writeJson(root, `${pkg}/package.json`, {});
    }

    const installed = runCli([
      "--root",
      root,
      "--config",
      ".agents/project/config/dependencies.config.json",
    ]);
    assert.equal(installed.status, 0, installed.stderr);

    writeJson(root, "packages/app/biome.json", {
      $schema: "https://biomejs.dev/schemas/2.6.7/schema.json",
    });
    writeJson(root, "packages/app/node_modules/@biomejs/biome/package.json", { version: "2.6.8" });

    const mismatched = runCli([
      "--root",
      root,
      "--config",
      ".agents/project/config/dependencies.config.json",
    ]);
    assert.equal(mismatched.status, 1);
    assert.match(mismatched.stderr, /packages\/app\/biome\.json の \$schema \(2\.6\.7\)/);

    writeJson(root, "packages/app/biome.json", {
      $schema: "https://biomejs.dev/schemas/2.6.8/schema.json",
    });
    const aligned = runCli([
      "--root",
      root,
      "--config",
      ".agents/project/config/dependencies.config.json",
    ]);
    assert.equal(aligned.status, 0, aligned.stderr);
  });
});

test("TC-03: 設定欠落・不正JSON・パストラバーサルを非ゼロ終了で拒否する", () => {
  withTempRoot((root) => {
    const missingCfg = runCli(["--root", root, "--config", ".agents/project/config/missing.json"]);
    assert.equal(missingCfg.status, 1);
    assert.ok(missingCfg.stderr.length > 0);

    mkdirSync(path.join(root, ".agents/project/config"), { recursive: true });
    writeFileSync(path.join(root, ".agents/project/config/broken.json"), "{ invalid", "utf8");
    const broken = runCli(["--root", root, "--config", ".agents/project/config/broken.json"]);
    assert.equal(broken.status, 1);
    assert.ok(broken.stderr.length > 0);

    writeJson(root, ".agents/project/config/escape.json", { workspaces: ["../outside"] });
    const escaped = runCli(["--root", root, "--config", ".agents/project/config/escape.json"]);
    assert.equal(escaped.status, 1);
    assert.ok(escaped.stderr.length > 0);

    const escapedCfgPath = runCli(["--root", root, "--config", "../outside.json"]);
    assert.equal(escapedCfgPath.status, 1);
    assert.ok(escapedCfgPath.stderr.length > 0);

    const outsideDir = mkdtempSync(path.join(os.tmpdir(), "deps-outside-"));
    try {
      const linkType = process.platform === "win32" ? "junction" : "dir";
      symlinkSync(outsideDir, path.join(root, "ext-ws"), linkType);
      writeJson(root, ".agents/project/config/sym-ws.json", { workspaces: ["ext-ws"] });
      const symWs = runCli(["--root", root, "--config", ".agents/project/config/sym-ws.json"]);
      assert.equal(symWs.status, 1);
      assert.ok(symWs.stderr.length > 0);

      writeJson(root, ".agents/project/config/sym-biome-cfg.json", {
        workspaces: ["."],
        biomeChecks: [{ configPath: "ext-ws/biome.json", packageDir: "." }],
      });
      const symBiomeCfg = runCli([
        "--root",
        root,
        "--config",
        ".agents/project/config/sym-biome-cfg.json",
      ]);
      assert.equal(symBiomeCfg.status, 1);
      assert.ok(symBiomeCfg.stderr.length > 0);

      writeJson(root, ".agents/project/config/sym-biome-pkg.json", {
        workspaces: ["."],
        biomeChecks: [{ configPath: "biome.json", packageDir: "ext-ws" }],
      });
      const symBiomePkg = runCli([
        "--root",
        root,
        "--config",
        ".agents/project/config/sym-biome-pkg.json",
      ]);
      assert.equal(symBiomePkg.status, 1);
      assert.ok(symBiomePkg.stderr.length > 0);
    } finally {
      assert.equal(path.dirname(outsideDir), os.tmpdir());
      rmSync(outsideDir, { recursive: true, force: true });
    }

    // AC-03: ディレクトリ指定・バックスラッシュ・絶対パス・途中 ".."・非オブジェクト JSON を拒否する
    mkdirSync(path.join(root, ".agents/project/config/dir-cfg"), { recursive: true });
    const dirCfg = runCli(["--root", root, "--config", ".agents/project/config/dir-cfg"]);
    assert.equal(dirCfg.status, 1);
    assert.ok(dirCfg.stderr.length > 0);

    for (const [idx, badConfig] of [
      { workspaces: ["packages\\app"] },
      { workspaces: ["/abs/path"] },
      { workspaces: ["foo/../bar"] },
      [],
      null,
    ].entries()) {
      const rel = `.agents/project/config/invalid-${idx}.json`;
      writeJson(root, rel, badConfig);
      const res = runCli(["--root", root, "--config", rel]);
      assert.equal(res.status, 1, rel);
      assert.ok(res.stderr.length > 0, rel);
    }
  });
});
