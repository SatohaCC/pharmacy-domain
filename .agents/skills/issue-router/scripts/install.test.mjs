import assert from "node:assert/strict";
import * as fs from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

const source = fs.readFileSync(new URL("install.mjs", import.meta.url), "utf8")
  .replace(/^import .*;$/gm, "")
  .replaceAll("import.meta.url", "moduleUrl");

test("主 checkout と版を検査し、使用中の版を守り、指定先に退避して導入する", t => {
  const directory = fs.mkdtempSync(join(tmpdir(), "router-install-"));
  t.after(() => fs.rmSync(directory, { recursive: true, force: true }));
  const destination = join(directory, "issue-router.ts");
  const previous = "  version: 36,";
  fs.writeFileSync(destination, previous);
  function install(version, { linked = false, paused = false } = {}) {
    runInNewContext(source, {
      ...fs, join, resolve, URL, moduleUrl: import.meta.url,
      process: { argv: ["node", "install", "project", String(version)], env: { T3CODE_WORKFLOWS: directory } },
      execFileSync(program, args) {
        if (program === "t3") return paused && args.includes("paused")
          ? '[{"workflow":"issue-router","version":36}]' : "[]";
        if (args.includes("--absolute-git-dir") && linked) return "linked";
        if (args.includes("remote")) return "https://github.com/example/repo.git";
        return "root";
      },
    });
  }
  assert.throws(() => install(37, { linked: true }), /主 checkout/);
  assert.throws(() => install(37, { paused: true }), /未終了/);
  assert.equal(fs.readFileSync(destination, "utf8"), previous);
  install(38);
  assert.equal(fs.readFileSync(destination + ".v36.bak", "utf8"), previous);
  const installed = fs.readFileSync(destination, "utf8");
  assert.match(installed, /"version": 38/);
  for (const version of [37, 38]) assert.throws(() => install(version), /新しい版/);
  assert.equal(fs.readFileSync(destination, "utf8"), installed);
});
