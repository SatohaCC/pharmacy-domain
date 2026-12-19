import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { reviewSection, topics, validateReview } from "./implementation-review.mts";

const claim = "scripts/probe.mts:1 | 欠落した記録を許可する | scripts/probe.test.mts | 記録の欠落を拒否";
const section = topics.map((topic) => `- ${topic}: ${claim}`).join("\n");
const body = `## 実装者の振り返り\n<!-- 記入方法 -->\n${section}\n\n## 検証結果\n`;
const paths = new Set(["scripts/probe.mts"]);
const read = (file: string) => file === "scripts/probe.test.mts" ? 'test("記録の欠落を拒否", () => {});' : "probe";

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
  const matching = (file: string) => file.endsWith(".test.mts") ? 'it.each([false, true])("記録の欠落を拒否", () => {});' : read(file);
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
