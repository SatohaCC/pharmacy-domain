import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { test } from "node:test";
import {
  extractDiagnosticSnippet,
  parseGitStatusPaths,
  planPreCommitSteps,
  runPnpmScript,
  selectChangedSteps,
  selectPrePushSteps,
  summarizeStepOutput,
} from "./check-layers.mts";

const stepIds = (steps: readonly { id: string }[]): string[] => steps.map((step) => step.id);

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
  assert.deepEqual(
    stepIds(
      planPreCommitSteps([
        "scripts/backend/check-glossary-sync.py",
        "scripts/shared/check-layers.mts",
      ]),
    ),
    ["local-paths", "biome-check", "ruff-check"],
  );
});

test("変更一式コマンドは既存Scriptへの委譲と変更領域に応じたテスト選択を行う", () => {
  const backendSteps = selectChangedSteps(["backend/app/domain/model.py"]);
  assert.deepEqual(
    backendSteps.map((step) => step.script ?? step.id),
    ["lint", "check:backend-format", "typecheck", "test:backend", "check:docs"],
  );
  assert.equal(backendSteps[3]?.id, "test-backend");
  assert.ok(backendSteps.every((step) => step.kind === "pnpm-script"));

  const frontendSteps = selectChangedSteps(["frontend/src/app/page.tsx"]);
  assert.equal(stepIds(frontendSteps).includes("test-frontend"), true);
  assert.equal(stepIds(frontendSteps).includes("test-backend"), false);

  const scriptsSteps = selectChangedSteps(["package.json"]);
  assert.equal(stepIds(scriptsSteps).includes("test-scripts"), true);

  const docsOnly = selectChangedSteps(["docs/pharmacy/README.md"]);
  assert.deepEqual(stepIds(docsOnly), ["typecheck", "docs"]);

  const unknown = selectChangedSteps(null);
  assert.deepEqual(stepIds(unknown), [
    "format-check",
    "backend-format-check",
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
  assert.deepEqual(stepIds(selectPrePushSteps(["scripts/shared/check-layers.mts"])), [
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

test("CI・変更一式が単一定義を参照し廃止済みフック設定が残っていない", () => {
  const root = path.resolve(import.meta.dirname, "../..");
  const read = (rel: string) => readFileSync(path.join(root, rel), "utf8");

  // AC-04 の連鎖証跡: CI は pnpm check を実行し、その be-lint は弱いアサーション検査を含む。
  assert.match(read(".github/workflows/ci.yml"), /run: pnpm check/);
  const packageJson = JSON.parse(read("package.json")) as {
    scripts: Record<string, string>;
  };
  assert.match(packageJson.scripts.check ?? "", /pnpm lint:backend/);
  assert.match(packageJson.scripts["lint:backend"] ?? "", /scripts\/backend\/lint-backend\.mts/);
  assert.match(read("scripts/backend/lint-backend.mts"), /check-test-assertions\.py/);

  // 変更一式コマンドはツール名を直接持たず、既存 Script へ委譲する単一の定義である。
  assert.match(packageJson.scripts["check:changed"] ?? "", /check-layers\.mts changed/);
  assert.doesNotMatch(
    packageJson.scripts["check:changed"] ?? "",
    /\bbiome\b|\bruff\b|\btsc\b|\bmypy\b/,
  );

  // PostToolUse の編集直後フック設定は廃止済み。
  assert.equal(existsSync(path.join(root, ".agents", "hooks.json")), false);
});

test("runPnpmScript は不正なスクリプト名を拒否する", () => {
  assert.throws(() => runPnpmScript(path.resolve(".."), "check && whoami"), /不正な/);
});

test("extractDiagnosticSnippet は pnpm ラッパーと ANSI を除外しワークスペースパスを伏せる", () => {
  const root = path.resolve("..", "repo");
  const slashRoot = root.replaceAll("\\", "/");
  const esc = String.fromCharCode(27);
  const directSnippet = extractDiagnosticSnippet(
    [
      "Error: ERR_PNPM_RECURSIVE_RUN_FIRST_FAIL",
      "[ELIFECYCLE] Command failed with exit code 1.",
      `${esc}[31m${slashRoot}/frontend/src/main.ts(3,1): error TS5033: Could not write file.${esc}[0m`,
    ].join("\n"),
    root,
  );
  assert.match(directSnippet ?? "", /<workspace>\/frontend\/src\/main\.ts\(3,1\): error TS5033/);
  assert.equal((directSnippet ?? "").includes("ERR_PNPM_RECURSIVE_RUN_FIRST_FAIL"), false);
  assert.equal((directSnippet ?? "").includes("ELIFECYCLE"), false);
  assert.equal((directSnippet ?? "").includes(esc), false);
  assert.equal((directSnippet ?? "").includes(slashRoot), false);
});

test("extractDiagnosticSnippet は Ruff 接頭辞の誤マッチで TAP ヘッダ等を拾わない", () => {
  const root = path.resolve("..", "repo");
  const tapFailure = [
    "TAP version 13",
    "# Subtest: reports a failure",
    "not ok 1 - reports a failure",
    "  ---",
    "  duration_ms: 1.23",
    "  ...",
    "AssertionError: expected 1 to equal 2",
  ].join("\n");

  const tapSnippet = extractDiagnosticSnippet(tapFailure, root);
  assert.equal(tapSnippet, "not ok 1 - reports a failure | AssertionError: expected 1 to equal 2");

  const ruffSnippet = extractDiagnosticSnippet(
    "F401 [*] `os` imported but unused\nTID251 Banned import",
    root,
  );
  assert.equal(ruffSnippet, "F401 [*] `os` imported but unused | TID251 Banned import");
});

test("check:changed計画は自動修正を起動せず読取専用の検査だけを選ぶ(#934)", () => {
  const toScripts = (files: readonly string[] | null): string[] =>
    selectChangedSteps(files).map((step) => step.script ?? step.id);

  // AC-01/AC-02: 自動修正スクリプト(format系)を計画に含まない。
  for (const files of [
    ["backend/app/domain/model.py"],
    ["frontend/src/app/page.tsx"],
    ["scripts/shared/check-layers.mts"],
    ["pnpm-lock.yaml"],
    null,
  ] as const) {
    const scripts = toScripts(files);
    assert.ok(
      !scripts.some((script) => script === "format" || script.startsWith("format:")),
      `自動修正を含まないこと: ${scripts.join(",")}`,
    );
  }

  // AC-02: 差分なし・文書のみでは全体整形を起動しない（docs検査は既存どおり常時）。
  assert.deepEqual(toScripts([]), ["typecheck", "check:docs"]);
  assert.deepEqual(toScripts(["docs/pharmacy/README.md"]), ["typecheck", "check:docs"]);

  // AC-03: 判定不能時は読取専用の全体検査に戻る。
  assert.ok(toScripts(null).includes("lint"));
});

test("check:changed計画はbackend Python変更で読取専用のRuff整形検査を選ぶ(#934 P2)", () => {
  const toIds = (files: readonly string[] | null): string[] => stepIds(selectChangedSteps(files));

  // Ruff整形だけの違反も検出するため、backend Python変更・判定不能時は含める。
  assert.ok(toIds(["backend/app/domain/model.py"]).includes("backend-format-check"));
  assert.ok(toIds(null).includes("backend-format-check"));
  // 対象外の変更では起動しない。
  assert.ok(!toIds(["frontend/src/app/page.tsx"]).includes("backend-format-check"));
  assert.ok(!toIds(["scripts/shared/tool-runner.mts"]).includes("backend-format-check"));
  assert.ok(!toIds(["docs/pharmacy/README.md"]).includes("backend-format-check"));
  assert.ok(!toIds([]).includes("backend-format-check"));
});

test("pre-commitプランは削除のみの変更で内容ステップを計画しない", () => {
  assert.deepEqual(stepIds(planPreCommitSteps([])), ["local-paths"]);
  assert.equal(
    stepIds(planPreCommitSteps(["backend/tests/test_new.py"])).includes("weak-assertions"),
    true,
  );
});
