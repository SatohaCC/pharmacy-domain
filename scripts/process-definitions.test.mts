import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";

const root = path.resolve(import.meta.dirname, "..");
const read = (rel: string) => readFileSync(path.join(root, rel), "utf8");

function skillFiles(dir: string): string[] {
  return readdirSync(path.join(root, dir), { withFileTypes: true }).flatMap((entry) => {
    const rel = `${dir}/${entry.name}`;
    if (entry.isDirectory()) return entry.name === "graphify" ? [] : skillFiles(rel);
    return entry.name.endsWith(".md") ? [rel] : [];
  });
}

test("AC-01: 上位・下位モデルという主体定義が Skill とテンプレートに残っていない", () => {
  const files = [
    ...skillFiles(".agents/skills"),
    ".github/PULL_REQUEST_TEMPLATE.md",
    ...readdirSync(path.join(root, ".github/ISSUE_TEMPLATE")).map(
      (name) => `.github/ISSUE_TEMPLATE/${name}`,
    ),
  ];
  for (const file of files) {
    assert.doesNotMatch(read(file), /上位モデル|下位モデル|上位へ返|上位に返/, file);
  }
});

test("AC-01: 独立の定義と免除区分の正本が dev-workflow にある", () => {
  const skill = read(".agents/skills/dev-workflow/SKILL.md");
  assert.match(skill, /独立＝実装者とも Red 作成者とも異なる主体・文脈/);
  assert.match(skill, /自己承認は禁止/);
  for (const gate of ["INV-T1", "AC 対応", "Red 凍結", "振り返り", "レビュー軽量化"]) {
    assert.ok(skill.includes(gate), gate);
  }
  assert.match(skill, /免除はゲートごとに別物で、流用できない/);
});

test("AC-01: PR テンプレートは単一 Closes と免除行の書き方を示す", () => {
  const template = read(".github/PULL_REQUEST_TEMPLATE.md");
  assert.match(template, /Closes は1件だけ/);
  assert.match(template, /Refs #/);
  assert.match(template, /Red-freeze-exempt: docs/);
  assert.match(template, /Red-freeze-exempt: dependencies/);
  assert.match(template, /AC対応の免除理由/);
});

test("AC-01: Red 承認記録の項目数が Skill 間で一致する", () => {
  const testDesign = read(".agents/skills/test-design/SKILL.md");
  assert.match(testDesign, /10項目/);
  assert.doesNotMatch(testDesign, /7項目/);
});

test("AC-01: OKF 移行完了条件に固定5種にない型が残っていない", () => {
  assert.doesNotMatch(read("scripts/generate-okf-migration-progress.mts"), /SystemModel/);
  assert.doesNotMatch(read("docs/okf-migration-progress.md"), /SystemModel/);
});
