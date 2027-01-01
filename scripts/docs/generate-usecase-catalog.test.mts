import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { type TestContext, test } from "node:test";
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
  write(doc, "---\ntype: UseCase\n---\n# 業務仕様\n");
  write(
    ".agents/project/config/okf.config.json",
    JSON.stringify({
      bundleDir: "docs/pharmacy",
      rootIndexPath: "docs/pharmacy/index.md",
      targetDocs: [doc],
      e2eDir: "frontend/e2e",
      e2eExcludedSpecs: [],
      usecaseCatalogPath: "docs/usecase-catalog.md",
      usecaseCatalogIntro: "入力源は E2E テスト注記です。",
    }),
  );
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

test("動的タイトルのテストを一覧に残す", (t) => {
  const files = fixture(t);
  // biome-ignore lint/suspicious/noTemplateCurlyInString: 動的タイトルのテンプレート文字列リテラルをテスト入力として渡す
  for (const title of ["title", '"prefix " + name', "`名称 ${name}`"]) {
    files.write(spec, `/** 対応ユースケース: ${doc} */\ntest(${title}, () => {});\n`);
    assert.equal(files.run().status, 0);
    assert.match(files.read(), /タイトルを静的に取得できないテスト/);
  }
});

test("実在する索引への誤った参照は生成・検査の両方で失敗する", (t) => {
  const files = fixture(t);
  const index = doc.replace("example.md", "index.md");
  files.write(index, "# 索引\n");
  files.write(spec, `/** 対応ユースケース: ${index} */\ntest("対応テスト", () => {});\n`);
  for (const args of [[], ["--check"]]) {
    const result = files.run(...args);
    assert.equal(result.status, 1);
    assert.match(result.stderr, /example\.spec\.ts:2:.*UseCase 文書ではありません: .*index\.md/);
  }
});

test("実行対象 E2E がない UseCase 文書を別節に掲載する", (t) => {
  const files = fixture(t);
  const uncovered = doc.replace("example.md", "uncovered.md");
  files.write(uncovered, "---\ntype: UseCase\n---\n# 未対応\n");
  assert.equal(files.run().status, 0);
  const [covered, missing] = files.read().split("## E2E 未対応のユースケース");
  assert.match(covered!, /example\.md/);
  assert.doesNotMatch(covered!, /uncovered\.md/);
  assert.match(missing!, /uncovered\.md/);
  assert.doesNotMatch(missing!, /example\.md/);
});
