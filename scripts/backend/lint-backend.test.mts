import assert from "node:assert/strict";
import path from "node:path";
import { test } from "node:test";
import { buildBackendLintSteps, runBackendLint } from "./lint-backend.mts";

test("buildBackendLintSteps は 6 つのバックエンド lint ステップを正しい順序と引数で構築する", () => {
  const root = path.resolve("repo-root");
  const backendDir = path.join(root, "backend");
  const steps = buildBackendLintSteps(root, {
    node: "node-bin",
    python: "python-bin",
    ruff: "ruff-bin",
  });

  assert.deepEqual(
    steps.map((step) => step.id),
    [
      "store-domain-layout",
      "weak-assertions",
      "backend-dead-code",
      "ruff-check",
      "import-linter",
      "application-import-contracts",
    ],
  );
  assert.equal(steps[0]?.command, "node-bin");
  assert.deepEqual(steps[0]?.args, [
    ".agents/skills/domain-glossary-sync/scripts/check-store-domain-layout.mts",
  ]);
  assert.equal(steps[0]?.cwd, root);

  assert.equal(steps[1]?.command, "python-bin");
  assert.deepEqual(steps[1]?.args, [
    "-B",
    "-X",
    "utf8",
    "../.agents/skills/test-design/scripts/check-test-assertions.py",
    "--config",
    ".agents/project/config/assertions.config.json",
  ]);
  assert.equal(steps[1]?.cwd, backendDir);

  assert.equal(steps[2]?.command, "python-bin");
  assert.deepEqual(steps[2]?.args, [
    "-B",
    "-X",
    "utf8",
    "../scripts/backend/check-backend-dead-code.py",
    "--config",
    ".agents/project/config/dead-code.config.json",
  ]);
  assert.equal(steps[2]?.cwd, backendDir);

  assert.equal(steps[3]?.command, "ruff-bin");
  assert.deepEqual(steps[3]?.args, ["check", ".", "../scripts", "../.agents/skills"]);
  assert.equal(steps[3]?.cwd, backendDir);

  assert.equal(steps[4]?.command, "python-bin");
  assert.deepEqual(steps[4]?.args, [
    "-B",
    "-X",
    "utf8",
    "-c",
    "from importlinter.cli import lint_imports_command; lint_imports_command()",
    "--cache-dir",
    "../.cache/import-linter",
  ]);
  assert.equal(steps[4]?.cwd, backendDir);

  assert.equal(steps[5]?.command, "python-bin");
  assert.deepEqual(steps[5]?.args, [
    "-B",
    "-X",
    "utf8",
    "../.agents/skills/ddd-onion-bestpractices/scripts/check-application-import-contracts.py",
  ]);
  assert.equal(steps[5]?.cwd, backendDir);
});

test("runBackendLint は途中ステップの失敗で後続を実行せずその終了コードを返す", () => {
  const executed: string[] = [];
  const exitCode = runBackendLint(path.resolve("repo-root"), {
    resolvePython: () => "python-bin",
    resolveRuff: () => "ruff-bin",
    runStep: (step) => {
      executed.push(step.id);
      return step.id === "backend-dead-code" ? 2 : 0;
    },
    writeError: () => {},
  });

  assert.equal(exitCode, 2);
  assert.deepEqual(executed, ["store-domain-layout", "weak-assertions", "backend-dead-code"]);
});

test("runBackendLint は Python または Ruff が見つからない場合に日本語エラーで終了コード 1 を返す", () => {
  const errors: string[] = [];
  const missingPython = runBackendLint(path.resolve("repo-root"), {
    resolvePython: () => undefined,
    resolveRuff: () => "ruff-bin",
    runStep: () => {
      throw new Error("実行されないこと");
    },
    writeError: (message) => errors.push(message),
  });
  assert.equal(missingPython, 1);
  assert.match(errors[0] ?? "", /Python が見つかりません/);

  const missingRuff = runBackendLint(path.resolve("repo-root"), {
    resolvePython: () => "python-bin",
    resolveRuff: () => undefined,
    runStep: () => {
      throw new Error("実行されないこと");
    },
    writeError: (message) => errors.push(message),
  });
  assert.equal(missingRuff, 1);
  assert.match(errors[1] ?? "", /Ruff が見つかりません/);
});
