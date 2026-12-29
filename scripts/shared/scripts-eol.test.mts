import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { test } from "node:test";

const root = resolve(import.meta.dirname, "../..");
const biome = join(root, "frontend/node_modules/@biomejs/biome/bin/biome");

for (const autocrlf of [true, false]) {
  test(`core.autocrlf=${autocrlf} で scripts が LF で展開され、整形違反だけを検出する`, (t) => {
    const dir = mkdtempSync(join(tmpdir(), "scripts-eol-"));
    t.after(() => rmSync(dir, { recursive: true, force: true }));
    const git = (...args: string[]) =>
      execFileSync("git", ["-c", `core.autocrlf=${autocrlf}`, ...args], {
        cwd: root,
        encoding: "utf8",
      });
    const files = git("ls-files", "-z", "--", "scripts/*.mts", "scripts/*.json")
      .split("\0")
      .filter(Boolean);
    assert.ok(files.some((file) => file.endsWith(".mts")));
    assert.ok(files.some((file) => file.endsWith(".json")));
    const cwd = join(dir, "scripts");

    git("checkout-index", `--prefix=${dir.replaceAll("\\", "/")}/`, "--", ...files);

    const crlf = files.filter((file) => readFileSync(join(dir, file), "utf8").includes("\r\n"));
    assert.deepEqual(crlf, []);
    git(`--work-tree=${dir}`, "diff", "--exit-code", "--", ...files);
    execFileSync(process.execPath, [biome, "check", "."], { cwd });

    writeFileSync(join(cwd, "invalid.mts"), "export const value=1;\n");
    const result = spawnSync(process.execPath, [biome, "check", "."], { cwd, encoding: "utf8" });

    assert.equal(result.status, 1);
    assert.match(result.stderr, /invalid\.mts format/);
  });
}
