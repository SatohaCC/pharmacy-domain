import assert from "node:assert/strict";
import { test } from "node:test";
import { issueNumbers, validateCoverage as validate } from "./check-ac-coverage.mts";

const validateCoverage = (issues: ReadonlyMap<string, string>, tests: string[], body: string) =>
  validate(issues, tests.map((source) => ({ source })), body);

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

test("重複と欠番を報告する", () => {
  const invalid = new Map([["582", "- AC-02: 条件\n- AC-02: 重複"]]);
  assert.deepEqual(validateCoverage(invalid, [], "- AC対応の免除理由: 文書のみ"), [
    "#582 AC-02: Issue 内で重複",
    "#582 AC-01: Issue 内で欠番",
  ]);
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
