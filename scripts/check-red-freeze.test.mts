import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import {
  decodeCommentsJson,
  extractIssueNumbers,
  hasAnyApproval,
  hasApprovalMarker,
  isAllowedNewTestFile,
  isFrozenPath,
  isTestOnlyChange,
  parseApprovalComment,
  parseField,
  parseNameStatus,
  pilotIssueNumber,
  resolveIssueGate,
  selectLatestApproval,
  selectPilotApproval,
  validateApproval,
  validateFreezeDiff,
} from "./check-red-freeze.mts";

test("AC-04: 試行は明示した Issue だけに適用し、紐付け不足を拒否する", () => {
  const repository = "org/project";
  assert.equal(pilotIssueNumber("Closes #600", repository), undefined);
  assert.equal(pilotIssueNumber("Red-freeze: #600\nCloses #600", repository), "600");
  assert.equal(pilotIssueNumber("Red-freeze: #600\nCloses Org/Project#600", repository), "600");
  assert.equal(pilotIssueNumber("```\nRed-freeze: #600\n```\nCloses #600", repository), undefined);
  assert.throws(() => pilotIssueNumber("Red-freeze: #600\nCloses #606", repository), /対応する Closes/);
  assert.throws(() => pilotIssueNumber("Red-freeze: #600\nCloses other/project#600", repository), /対応する Closes/);
});

test("AC-04: 初回の書式訂正を受理し、再承認で別のケースへの置換を拒否する", () => {
  const makeRecord = (redSha: string, nodeid: string) => ({
    author: "upper",
    body: `Red承認記録\nIssue: #600\n対象ブランチ: trial\nRed SHA: ${redSha}\n承認者: upper` +
      `\nテスト名: ${nodeid}\n想定した失敗結果: AssertionError: missing marker`,
  });
  const nodeid = "tests/test_probe.py::test_probe";
  const initial = "a".repeat(40);
  const records = [makeRecord("old", "test_probe"), makeRecord(initial, nodeid)];
  assert.equal(selectPilotApproval(records, "upper", "600", "trial").initialRedSha, initial);
  assert.throws(
    () => selectPilotApproval([...records, makeRecord("b".repeat(40), "tests/test_probe.py::test_other")], "upper", "600", "trial"),
    /同じテスト ID/,
  );
});

test("AC-04: 承認の宣言だけではアサーション失敗の証跡を得られない", () => {
  const body = "Red承認記録\nIssue: #600\n対象ブランチ: trial\nRed SHA: abc123\n承認者: upper" +
    "\nテスト名: tests/unit/test_probe.py::test_probe\n想定した失敗結果: 再承認しました";
  assert.equal(parseApprovalComment({ body, author: "upper" })?.probe, undefined);
});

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

test("AC-04: インラインコードは拾わず列挙とリポジトリ付き表記に対応する", () => {
  assert.deepEqual(extractIssueNumbers("`Closes #600`"), []);
  assert.deepEqual(extractIssueNumbers("Closes #600, #601"), ["600", "601"]);
  assert.deepEqual(extractIssueNumbers("Closes SatohaCC/pharmacy-domain#600"), ["600"]);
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

test("AC-04: 手順書の記録形式をそのまま解析できる", () => {
  const body = [
    "Red承認記録",
    "Issue: #600",
    "対象ブランチ: chore/issue-600-red-freeze",
    "Red SHA: abc123",
    "承認者: upper-user",
    "実行コマンド: node --test scripts/check-red-freeze.test.mts",
    "テスト名: AC-04: 正しい承認記録で通る",
    "想定した失敗結果: なし（成功を確認）",
  ].join("\n");
  const approval = parseApprovalComment({ author: "upper-user", body }, 600);
  assert.equal(approval?.issue, 600);
  assert.equal(approval?.branch, "chore/issue-600-red-freeze");
  assert.equal(approval?.redSha, "abc123");
  assert.equal(approval?.approver, "upper-user");
});

test("AC-04: 箇条書きや引用符付きの記録も解析できる", () => {
  const body = [
    "Red承認記録",
    "- Issue: `#600`",
    "- 対象ブランチ: `chore/issue-600-red-freeze`",
    "- Red SHA: `abc123`",
    "- 承認者: `upper-user`",
  ].join("\n");
  const approval = parseApprovalComment({ author: "upper-user", body }, 600);
  assert.equal(approval?.issue, 600);
  assert.equal(approval?.redSha, "abc123");
  assert.equal(approval?.approver, "upper-user");
});

test("AC-04: 記録らしいのに解析できない場合は対象外にせず失敗させる", () => {
  const comments = [{ author: "upper-user", body: "Red承認記録\nよく分からないメモ" }];
  assert.equal(hasApprovalMarker(comments), true);
  assert.equal(hasAnyApproval(comments, 600), false);
  const errors = resolveIssueGate(600, comments, "chore/issue-600-red-freeze", "head456", true, []);
  assert.equal(errors.length, 1);
});

test("AC-04: 文中の言及だけではゲートを発動させない", () => {
  const comments = [{ author: "upper-user", body: "Red承認記録について議論したい" }];
  assert.equal(hasApprovalMarker(comments), false);
  const errors = resolveIssueGate(600, comments, "chore/issue-600-red-freeze", "head456", true, []);
  assert.deepEqual(errors, []);
});

test("AC-02: 検査本体とCI配線も凍結対象で新規追加は再記録を求める", () => {
  assert.equal(isFrozenPath("scripts/check-red-freeze.mts"), true);
  assert.equal(isFrozenPath(".github/workflows/ci.yml"), true);
  assert.equal(isFrozenPath(".github/workflows/red-freeze.yml"), true);
  assert.equal(isAllowedNewTestFile("scripts/check-red-freeze.mts"), false);
  assert.equal(isAllowedNewTestFile(".github/workflows/ci.yml"), false);
  assert.equal(isAllowedNewTestFile(".github/workflows/red-freeze.yml"), false);
  const weakenedGate = validateFreezeDiff(
    [{ path: ".github/workflows/red-freeze.yml", status: "M" }],
    "abc123",
  );
  assert.equal(weakenedGate.ok, false);
  const added = validateFreezeDiff(
    [{ path: "scripts/check-red-freeze.mts", status: "A" }],
    "abc123",
  );
  assert.equal(added.ok, false);
});

test("AC-01: Biome と Vitest が参照するプラグインの変更を凍結違反として検出する", () => {
  for (const file of ["frontend/config/no-ambient-inputs.grit", "frontend/config/stylexVitePlugin.mts"]) {
    assert.equal(validateFreezeDiff([{ path: file, status: "M" }], "abc123").ok, false, file);
    assert.equal(validateFreezeDiff([{ path: file, status: "A" }], "abc123").ok, false, file);
  }
});

test("AC-02: pytest のルート収集フックと設定の新設は再記録を求める", () => {
  assert.equal(isFrozenPath("backend/conftest.py"), true);
  assert.equal(isFrozenPath("backend/pytest.ini"), true);
  assert.equal(isAllowedNewTestFile("backend/conftest.py"), false);
  assert.equal(isAllowedNewTestFile("backend/pytest.ini"), false);
  const addedConftest = validateFreezeDiff(
    [{ path: "backend/conftest.py", status: "A" }],
    "abc123",
  );
  assert.equal(addedConftest.ok, false);
  const addedIni = validateFreezeDiff(
    [{ path: "backend/pytest.ini", status: "A" }],
    "abc123",
  );
  assert.equal(addedIni.ok, false);
});

test("AC-02: Vitest の自動モックと vite 設定の新設は再記録を求める", () => {
  assert.equal(isFrozenPath("frontend/__mocks__/fs.ts"), true);
  assert.equal(isFrozenPath("frontend/src/features/auth/__mocks__/api.ts"), true);
  assert.equal(isFrozenPath("frontend/vite.config.ts"), true);
  assert.equal(isAllowedNewTestFile("frontend/__mocks__/fs.ts"), false);
  assert.equal(isAllowedNewTestFile("frontend/vite.config.ts"), false);
  const addedMocks = validateFreezeDiff(
    [{ path: "frontend/__mocks__/fs.ts", status: "A" }],
    "abc123",
  );
  assert.equal(addedMocks.ok, false);
  const addedViteConfig = validateFreezeDiff(
    [{ path: "frontend/vite.config.ts", status: "A" }],
    "abc123",
  );
  assert.equal(addedViteConfig.ok, false);
});

test("AC-02: pytest の *_test.py と共有ヘルパーも凍結範囲に含める", () => {
  assert.equal(isFrozenPath("backend/tests/unit/test_example.py"), true);
  assert.equal(isFrozenPath("backend/tests/unit/example_test.py"), true);
  assert.equal(isAllowedNewTestFile("backend/tests/unit/example_test.py"), true);
  assert.equal(isFrozenPath("frontend/src/shared/ui/agent.test-utils.ts"), true);
  assert.equal(isAllowedNewTestFile("frontend/src/shared/ui/agent.test-utils.ts"), false);
});

test("AC-03: Red push は凍結対象の追加・変更のみを通す", () => {
  assert.equal(
    isTestOnlyChange([{ path: "backend/tests/unit/test_new.py", status: "A" }]),
    true,
  );
  assert.equal(
    isTestOnlyChange([{ path: "frontend/src/features/auth/api.test.ts", status: "M" }]),
    true,
  );
  assert.equal(isTestOnlyChange([]), false);
  assert.equal(
    isTestOnlyChange([{ path: "backend/app/domain/model.py", status: "M" }]),
    false,
  );
  assert.equal(
    isTestOnlyChange([{ path: "backend/tests/unit/test_old.py", status: "D" }]),
    false,
  );
});

test("AC-01: CI の実行経路と依存定義の変更を凍結違反として検出する", () => {
  for (const file of ["package.json", "frontend/package.json", "pnpm-workspace.yaml", "pnpm-lock.yaml", "backend/pylock.toml", "patches/manual.patch"]) {
    assert.equal(isFrozenPath(file), true);
  }
  const rewritten = validateFreezeDiff(
    [{ path: "package.json", status: "M" }],
    "abc123",
  );
  assert.equal(rewritten.ok, false);
});

test("AC-01: フック定義の変更を凍結違反として検出する", () => {
  assert.equal(isFrozenPath(".agents/hooks.json"), true);
  assert.equal(isFrozenPath(".githooks/pre-push"), true);
  const hooked = validateFreezeDiff(
    [{ path: ".githooks/pre-push", status: "M" }],
    "abc123",
  );
  assert.equal(hooked.ok, false);
});

test("AC-01: 設定ファイルの新設上書きと参照先を凍結違反として検出する", () => {
  for (const file of ["frontend/vitest.config.js", "frontend/vitest.config.cts", "frontend/playwright.config.js", "frontend/playwright.storybook.config.js", "frontend/tsconfig.json", "frontend/biome.json", "frontend/biome.jsonc", "scripts/check-helper.py"]) {
    assert.equal(isFrozenPath(file), true);
    assert.equal(isAllowedNewTestFile(file), false);
  }
  const added = validateFreezeDiff(
    [{ path: "frontend/vitest.config.js", status: "A" }],
    "abc123",
  );
  assert.equal(added.ok, false);
});

test("AC-04: 複数ページの取得結果でも承認記録を解釈できる", () => {
  const page1 = [{ body: "Red承認記録\nIssue: #600\n対象ブランチ: b\nRed SHA: abc123\n承認者: u", user: { login: "u" } }];
  const page2 = [{ body: "メモ", user: { login: "v" } }];
  const comments = decodeCommentsJson(JSON.stringify([page1, page2]));
  assert.equal(comments.length, 2);
  assert.deepEqual(comments[0], {
    body: "Red承認記録\nIssue: #600\n対象ブランチ: b\nRed SHA: abc123\n承認者: u",
    author: "u",
  });
  assert.equal(hasAnyApproval(comments, 600), true);
  assert.throws(() => decodeCommentsJson('{"body": "x"}'), /解釈できません/);
  assert.throws(() => decodeCommentsJson('[{"body": "x"}]'), /解釈できません/);
  assert.throws(() => decodeCommentsJson("not json"), SyntaxError);
});

test("AC-01: 失敗再現の記録は承認コメント自体から取る", () => {
  const redSha = "b".repeat(40);
  const approvalBody = [
    "Red承認記録",
    "Issue: #629",
    "対象ブランチ: feature",
    `Red SHA: ${redSha}`,
    "承認者: upper-review[bot]",
    "失敗テストファイル: scripts/example.test.mts",
    "実行コマンド: node --test scripts/example.test.mts",
    "想定した失敗結果: AssertionError: expected behavior",
  ].join("\n");
  const laterBody = [
    "Red承認記録",
    "Issue: #629",
    "対象ブランチ: other",
    `Red SHA: ${redSha}`,
    "承認者: human",
    "失敗テストファイル: scripts/evil.test.mts",
    "実行コマンド: node --test scripts/evil.test.mts",
    "想定した失敗結果: AssertionError: replaced",
  ].join("\n");
  const approval = selectLatestApproval(
    [{ body: approvalBody, author: "upper-review[bot]" }, { body: laterBody, author: "human" }],
    629,
    "feature",
  );
  assert.equal(approval?.body, approvalBody);
  assert.equal(parseField(approval?.body ?? "", ["実行コマンド"]), "node --test scripts/example.test.mts");
});

test("AC-01: local モードは base SHA と作者を取得し、空の base SHA では落ちる", async () => {
  const mod = await import("./check-red-freeze.mts") as Record<string, unknown>;
  const parseLocalPrView = mod.parseLocalPrView as (raw: string) => Record<string, unknown>;
  const verifyRedFailureInCi = mod.verifyRedFailureInCi as (...args: unknown[]) => void;
  const parsed = parseLocalPrView(JSON.stringify({
    body: "Closes #629",
    headRefName: "feature",
    headRefOid: "b".repeat(40),
    baseRefName: "main",
    baseRefOid: "a".repeat(40),
    author: { login: "dependabot[bot]" },
  }));
  assert.equal(parsed.baseSha, "a".repeat(40));
  assert.equal(parsed.author, "dependabot[bot]");
  assert.equal(parsed.branch, "feature");
  assert.throws(
    () => verifyRedFailureInCi("Closes #629", "SatohaCC/pharmacy-domain", "", "b".repeat(40), "feature", null),
    /ベース SHA/,
  );
});

test("AC-01: Dependabot コミット判定は author と committer の両方を見る", async () => {
  const mod = await import("./check-red-freeze.mts") as Record<string, unknown>;
  const isDependabotOnlyCommits = mod.isDependabotOnlyCommits as (commits: unknown[]) => boolean;
  const dependabot = {
    authorName: "dependabot[bot]",
    authorEmail: "49699333+dependabot[bot]@users.noreply.github.com",
    committerName: "GitHub",
    committerEmail: "noreply@github.com",
  };
  assert.equal(isDependabotOnlyCommits([dependabot]), true);
  assert.equal(isDependabotOnlyCommits([]), false);
  assert.equal(isDependabotOnlyCommits([{ ...dependabot, committerName: "human", committerEmail: "h@example.invalid" }]), false);
  assert.equal(isDependabotOnlyCommits([{ ...dependabot, authorEmail: "dependabot[bot]@example.invalid" }]), false);
});
