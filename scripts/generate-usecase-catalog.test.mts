import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, mkdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { test, type TestContext } from "node:test";
import { fileURLToPath } from "node:url";

const spec = "frontend/e2e/example.spec.ts";
const doc = "docs/pharmacy/01-organization/use-cases/example.md";

function fixture(t: TestContext) {
  const root = mkdtempSync(path.join(tmpdir(), "usecase-catalog-"));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  function write(file: string, content: string) {
    const target = path.join(root, file);
    mkdirSync(path.dirname(target), { recursive: true });
    writeFileSync(target, content, "utf8");
  }
  function setTitle(title: string) {
    write(spec, `/** 対応ユースケース: ${doc} */\ntest("${title}", () => {});\n`);
  }
  write(doc, "# 業務仕様\n");
  setTitle("初回の振る舞い");
  const script = fileURLToPath(new URL("./generate-usecase-catalog.mts", import.meta.url));
  return {
    write,
    setTitle,
    read: () => readFileSync(path.join(root, "docs/usecase-catalog.md"), "utf8"),
    run: (...args: string[]) =>
      spawnSync(process.execPath, [script, "--root", root, ...args], { encoding: "utf8" }),
  };
}

test("AC-01: 入力源を明記した一覧を再現可能に生成する", (t) => {
  const files = fixture(t);
  assert.equal(files.run().status, 0);
  const first = files.read();
  assert.match(first, /初回の振る舞い/);
  assert.match(first, /\.\.\/frontend\/e2e\/example\.spec\.ts/);
  assert.match(first, /手で編集しない/);
  assert.equal(files.run().status, 0);
  assert.equal(files.read(), first);
});

test("AC-02: 手編集を検出し、検査は出力を更新しない", (t) => {
  const files = fixture(t);
  assert.equal(files.run().status, 0);
  files.write("docs/usecase-catalog.md", "手編集");
  const result = files.run("--check");
  assert.equal(result.status, 1);
  assert.match(result.stderr, /pnpm gen:usecase-catalog/);
  assert.equal(files.read(), "手編集");
});

test("AC-03: テスト変更後に検査が失敗し、再生成後に通る", (t) => {
  const files = fixture(t);
  assert.equal(files.run().status, 0);
  files.setTitle("変更した振る舞い");
  assert.equal(files.run("--check").status, 1);
  assert.equal(files.run().status, 0);
  assert.match(files.read(), /変更した振る舞い/);
  assert.equal(files.run("--check").status, 0);
});
