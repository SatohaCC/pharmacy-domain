import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import {
  extractEditedFilePath,
  isRedCommitSubject,
  parseGitStatusPaths,
  planEditedFileChecks,
  planPreCommitSteps,
  selectChangedSteps,
  selectPrePushSteps,
  selectRedPushSteps,
  summarizeStepOutput,
} from "./check-layers.mts";

const stepIds = (steps: readonly { id: string }[]): string[] => steps.map((step) => step.id);

test("編集直後プランは整形とlint、弱いアサーションに限り型検査・テストを含まない", () => {
  assert.deepEqual(stepIds(planEditedFileChecks("frontend/src/app/page.tsx")), [
    "biome-format",
    "biome-lint",
  ]);
  assert.deepEqual(stepIds(planEditedFileChecks("backend/tests/test_sample.py")), [
    "ruff-format",
    "ruff-check",
    "weak-assertions",
  ]);
  assert.deepEqual(stepIds(planEditedFileChecks("backend/app/domain/model.py")), [
    "ruff-format",
    "ruff-check",
  ]);
  assert.deepEqual(stepIds(planEditedFileChecks("frontend/scripts/check.mts")), [
    "biome-format",
    "biome-lint",
  ]);
  assert.deepEqual(planEditedFileChecks("docs/pharmacy/README.md"), []);
  assert.deepEqual(planEditedFileChecks("scripts/check-layers.mts"), []);

  const allIds = stepIds(planEditedFileChecks("backend/tests/test_sample.py")).join(",");
  assert.doesNotMatch(allIds, /typecheck|mypy|tsc|pytest|vitest/);
});

test("pre-commitプランは対象領域だけを高速に検査しdocs検査はdocs変更時のみ含む", () => {
  const steps = planPreCommitSteps([
    "frontend/src/app/page.tsx",
    "backend/app/domain/model.py",
    "backend/tests/test_sample.py",
    "docs/pharmacy/README.md",
    "README.md",
  ]);
  assert.deepEqual(stepIds(steps), [
    "local-paths",
    "biome-check",
    "ruff-check",
    "weak-assertions",
    "docs",
  ]);
  assert.doesNotMatch(stepIds(steps).join(","), /typecheck|pytest|vitest|format/);

  assert.deepEqual(stepIds(planPreCommitSteps(["README.md"])), ["local-paths"]);
  assert.deepEqual(stepIds(planPreCommitSteps([])), ["local-paths"]);
});

test("変更一式コマンドは既存Scriptへの委譲と変更領域に応じたテスト選択を行う", () => {
  const backendSteps = selectChangedSteps(["backend/app/domain/model.py"]);
  assert.deepEqual(
    backendSteps.map((step) => step.script ?? step.id),
    ["format", "typecheck", "test:backend", "check:docs"],
  );
  assert.equal(backendSteps[2]?.id, "test-backend");
  assert.ok(backendSteps.every((step) => step.kind === "pnpm-script"));

  const frontendSteps = selectChangedSteps(["frontend/src/app/page.tsx"]);
  assert.equal(stepIds(frontendSteps).includes("test-frontend"), true);
  assert.equal(stepIds(frontendSteps).includes("test-backend"), false);

  const scriptsSteps = selectChangedSteps(["package.json"]);
  assert.equal(stepIds(scriptsSteps).includes("test-scripts"), true);

  const docsOnly = selectChangedSteps(["docs/pharmacy/README.md"]);
  assert.deepEqual(stepIds(docsOnly), ["format", "typecheck", "docs"]);

  const unknown = selectChangedSteps(null);
  assert.deepEqual(stepIds(unknown), [
    "format",
    "typecheck",
    "test-scripts",
    "test-backend",
    "test-frontend",
    "docs",
  ]);
});

test("pre-pushは型検査と変更領域のテストだけを選び、判定不能時は全部選ぶ", () => {
  assert.deepEqual(stepIds(selectPrePushSteps(["backend/app/domain/model.py"])), [
    "typecheck",
    "test-backend",
  ]);
  assert.deepEqual(stepIds(selectPrePushSteps(["frontend/src/app/page.tsx"])), [
    "typecheck",
    "test-frontend",
  ]);
  assert.deepEqual(stepIds(selectPrePushSteps(["scripts/check-layers.mts"])), [
    "typecheck",
    "test-scripts",
  ]);
  assert.deepEqual(stepIds(selectPrePushSteps([])), ["typecheck"]);
  assert.deepEqual(stepIds(selectPrePushSteps(null)), [
    "typecheck",
    "test-scripts",
    "test-backend",
    "test-frontend",
  ]);
});

test("AC-01: Red 公開コミットの件名を判定し通常件名と区別する", () => {
  assert.equal(isRedCommitSubject("test(red): Red を記録する"), true);
  assert.equal(isRedCommitSubject("  test(red): 前後空白あり"), true);
  assert.equal(isRedCommitSubject("test: 通常のテスト追加"), false);
  assert.equal(isRedCommitSubject("test(red):"), false);
  assert.equal(isRedCommitSubject("feat: 機能追加"), false);
  assert.deepEqual(stepIds(selectRedPushSteps()), ["typecheck"]);
});

test("git status出力から変更パスを取り出す", () => {
  const output = [
    " M backend/app/domain/model.py",
    "?? scripts/new-check.mts",
    "R  src/old.ts -> frontend/src/new.ts",
    "",
  ].join("\n");
  assert.deepEqual(parseGitStatusPaths(output), [
    "backend/app/domain/model.py",
    "scripts/new-check.mts",
    "frontend/src/new.ts",
  ]);
});

test("検査出力の要約は診断行に絞られ長大な生ログにならない", () => {
  const output = [
    "$ pnpm lint:backend",
    "[ELIFECYCLE] Command failed with exit code 1.",
    "backend/tests/test_sample.py:3:5: F401 `os` imported but unused",
    "Found 1 error.",
    "x".repeat(400),
  ].join("\n");
  const summary = summarizeStepOutput(output, path.resolve("..", "repo"));
  assert.match(summary, /test_sample\.py:3:5: F401/);
  assert.doesNotMatch(summary, /ELIFECYCLE/);
  assert.ok(summary.length <= 260, `summary too long: ${summary.length}`);
});

test("編集ペイロードから対象ファイルを取り出す", () => {
  assert.equal(
    extractEditedFilePath({ toolCall: { name: "edit_file", args: { Path: "frontend/a.ts" } } }),
    "frontend/a.ts",
  );
  assert.equal(
    extractEditedFilePath({ toolCall: { name: "write_file", args: { path: "backend/a.py" } } }),
    "backend/a.py",
  );
  assert.equal(
    extractEditedFilePath({ toolCall: { name: "edit_file", args: { TargetFile: "scripts/a.ts" } } }),
    "scripts/a.ts",
  );
  assert.equal(
    extractEditedFilePath({ toolCall: { name: "edit_file", args: { file_path: "frontend/b.ts" } } }),
    "frontend/b.ts",
  );
  assert.equal(
    extractEditedFilePath({ tool_input: { file_path: "backend/b.py" } }),
    "backend/b.py",
  );
  assert.equal(extractEditedFilePath({ toolCall: { name: "run_command", args: {} } }), undefined);
  assert.equal(extractEditedFilePath(null), undefined);
  assert.equal(extractEditedFilePath("frontend/a.ts"), undefined);
});

test("CI・変更一式・編集直後hookが単一定義を参照する", () => {
  const root = path.resolve(import.meta.dirname, "..");
  const read = (rel: string) => readFileSync(path.join(root, rel), "utf8");

  // AC-04 の連鎖証跡: CI は pnpm check を実行し、その be-lint は弱いアサーション検査を含む。
  assert.match(read(".github/workflows/ci.yml"), /run: pnpm check/);
  const packageJson = JSON.parse(read("package.json")) as {
    scripts: Record<string, string>;
  };
  assert.match(packageJson.scripts.check ?? "", /pnpm lint:backend/);
  assert.match(packageJson.scripts["lint:backend"] ?? "", /check-test-assertions\.py/);

  // 変更一式コマンドはツール名を直接持たず、既存 Script へ委譲する単一の定義である。
  assert.match(packageJson.scripts["check:changed"] ?? "", /check-layers\.mts changed/);
  assert.doesNotMatch(packageJson.scripts["check:changed"] ?? "", /\bbiome\b|\bruff\b|\btsc\b|\bmypy\b/);

  // 編集直後hookは既存の lint-review hook を残しつつ単一ファイル検査を足す。
  const hooks = JSON.parse(read(".agents/hooks.json")) as {
    "git-commit-review": {
      PostToolUse: { matcher: string; hooks: { command: string }[] }[];
    };
  };
  const postToolUse = hooks["git-commit-review"].PostToolUse;
  assert.ok(postToolUse.some((entry) => entry.hooks.some((h) => h.command.includes("lint-review-hook"))));
  assert.ok(
    postToolUse.some(
      (entry) =>
        entry.matcher.includes("edit_file") &&
        entry.hooks.some((h) => h.command.includes("check-edited-file")),
    ),
  );
});

test("AC-01: CIのcheckゲートがスクリプトテスト（layers・edited-file含む）を実行する", () => {
  const root = path.resolve(import.meta.dirname, "..");
  const packageJson = JSON.parse(readFileSync(path.join(root, "package.json"), "utf8")) as {
    scripts: Record<string, string>;
  };
  assert.match(packageJson.scripts.check ?? "", /pnpm test:scripts/);
});

test("AC-02: 変更一式のステップ選択は従来どおり委譲する", () => {
  assert.deepEqual(stepIds(selectChangedSteps(["docs/pharmacy/README.md"])), [
    "format",
    "typecheck",
    "docs",
  ]);
});
