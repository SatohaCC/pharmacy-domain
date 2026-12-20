import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { reviewSection, tokenStream, topics, validateReview } from "./implementation-review.mts";

const claim = "scripts/probe.mts:1 | 欠落した記録を許可する | scripts/probe.test.mts | 記録の欠落を拒否";
const section = topics.map((topic) => `- ${topic}: ${claim}`).join("\n");
const body = `## 実装者の振り返り\n<!-- 記入方法 -->\n${section}\n\n## 検証結果\n`;
const paths = new Set(["scripts/probe.mts"]);
const read = (file: string) => file === "scripts/probe.test.mts" ? 'test("記録の欠落を拒否", () => { expect(1).toBe(1); });' : "probe";

test("本文の振り返りを検証し、欄の欠落・空欄・プレースホルダを拒否する", () => {
  assert.doesNotThrow(() => validateReview(reviewSection(body), paths, read, false));
  assert.throws(() => reviewSection("## 検証結果"), /振り返り欄/);
  for (const invalid of ["", "<記入>"]) {
    assert.throws(() => validateReview(section.replace(claim, invalid), paths, read, false), /形式/);
  }
});

test("差分外のパスと宣言されていないテスト名を拒否する", () => {
  assert.throws(() => validateReview(section.replace("probe.mts:1", "unrelated.mts:1"), paths, read, false), /差分内/);
  assert.throws(() => validateReview(section.replace("記録の欠落を拒否", "存在しないテスト"), paths, read, false), /宣言/);
});

test("パラメータ化されたテストを認識し、コメントアウトされた宣言を拒否する", () => {
  const matching = (file: string) => file.endsWith(".test.mts") ? 'it.each([false, true])("記録の欠落を拒否", () => { expect(1).toBe(1); });' : read(file);
  assert.doesNotThrow(() => validateReview(section, paths, matching, false));
  const commented = (file: string) => file.endsWith(".test.mts") ? "/*\n" + matching(file) + "\n*/" : read(file);
  assert.throws(() => validateReview(section, paths, commented, false), /宣言/);
});

test("実行手順のスタックコマンドは対象と非対話フラグを指定する", () => {
  const doc = readFileSync(new URL("../.agents/skills/dev-workflow/references/project-context.md", import.meta.url), "utf8");
  const native = doc.split("### 依存 PR の提出とマージ")[1]?.split("### 手作業スタック")[0];
  assert.ok(native);
  for (const [, command] of native.matchAll(/`(gh stack [^`]+)`/g)) {
    assert.match(command ?? "", /^gh stack (?:link .+ --remote origin|view --json|merge .+ --yes --merge)$/);
  }
  assert.match(native, /gh stack merge <最下層PR番号> --yes --merge/);
});

test("免除区分と軽微差分の組み合わせを検証する", () => {
  const commentOnly = [{ path: "scripts/probe.mts", before: "const value = 1;\n", after: "// 説明を追加\nconst value = 1;\n" }];
  for (const light of [true, false]) {
    for (const category of ["文書のみ", "コメントのみ", "整形のみ"]) {
      const exemption = "- 免除理由: " + category + " — 表記の統一";
      const validate = () => validateReview(exemption, paths, read, light, commentOnly);
      if (category === "文書のみ" && !light) {
        assert.throws(validate, /全観点|免除/);
      } else {
        assert.doesNotThrow(validate);
      }
      assert.throws(() => validateReview(exemption.replace("表記の統一", "<記入>"), paths, read, light, commentOnly), /全観点|免除/);
    }
  }
});

test("AC-01: 差分と無関係なコメントのみ・整形のみ免除と1文字理由を通さない", () => {
  const changed = [{ path: "scripts/probe.mts", before: "const value = 1;\n", after: "const value = 2;\n" }];
  for (const category of ["コメントのみ", "整形のみ"]) {
    assert.throws(
      () => validateReview(`- 免除理由: ${category} — 表記の統一`, paths, read, false, changed),
      /免除/,
    );
    // 差分情報が無い場合も免除を通さない（fail-closed）
    assert.throws(() => validateReview(`- 免除理由: ${category} — 表記の統一`, paths, read, false), /免除/);
    // 理由1文字は補助下限未満
    assert.throws(
      () => validateReview(`- 免除理由: ${category} — x`, paths, read, false, changed),
      /免除|全観点/,
    );
  }
  assert.throws(() => validateReview("- 免除理由: 文書のみ — x", paths, read, true), /免除|全観点/);
  // 文字列リテラルの中身が変わる変更は整形のみではない
  const stringChanged = [{ path: "scripts/probe.mts", before: 'const label = "a b";\n', after: 'const label = "ab";\n' }];
  assert.throws(
    () => validateReview("- 免除理由: 整形のみ — 表記の統一", paths, read, false, stringChanged),
    /免除/,
  );
  // 空テスト・skipテストを対応テストとして認めない
  for (const source of [
    'test("記録の欠落を拒否", () => {});',
    'test.skip("記録の欠落を拒否", () => { expect(1).toBe(1); });',
  ]) {
    assert.throws(() => validateReview(section, paths, (file) => file.endsWith(".test.mts") ? source : read(file), false), /宣言/);
  }
});

test("AC-02: トークン列が不変なコメント・整形のみと文書のみ免除は通る", () => {
  const formatted = [{ path: "scripts/probe.mts", before: "const label='a b';\n", after: '// 説明\nconst label = "a b";\n' }];
  assert.doesNotThrow(() => validateReview("- 免除理由: 整形のみ — 表記の統一", paths, read, false, formatted));
  assert.doesNotThrow(() => validateReview("- 免除理由: 文書のみ — 表記の統一", paths, read, true));
});

test("削除済みファイルの行を引用したときは振り返り欄のエラーを表示する", () => {
  assert.throws(() => validateReview(section, paths, () => undefined, false), /差分内のファイル・行/);
});

test("式本体のテストを振り返りの対応宣言として認める", () => {
  const expressionTest = (file: string) => file.endsWith(".test.mts")
    ? 'test("記録の欠落を拒否", () => expect(1).toBe(1));'
    : read(file);
  assert.doesNotThrow(() => validateReview(section, paths, expressionTest, false));
});

test("整形免除ではPython・YAMLの字下げとPython床除算の変更を検出する", () => {
  assert.notEqual(
    tokenStream("if allowed:\nnotify()\n", "scripts/probe.py"),
    tokenStream("if allowed:\n    notify()\n", "scripts/probe.py"),
  );
  assert.notEqual(
    tokenStream("jobs:\ncheck:\n  run: pnpm check\n", "workflow.yml"),
    tokenStream("jobs:\n  check:\n  run: pnpm check\n", "workflow.yml"),
  );
  assert.notEqual(
    tokenStream("count = total // 2\n", "scripts/probe.py"),
    tokenStream("count = total // 3\n", "scripts/probe.py"),
  );
  assert.equal(
    tokenStream("if allowed:\n    notify()\n", "scripts/probe.py"),
    tokenStream("if allowed:\n  notify()\n", "scripts/probe.py"),
  );
});
