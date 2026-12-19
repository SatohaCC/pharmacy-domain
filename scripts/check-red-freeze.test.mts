import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import {
  decodeCommentsJson,
  extractIssueNumbers,
  hasAnyApproval,
  isAllowedNewTestFile,
  isFrozenPath,
  parseApprovalComment,
  parseNameStatus,
  resolveIssueGate,
  selectLatestApproval,
  validateApproval,
  validateFreezeDiff,
} from "./check-red-freeze.mts";

test("AC-02: テスト本体の変更を凍結違反として検出する", () => {
  assert.equal(isFrozenPath("backend/tests/unit/test_example.py"), true);
  assert.equal(isFrozenPath("frontend/src/features/auth/api.test.ts"), true);
  const result = validateFreezeDiff(
    [{ path: "backend/tests/unit/test_example.py", status: "M" }],
    "abc123",
  );
  assert.equal(result.ok, false);
});

test("AC-02: フィクスチャ・モック・ヘルパーの変更を検出する", () => {
  assert.equal(isFrozenPath("backend/tests/conftest.py"), true);
  assert.equal(isFrozenPath("frontend/vitest.setup.ts"), true);
  const result = validateFreezeDiff(
    [{ path: "backend/tests/conftest.py", status: "M" }],
    "abc123",
  );
  assert.equal(result.ok, false);
});

test("AC-02: 収集・実行設定の変更を検出する", () => {
  assert.equal(isFrozenPath("frontend/vitest.config.mts"), true);
  assert.equal(isFrozenPath("frontend/playwright.config.ts"), true);
  assert.equal(isFrozenPath("backend/pyproject.toml"), true);
  const result = validateFreezeDiff(
    [{ path: "frontend/vitest.config.mts", status: "M" }],
    "abc123",
  );
  assert.equal(result.ok, false);
});

test("AC-02: 削除・改名も凍結違反として検出する", () => {
  const deleted = validateFreezeDiff(
    [{ path: "backend/tests/unit/test_example.py", status: "D" }],
    "abc123",
  );
  assert.equal(deleted.ok, false);
  const renamed = validateFreezeDiff(
    [{ path: "backend/tests/unit/test_example.py", status: "R" }],
    "abc123",
  );
  assert.equal(renamed.ok, false);
});

test("AC-03: 独立した新規テストファイルの追加だけなら通る", () => {
  assert.equal(
    isAllowedNewTestFile("backend/tests/unit/test_new_feature.py"),
    true,
  );
  assert.equal(
    isAllowedNewTestFile("frontend/src/features/new/new.test.ts"),
    true,
  );
  const result = validateFreezeDiff(
    [{ path: "backend/tests/unit/test_new_feature.py", status: "A" }],
    "abc123",
  );
  assert.equal(result.ok, true);
});

test("AC-03: 既存削除と新規追加の相殺は失敗する", () => {
  const result = validateFreezeDiff(
    [
      { path: "backend/tests/unit/test_old.py", status: "D" },
      { path: "backend/tests/unit/test_new_feature.py", status: "A" },
    ],
    "abc123",
  );
  assert.equal(result.ok, false);
});

test("AC-03: 既存ファイルへの追記は再記録を求める", () => {
  const result = validateFreezeDiff(
    [{ path: "frontend/src/features/auth/api.test.ts", status: "M" }],
    "abc123",
  );
  assert.equal(result.ok, false);
});

test("AC-03: 共通セットアップ・ヘルパーの新設は再記録を求める", () => {
  assert.equal(isAllowedNewTestFile("frontend/vitest.setup.ts"), false);
  const result = validateFreezeDiff(
    [{ path: "backend/tests/helpers.py", status: "A" }],
    "abc123",
  );
  assert.equal(result.ok, false);
});

test("AC-04: 正しい承認記録で通る", () => {
  const approval = parseApprovalComment({
    author: "upper-user",
    body: "Red承認記録\nIssue: #600\n対象ブランチ: chore/issue-600-red-freeze\nRed SHA: abc123\n承認者: upper-user",
  });
  assert.notEqual(approval, null);
  const selected = selectLatestApproval(
    [
      {
        author: "upper-user",
        body: "Red承認記録\nIssue: #600\n対象ブランチ: chore/issue-600-red-freeze\nRed SHA: abc123\n承認者: upper-user",
      },
    ],
    600,
    "chore/issue-600-red-freeze",
  );
  assert.notEqual(selected, null);
  const result = validateApproval(selected, "head456", true);
  assert.equal(result.ok, true);
});

test("AC-04: 未記録・不一致・祖先でない場合は失敗する", () => {
  assert.equal(validateApproval(null, "head456", true).ok, false);
  const mismatch = parseApprovalComment({
    author: "other-user",
    body: "Red承認記録\nIssue: #600\n対象ブランチ: other-branch\nRed SHA: abc123\n承認者: upper-user",
  });
  assert.equal(
    validateApproval(mismatch, "head456", true).ok,
    false,
  );
  const notAncestor = selectLatestApproval(
    [
      {
        author: "upper-user",
        body: "Red承認記録\nIssue: #600\n対象ブランチ: chore/issue-600-red-freeze\nRed SHA: abc123\n承認者: upper-user",
      },
    ],
    600,
    "chore/issue-600-red-freeze",
  );
  assert.equal(validateApproval(notAncestor, "head456", false).ok, false);
});

test("AC-04: Fixes・Resolves 系のキーワードでも対象 Issue を検出する", () => {
  assert.deepEqual(extractIssueNumbers("Fixes #600"), ["600"]);
  assert.deepEqual(extractIssueNumbers("Resolves #600"), ["600"]);
  assert.deepEqual(extractIssueNumbers("Closed #600"), ["600"]);
  assert.deepEqual(extractIssueNumbers("Closes #600"), ["600"]);
  assert.deepEqual(extractIssueNumbers("関連作業のみ"), []);
});

test("AC-02: 凍結ファイルを対象外へ改名しても旧パスで検出する", () => {
  const changed = parseNameStatus([
    "R100",
    "backend/tests/unit/test_old.py",
    "docs/memo.md",
  ]);
  assert.equal(changed.some((file) => file.path === "backend/tests/unit/test_old.py"), true);
  const result = validateFreezeDiff(changed, "abc123");
  assert.equal(result.ok, false);
});

test("AC-04: 承認が無い Issue は検査対象外として通す", () => {
  assert.equal(hasAnyApproval([], 600), false);
  const errors = resolveIssueGate(600, [], "chore/issue-600-red-freeze", "head456", true, []);
  assert.deepEqual(errors, []);
});

test("AC-04: 他ブランチの承認だけでは対象ブランチの記録不足で失敗する", () => {
  const comments = [
    {
      author: "upper-user",
      body: "Red承認記録\nIssue: #600\n対象ブランチ: other-branch\nRed SHA: abc123\n承認者: upper-user",
    },
  ];
  assert.equal(hasAnyApproval(comments, 600), true);
  const errors = resolveIssueGate(600, comments, "chore/issue-600-red-freeze", "head456", true, []);
  assert.equal(errors.length, 1);
});

test("AC-04: 正しい承認と凍結違反なしの差分はゲートを通る", () => {
  const comments = [
    {
      author: "upper-user",
      body: "Red承認記録\nIssue: #600\n対象ブランチ: chore/issue-600-red-freeze\nRed SHA: abc123\n承認者: upper-user",
    },
  ];
  const errors = resolveIssueGate(600, comments, "chore/issue-600-red-freeze", "head456", true, []);
  assert.deepEqual(errors, []);
});

test("AC-01: dev-workflow から Red 公開・凍結手順を追える", () => {
  const root = path.resolve(import.meta.dirname, "..");
  const doc = readFileSync(path.join(root, ".agents/skills/dev-workflow/SKILL.md"), "utf8");
  assert.match(doc, /Red承認記録/);
  assert.match(doc, /check-red-freeze/);
});

test("AC-05: CI に凍結検査の実行と検証が配線されている", () => {
  const root = path.resolve(import.meta.dirname, "..");
  const ci = readFileSync(path.join(root, ".github/workflows/ci.yml"), "utf8");
  assert.match(ci, /check-red-freeze\.test\.mts/);
  assert.match(ci, /check-red-freeze\.mts ci/);
});

test("AC-04: Issue 欄の無い承認記録は対象 Issue の記録として扱う", () => {
  const comment = {
    author: "upper-user",
    body: "Red承認記録\n対象ブランチ: chore/issue-600-red-freeze\nRed SHA: abc123\n承認者: upper-user",
  };
  assert.equal(parseApprovalComment(comment)?.issue, undefined);
  const fallback = parseApprovalComment(comment, 600);
  assert.equal(fallback?.issue, 600);
  assert.equal(fallback?.branch, "chore/issue-600-red-freeze");
  assert.equal(hasAnyApproval([comment], 600), true);
  assert.equal(
    selectLatestApproval([comment], 600, "chore/issue-600-red-freeze")?.redSha,
    "abc123",
  );
});

test("AC-04: 承認者欄の無い記録は承認として扱わない", () => {
  const comment = {
    author: "upper-user",
    body: "Red承認記録\nIssue: #600\n対象ブランチ: chore/issue-600-red-freeze\nRed SHA: abc123",
  };
  assert.equal(parseApprovalComment(comment, 600), null);
  assert.equal(hasAnyApproval([comment], 600), false);
});

test("AC-04: 複数ページの取得結果でも承認記録を解釈できる", () => {
  const raw =
    '[[{"body": "Red承認記録\\nIssue: #600\\n対象ブランチ: b\\nRed SHA: abc123\\n承認者: u", "author": "u"}],[{"body": "メモ", "author": "v"}]]';
  const comments = decodeCommentsJson(raw);
  assert.equal(comments.length, 2);
  assert.equal(hasAnyApproval(comments, 600), true);
  assert.throws(() => decodeCommentsJson('{"body": "x"}'), /解釈できません/);
  assert.throws(() => decodeCommentsJson("not json"), SyntaxError);
});
