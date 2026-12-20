import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import {
  collectChangedFiles,
  issueNumbers,
  mergeUntrackedFiles,
  parseChangedEntries,
  validateCoverage as validate,
  type ChangedFileForCoverage,
} from "./check-ac-coverage.mts";

const validateCoverage = (
  issues: ReadonlyMap<string, string>,
  tests: string[],
  body: string,
  changedFiles?: readonly ChangedFileForCoverage[],
) =>
  validate(issues, tests.map((source) => ({ source })), body, changedFiles);

const issues = new Map([["582", "- [ ] AC-01: 欠落\n- [ ] AC-02: 不正"]]);

test("AC-01 / AC-02 / AC-06: 欠落と未定義の AC を報告する", () => {
  const result = validateCoverage(issues, ["def test_ac01_example():\ndef test_ac99_typo():"], "");
  assert.deepEqual(result, [
    "AC-99: #582 に定義されていません",
    "#582 AC-02: 対応テストがありません",
  ]);
});

test("AC-03: 多対多の対応で通過する", () => {
  assert.deepEqual(validateCoverage(issues, [
    'test("AC-01 / AC-02: 対応", () => {});',
    "def test_ac01_another():",
  ], ""), []);
});

test("AC-04: 具体的な免除理由を要求する", () => {
  assert.deepEqual(validateCoverage(issues, [], "- AC対応の免除理由: 文書のみを更新"), []);
  assert.equal(validateCoverage(issues, [], "- AC対応の免除理由: <!-- 記入 -->").length, 2);
});

test("重複を報告し、親 AC の割当による欠番は許す", () => {
  const invalid = new Map([["582", "- AC-02: 条件\n- AC-02: 重複"]]);
  assert.deepEqual(validateCoverage(invalid, [], "- AC対応の免除理由: 文書のみ"), [
    "#582 AC-02: Issue 内で重複",
  ]);
  // 親 Issue の AC-03 だけを割り当てたサブ Issue は、番号を振り直さなくても通る（#630 AC-01）。
  const sub = new Map([["630", "- [ ] AC-03: ラベル検査が違反を検出する"]]);
  assert.deepEqual(validateCoverage(sub, ['test("AC-03: ラベル違反を検出する", () => {});'], ""), []);
});

test("複数 Issue を注釈で区別し、AC のない親 Issue を除外する", () => {
  assert.deepEqual(issueNumbers("Closes #582\nCloses #583\nCloses #500\n<!-- Closes #999 -->"), ["582", "583", "500"]);
  assert.deepEqual(validateCoverage(new Map([...issues, ["583", "- AC-01: 条件"], ["500", "親"]]), [
    '// AC coverage #582: AC-01, AC-02\nit("first", () => {});',
    '// AC coverage #583: AC-01\nit("second", () => {});',
  ], ""), []);
});

test("注釈や文字列だけでは対応テストとして数えない", () => {
  assert.equal(validateCoverage(issues, [
    '// AC coverage: AC-01, AC-02\nconst fixture = "test(AC-01)";',
  ], "").length, 2);
});

test("ベースにある対応付けを今回の AC として数えない", () => {
  const baseline = "def test_ac01_legacy():";
  const source = baseline + "\ndef test_ac02_current():";
  assert.deepEqual(validate(issues, [{ baseline, source }], ""), [
    "#582 AC-01: 対応テストがありません",
  ]);
});

test("AC-04: 部分免除は指定した AC の欠落だけを許す", () => {
  assert.deepEqual(validateCoverage(issues, [], "- AC対応の免除理由: AC-02 は静的検査で確認"), [
    "#582 AC-01: 対応テストがありません",
  ]);
  assert.equal(validateCoverage(issues, [], "- AC対応の免除理由: AC-05 は静的検査で確認").length, 3);
});

test("コードフェンス内の引用やプレースホルダは免除理由にならない", () => {
  for (const body of [
    "```md\n- AC対応の免除理由: 文書のみ\n```",
    "   ~~~md\n- AC対応の免除理由: 文書のみ\n   ~~~",
    "```\n- AC対応の免除理由: 文書のみ",
    "- AC対応の免除理由: なし",
    "- AC対応の免除理由: 不要。",
    "- AC対応の免除理由: `なし`",
    '- AC対応の免除理由: "不要"',
    "- AC対応の免除理由: 「該当なし」。",
  ]) {
    assert.equal(validateCoverage(issues, [], body).length, 2);
  }
});

test("複数行の each と Python のデコレータ直後にある注釈を読む", () => {
  assert.deepEqual(validateCoverage(issues, [
    'it.each([\n  [1], [2],\n])("AC-01: ケース %s", () => {});',
    '@pytest.mark.parametrize("x", [1, 2])\n# AC coverage: AC-02\ndef test_example(x):\n    assert x',
  ], ""), []);
});

test("Issue 番号だけの免除はその Issue に限る", () => {
  assert.deepEqual(validateCoverage(new Map([...issues, ["583", "- AC-01: 条件"]]), [],
    "- AC対応の免除理由: #582 文書のみ"), ["#583 AC-01: 対応テストがありません"]);
});

test("複数行の each は宣言の直前にある Issue 付き注釈を読む", () => {
  assert.deepEqual(validateCoverage(issues, [
    '// AC coverage #582: AC-01, AC-02\nit.each([\n  [1],\n])("ケース", () => {});',
  ], ""), []);
});

test("複数 Issue では番号なしの全体免除を認めない", () => {
  const multi = new Map([...issues, ["583", "- AC-01: 条件"]]);
  assert.deepEqual(validateCoverage(multi, [], "- AC対応の免除理由: 文書のみを更新"), [
    "複数 Issue が対象の場合は Issue ごとに免除理由が必要です",
    "#582 AC-01: 対応テストがありません",
    "#582 AC-02: 対応テストがありません",
    "#583 AC-01: 対応テストがありません",
  ]);
  assert.deepEqual(validateCoverage(multi, [], "- AC対応の免除理由: #582 文書のみ\n- AC対応の免除理由: #583 文書のみ"), []);
});

// 文書のみ差分の自動免除（#634）
const templateBefore = [
  "name: 作業タスク",
  "description: 旧案内",
  'labels: ["refining"]',
  "body:",
  "  - type: markdown",
  "    attributes:",
  "      value: |",
  "        旧案内文",
  "  - type: textarea",
  "    id: purpose",
  "    attributes:",
  "      label: 目的",
  "      description: 旧説明",
  "      placeholder: 旧例",
  "    validations:",
  "      required: true",
  "",
].join("\n");

const templateAfterGuidance = templateBefore
  .replace("description: 旧案内", "description: 新案内")
  .replace("旧案内文", "新案内文")
  .replace("description: 旧説明", "description: 新説明")
  .replace("placeholder: 旧例", "placeholder: 新例");

const missingBoth = [
  "#582 AC-01: 対応テストがありません",
  "#582 AC-02: 対応テストがありません",
];

test("AC-01: README と docs のみの差分は対応テストなしで通る", () => {
  assert.deepEqual(validateCoverage(issues, [], "", [
    { path: "README.md" },
    { path: "docs/guide.md" },
    { path: "docs/deep/spec.md" },
  ]), []);
  // 許可範囲の中での改名は文書のみの差分として通る
  assert.deepEqual(validateCoverage(issues, [], "", [
    { path: "docs/new-name.md", oldPath: "docs/old-name.md", status: "R" },
  ]), []);
});

test("AC-01: Skill 文書と Issue フォーム案内文のみの差分は通る", () => {
  const templates = ["bug_report.yml", "feature_request.yml", "maintenance.yml", "work_item.yml"];
  assert.deepEqual(validateCoverage(issues, [], "", [
    { path: ".agents/skills/dev-workflow/SKILL.md" },
    ...templates.map((name) => ({
      path: `.github/ISSUE_TEMPLATE/${name}`,
      before: templateBefore,
      after: templateAfterGuidance,
    })),
  ]), []);
});

test("AC-01: 差分が空の場合は自動免除されない", () => {
  assert.deepEqual(validateCoverage(issues, [], "", []), missingBoth);
});

test("AC-02: 文書に実装ファイルを含む差分は自動免除されない", () => {
  assert.deepEqual(validateCoverage(issues, [], "", [
    { path: "docs/guide.md" },
    { path: "scripts/check-ac-coverage.mts" },
  ]), missingBoth);
});

test("AC-02: Issue フォームの必須設定変更は自動免除されない", () => {
  const after = templateAfterGuidance.replace("required: true", "required: false");
  assert.deepEqual(validateCoverage(issues, [], "", [
    { path: ".github/ISSUE_TEMPLATE/work_item.yml", before: templateBefore, after },
  ]), missingBoth);
});

test("AC-02: Issue フォームの既定ラベル変更は自動免除されない", () => {
  const after = templateAfterGuidance.replace('labels: ["refining"]', 'labels: ["enhancement"]');
  assert.deepEqual(validateCoverage(issues, [], "", [
    { path: ".github/ISSUE_TEMPLATE/work_item.yml", before: templateBefore, after },
  ]), missingBoth);
});

test("AC-02: 許可範囲をまたぐ改名と新規フォームは自動免除されない", () => {
  assert.deepEqual(validateCoverage(issues, [], "", [
    { path: "scripts/example.md", oldPath: "docs/example.md", status: "R" },
  ]), missingBoth);
  assert.deepEqual(validateCoverage(issues, [], "", [
    { path: ".github/ISSUE_TEMPLATE/new_template.yml", after: templateAfterGuidance },
  ]), missingBoth);
});

test("AC-03: PR テンプレートに免除例と INV-T1 との区別がある", () => {
  const template = readFileSync(new URL("../.github/PULL_REQUEST_TEMPLATE.md", import.meta.url), "utf8");
  assert.ok(template.includes("- AC対応の免除理由: 文書のみを更新"));
  assert.ok(template.includes("INV-T1の免除とは別の記録です"));
});

test("AC-02: 許可区分をまたぐ改名は自動免除されない", () => {
  // フォームから docs への改名（中身が同じでも区分をまたぐ）
  assert.deepEqual(validateCoverage(issues, [], "", [
    {
      path: "docs/form.md",
      oldPath: ".github/ISSUE_TEMPLATE/work_item.yml",
      status: "R100",
      before: templateBefore,
      after: templateBefore,
    },
  ]), missingBoth);
  // docs からフォームへの改名による新規フォーム作成
  assert.deepEqual(validateCoverage(issues, [], "", [
    {
      path: ".github/ISSUE_TEMPLATE/guide.yml",
      oldPath: "docs/guide.md",
      status: "R100",
      before: templateBefore,
      after: templateBefore,
    },
  ]), missingBoth);
  // 同一区分（フォーム同士）の改名で案内文のみなら免除される
  assert.deepEqual(validateCoverage(issues, [], "", [
    {
      path: ".github/ISSUE_TEMPLATE/renamed.yml",
      oldPath: ".github/ISSUE_TEMPLATE/work_item.yml",
      status: "R100",
      before: templateBefore,
      after: templateAfterGuidance,
    },
  ]), []);
  // YAMLとして解析できないフォーム変更は免除されない
  assert.deepEqual(validateCoverage(issues, [], "", [
    { path: ".github/ISSUE_TEMPLATE/work_item.yml", before: templateBefore, after: "labels: [unclosed" },
  ]), missingBoth);
  // `..` を含むパスは入力層でも許可範囲に入れない
  assert.deepEqual(validateCoverage(issues, [], "", [
    { path: "docs/../scripts/evil.md" },
  ]), missingBoth);
  // タブを含むフォームは特定できない形として免除されない
  assert.deepEqual(validateCoverage(issues, [], "", [
    {
      path: ".github/ISSUE_TEMPLATE/work_item.yml",
      before: templateBefore,
      after: templateAfterGuidance.replace("新案内文", "\t新案内文"),
    },
  ]), missingBoth);
  // 型の異なる値への変更は案内文の変更として扱わない（数値と null の取り違え防止）
  assert.deepEqual(validateCoverage(issues, [], "", [
    {
      path: ".github/ISSUE_TEMPLATE/work_item.yml",
      before: templateBefore.replace("name: 作業タスク", "name: .inf"),
      after: templateBefore.replace("name: 作業タスク", "name: null"),
    },
  ]), missingBoth);
});

test("name-status の解析と変更一覧の収集を配線どおり行う", () => {
  const entries = parseChangedEntries([
    "M", "docs/guide.md",
    "R100", "docs/old.md", "docs/new.md",
    "D", "docs/gone.md",
    "C75", ".github/ISSUE_TEMPLATE/src.yml", ".github/ISSUE_TEMPLATE/copy.yml",
    "T", "README.md",
  ]);
  assert.deepEqual(entries, [
    { status: "M", oldPath: "docs/guide.md", newPath: "docs/guide.md" },
    { status: "R100", oldPath: "docs/old.md", newPath: "docs/new.md" },
    { status: "D", oldPath: "docs/gone.md", newPath: "docs/gone.md" },
    { status: "C75", oldPath: ".github/ISSUE_TEMPLATE/src.yml", newPath: ".github/ISSUE_TEMPLATE/copy.yml" },
    { status: "T", oldPath: "README.md", newPath: "README.md" },
  ]);

  const blobCalls: string[] = [];
  const { changedFiles, files } = collectChangedFiles(entries, {
    before: (path) => {
      blobCalls.push(`before:${path}`);
      return "before";
    },
    after: (entry) => {
      blobCalls.push(`after:${entry.newPath}`);
      return "after";
    },
  });
  // フォームが絡むエントリだけblobを取りに行き、削除はテスト取得対象から外れる
  assert.deepEqual(blobCalls, [
    "before:.github/ISSUE_TEMPLATE/src.yml",
    "after:.github/ISSUE_TEMPLATE/copy.yml",
  ]);
  assert.deepEqual(changedFiles[2], { path: "docs/gone.md", status: "D" });
  assert.deepEqual(changedFiles[3], {
    path: ".github/ISSUE_TEMPLATE/copy.yml",
    status: "C75",
    oldPath: ".github/ISSUE_TEMPLATE/src.yml",
    before: "before",
    after: "after",
  });
  assert.equal(files.has("docs/gone.md"), false);
  assert.equal(files.get("docs/new.md"), "docs/old.md");
});

test("配線で集めた変更一覧が案内文のみの差分を免除する", () => {
  const templatePath = ".github/ISSUE_TEMPLATE/work_item.yml";
  const entries = parseChangedEntries(["M", templatePath]);
  const { changedFiles, files } = collectChangedFiles(entries, {
    before: () => templateBefore,
    after: () => templateAfterGuidance,
  });
  assert.equal(files.get(templatePath), templatePath);
  assert.deepEqual(validateCoverage(issues, [], "", changedFiles), []);

  // 未追跡フォームは before が無いため自動免除されない
  const untracked: ChangedFileForCoverage[] = [];
  const untrackedFiles = new Map<string, string>();
  mergeUntrackedFiles(untracked, untrackedFiles, [templatePath, "docs/new.md"], (path) =>
    path === templatePath ? templateAfterGuidance : "本文");
  assert.equal(untrackedFiles.get(templatePath), templatePath);
  assert.deepEqual(validateCoverage(issues, [], "", untracked), missingBoth);
});
