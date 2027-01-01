import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { test } from "node:test";
import { parse as parseYaml } from "yaml";
import {
  type CiJobKey,
  collectPrChangedFiles,
  SCRIPT_CI_IMPACT_TABLE,
  selectCiJobs,
} from "./select-ci-jobs.mts";

const repoRoot = path.resolve(import.meta.dirname, "../..");
const cliScriptPath = path.join(repoRoot, "scripts", "shared", "select-ci-jobs.mts");

const ALL_JOB_KEYS: readonly CiJobKey[] = [
  "testScripts",
  "testFrontend",
  "testBackend",
  "postgres",
  "e2e",
  "storybook",
];

/** ディレクトリ配下の非テストファイル（相対 POSIX パス）を再帰収集する。 */
function collectNonTestScriptPaths(dir: string, prefix = "scripts"): string[] {
  const entries = readdirSync(dir, { withFileTypes: true });
  const files: string[] = [];
  for (const entry of entries) {
    if (entry.name === "__pycache__") {
      continue;
    }
    const rel = `${prefix}/${entry.name}`;
    if (entry.isDirectory()) {
      files.push(...collectNonTestScriptPaths(path.join(dir, entry.name), rel));
    } else if (
      entry.isFile() &&
      !entry.name.endsWith(".test.mts") &&
      !entry.name.endsWith(".test.mjs")
    ) {
      files.push(rel);
    }
  }
  return files.sort();
}

/** ディレクトリ配下の Python ファイルを再帰収集する。 */
function collectPythonFiles(dir: string): string[] {
  const entries = readdirSync(dir, { withFileTypes: true });
  const files: string[] = [];
  for (const entry of entries) {
    if (entry.name === "__pycache__") {
      continue;
    }
    const fullPath = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      files.push(...collectPythonFiles(fullPath));
    } else if (entry.isFile() && entry.name.endsWith(".py")) {
      files.push(fullPath);
    }
  }
  return files.sort();
}

/** Git の削除・改名および CLI 出力検証用の一時リポジトリを作成する。 */
function createTempGitRepo(): {
  cwd: string;
  git: (...args: string[]) => string;
  writeRepoFile: (relPath: string, content: string) => void;
  cleanup: () => void;
} {
  const cwd = mkdtempSync(path.join(os.tmpdir(), "select-ci-jobs-"));
  const git = (...args: string[]) =>
    execFileSync(
      "git",
      ["-C", cwd, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", ...args],
      { encoding: "utf8" },
    ).trim();

  const writeRepoFile = (relPath: string, content: string) => {
    const fullPath = path.join(cwd, relPath);
    mkdirSync(path.dirname(fullPath), { recursive: true });
    writeFileSync(fullPath, content, "utf8");
  };

  git("init", "--quiet", "--initial-branch=main");
  git("config", "--local", "core.autocrlf", "false");
  git("config", "--local", "commit.gpgSign", "false");

  writeRepoFile("scripts/backend/e2e-db.mts", "export const e2eDb = 1;\n");
  writeRepoFile("scripts/backend/check_glossary_sync.py", '"""dummy"""\n');
  writeRepoFile(
    ".agents/skills/docs-maintenance/scripts/check-docs.mts",
    "export const docs = 1;\n",
  );
  writeRepoFile("backend/app/sample.py", '"""sample"""\n');
  writeRepoFile("docs/README.md", "# docs\n");

  git("add", ".");
  git("commit", "-m", "chore: initial commit");
  git("update-ref", "refs/remotes/origin/main", "HEAD");

  const cleanup = () => {
    assert.equal(path.dirname(cwd), os.tmpdir());
    rmSync(cwd, { recursive: true, force: true });
  };

  return { cwd, git, writeRepoFile, cleanup };
}

/** `GITHUB_OUTPUT` 形式（key=value）のテキストを Map にパースする。 */
function parseGithubOutput(content: string): Map<string, string> {
  const outputs = new Map<string, string>();
  for (const rawLine of content.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line) {
      continue;
    }
    const separatorIndex = line.indexOf("=");
    if (separatorIndex > 0) {
      outputs.set(line.slice(0, separatorIndex), line.slice(separatorIndex + 1));
    }
  }
  return outputs;
}

test("TC-01 (AC-01): 影響を限定できる Script のみの PR では test:scripts のみ実行しアプリテストを省略する", () => {
  const cases: readonly (readonly string[])[] = [
    [".agents/skills/docs-maintenance/scripts/check-docs.mts"],
    ["scripts/shared/check-local-paths.mts", ".agents/verification.md"],
    ["scripts/shared/check-layers.test.mts"],
    ["scripts/backend/lint-backend.mts"],
    ["scripts/frontend/check-source-boundaries.mts"],
  ];

  for (const changedFiles of cases) {
    const result = selectCiJobs({ eventName: "pull_request", changedFiles });

    assert.equal(result.runHeavy, true, `${changedFiles.join(", ")}: runHeavy`);
    assert.equal(result.runAllUnitTests, false, `${changedFiles.join(", ")}: runAllUnitTests`);
    assert.equal(result.runTestScripts, true, `${changedFiles.join(", ")}: runTestScripts`);
    assert.equal(result.runTestFrontend, false, `${changedFiles.join(", ")}: runTestFrontend`);
    assert.equal(result.runTestBackend, false, `${changedFiles.join(", ")}: runTestBackend`);
    assert.equal(result.runPostgres, false, `${changedFiles.join(", ")}: runPostgres`);
    assert.equal(result.runE2e, false, `${changedFiles.join(", ")}: runE2e`);
    assert.equal(result.runStorybook, false, `${changedFiles.join(", ")}: runStorybook`);
    assert.equal(result.fallbackReason, null, `${changedFiles.join(", ")}: fallbackReason`);

    for (const skippedKey of [
      "testFrontend",
      "testBackend",
      "postgres",
      "e2e",
      "storybook",
    ] as const) {
      assert.ok(
        result.reasons[skippedKey].trim().length > 0,
        `${changedFiles.join(", ")}: 省略ジョブ ${skippedKey} のスキップ理由が記録されること`,
      );
    }
  }
});

test("TC-02 (AC-01): 文書・エージェント手順のみの PR では重いジョブをすべて省略し、共有設定の変更では単体テストを実行する", () => {
  const docsOnly = selectCiJobs({
    eventName: "pull_request",
    changedFiles: ["docs/INDEX.md", ".agents/verification.md"],
  });

  assert.equal(docsOnly.runHeavy, false);
  assert.equal(docsOnly.runAllUnitTests, false);
  assert.equal(docsOnly.runTestScripts, false);
  assert.equal(docsOnly.runTestFrontend, false);
  assert.equal(docsOnly.runTestBackend, false);
  assert.equal(docsOnly.runPostgres, false);
  assert.equal(docsOnly.runE2e, false);
  assert.equal(docsOnly.runStorybook, false);
  assert.equal(docsOnly.fallbackReason, null);

  for (const configPath of [
    ".agents/project/config/okf.config.json",
    "scripts/config/boundaries.config.json",
  ]) {
    const config = selectCiJobs({
      eventName: "pull_request",
      changedFiles: ["docs/INDEX.md", configPath],
    });

    assert.equal(config.runHeavy, true, `${configPath}: runHeavy`);
    assert.equal(config.runAllUnitTests, true, `${configPath}: runAllUnitTests`);
    assert.equal(config.runTestScripts, true, `${configPath}: runTestScripts`);
    assert.equal(config.runTestFrontend, true, `${configPath}: runTestFrontend`);
    assert.equal(config.runTestBackend, true, `${configPath}: runTestBackend`);
    assert.equal(config.runPostgres, false, `${configPath}: runPostgres`);
    assert.equal(config.runE2e, false, `${configPath}: runE2e`);
    assert.equal(config.runStorybook, false, `${configPath}: runStorybook`);
  }
});

test("TC-03 (AC-02): Python 検査器・ランナーの変更では test:scripts と test:backend のみ実行する", () => {
  const pythonScripts = [
    "scripts/backend/check_application_import_contracts.py",
    "scripts/backend/check_backend_dead_code.py",
    "scripts/backend/check_glossary_sync.py",
    "scripts/backend/check_test_assertions.py",
    "scripts/backend/run_backend_mutation.py",
  ];

  for (const scriptPath of pythonScripts) {
    const result = selectCiJobs({
      eventName: "pull_request",
      changedFiles: [scriptPath],
    });

    assert.equal(result.runHeavy, true, `${scriptPath}: runHeavy`);
    assert.equal(result.runAllUnitTests, false, `${scriptPath}: runAllUnitTests`);
    assert.equal(result.runTestScripts, true, `${scriptPath}: runTestScripts`);
    assert.equal(result.runTestBackend, true, `${scriptPath}: runTestBackend`);
    assert.equal(result.runTestFrontend, false, `${scriptPath}: runTestFrontend`);
    assert.equal(result.runPostgres, false, `${scriptPath}: runPostgres`);
    assert.equal(result.runE2e, false, `${scriptPath}: runE2e`);
    assert.equal(result.runStorybook, false, `${scriptPath}: runStorybook`);
  }
});

test("TC-04 (AC-02): E2E 起動スクリプトの変更では test:scripts と E2E のみ実行する", () => {
  for (const scriptPath of [
    "scripts/backend/e2e-db.mts",
    "scripts/backend/start-e2e-backend.mts",
  ]) {
    const result = selectCiJobs({
      eventName: "pull_request",
      changedFiles: [scriptPath],
    });

    assert.equal(result.runHeavy, true, `${scriptPath}: runHeavy`);
    assert.equal(result.runAllUnitTests, false, `${scriptPath}: runAllUnitTests`);
    assert.equal(result.runTestScripts, true, `${scriptPath}: runTestScripts`);
    assert.equal(result.runE2e, true, `${scriptPath}: runE2e`);
    assert.equal(result.runTestFrontend, false, `${scriptPath}: runTestFrontend`);
    assert.equal(result.runTestBackend, false, `${scriptPath}: runTestBackend`);
    assert.equal(result.runPostgres, false, `${scriptPath}: runPostgres`);
    assert.equal(result.runStorybook, false, `${scriptPath}: runStorybook`);
  }
});

test("TC-05 (AC-02): API 型生成スクリプトの変更では test:scripts / test:frontend / E2E / Storybook を実行する", () => {
  const result = selectCiJobs({
    eventName: "pull_request",
    changedFiles: ["scripts/frontend/generate-api-types.mts"],
  });

  assert.equal(result.runHeavy, true);
  assert.equal(result.runAllUnitTests, false);
  assert.equal(result.runTestScripts, true);
  assert.equal(result.runTestFrontend, true);
  assert.equal(result.runE2e, true);
  assert.equal(result.runStorybook, true);
  assert.equal(result.runTestBackend, false);
  assert.equal(result.runPostgres, false);
});

test("TC-06 (AC-02): 共通ツール tool-runner.mts の変更では Postgres 以外の依存先テストを実行する", () => {
  const result = selectCiJobs({
    eventName: "pull_request",
    changedFiles: ["scripts/shared/tool-runner.mts"],
  });

  assert.equal(result.runHeavy, true);
  assert.equal(result.runAllUnitTests, true);
  assert.equal(result.runTestScripts, true);
  assert.equal(result.runTestFrontend, true);
  assert.equal(result.runTestBackend, true);
  assert.equal(result.runE2e, true);
  assert.equal(result.runStorybook, true);
  assert.equal(result.runPostgres, false);
});

test("TC-07 (AC-02): SCRIPT_CI_IMPACT_TABLE が実リポジトリの全非テスト Script と 1 対 1 一致し、backend/tests が参照する Python 検査器がすべて testBackend=true である", () => {
  const bundleScriptDirs = [
    ".agents/skills/docs-maintenance/scripts",
    ".agents/skills/issue-refinement/scripts",
    ".agents/skills/issue-router/scripts",
  ];
  const actualScripts = [
    ...collectNonTestScriptPaths(path.join(repoRoot, "scripts")),
    ...bundleScriptDirs.flatMap((dir) =>
      collectNonTestScriptPaths(path.join(repoRoot, dir), dir).filter(
        (file) => !file.endsWith("package.json"),
      ),
    ),
  ].sort();
  const tableKeys = Object.keys(SCRIPT_CI_IMPACT_TABLE).sort();

  assert.deepEqual(tableKeys, actualScripts);

  const backendPythonScripts = actualScripts.filter(
    (file) =>
      (file.startsWith("scripts/backend/") || file.includes("/scripts/")) && file.endsWith(".py"),
  );
  const backendTestContents = collectPythonFiles(path.join(repoRoot, "backend", "tests")).map(
    (file) => readFileSync(file, "utf8"),
  );

  const referencedPythonScripts = backendPythonScripts.filter((scriptPath) => {
    const fileName = path.posix.basename(scriptPath);
    return backendTestContents.some(
      (content) => content.includes(fileName) && content.includes("scripts"),
    );
  });

  assert.ok(
    referencedPythonScripts.length > 0,
    "backend/tests/ から参照される scripts/backend/*.py が 1 件以上検出されること",
  );

  for (const scriptPath of referencedPythonScripts) {
    const impact = SCRIPT_CI_IMPACT_TABLE[scriptPath];
    assert.ok(impact, `${scriptPath} が SCRIPT_CI_IMPACT_TABLE に登録されていること`);
    assert.equal(
      impact.testBackend,
      true,
      `backend/tests/ から参照される ${scriptPath} は testBackend=true であること`,
    );
    assert.equal(
      impact.testScripts,
      true,
      `backend/tests/ から参照される ${scriptPath} は testScripts=true であること`,
    );
  }
});

test("TC-08 (AC-03): アプリや複数種別 Script が混在する PR では各パスの必要ジョブの和集合が欠落なく選ばれる", () => {
  const withBackend = selectCiJobs({
    eventName: "pull_request",
    changedFiles: ["scripts/shared/check-local-paths.mts", "backend/app/main.py"],
  });
  assert.equal(withBackend.runHeavy, true);
  assert.equal(withBackend.runAllUnitTests, true);
  assert.equal(withBackend.runTestScripts, true);
  assert.equal(withBackend.runTestFrontend, true);
  assert.equal(withBackend.runTestBackend, true);
  assert.equal(withBackend.runPostgres, true);
  assert.equal(withBackend.runE2e, true);
  assert.equal(withBackend.runStorybook, false);

  const withFrontend = selectCiJobs({
    eventName: "pull_request",
    changedFiles: ["scripts/shared/check-local-paths.mts", "frontend/src/app/page.tsx"],
  });
  assert.equal(withFrontend.runHeavy, true);
  assert.equal(withFrontend.runAllUnitTests, true);
  assert.equal(withFrontend.runTestScripts, true);
  assert.equal(withFrontend.runTestFrontend, true);
  assert.equal(withFrontend.runTestBackend, true);
  assert.equal(withFrontend.runPostgres, false);
  assert.equal(withFrontend.runE2e, true);
  assert.equal(withFrontend.runStorybook, true);

  const mixedScripts = selectCiJobs({
    eventName: "pull_request",
    changedFiles: ["scripts/backend/check_glossary_sync.py", "scripts/backend/e2e-db.mts"],
  });
  assert.equal(mixedScripts.runHeavy, true);
  assert.equal(mixedScripts.runAllUnitTests, false);
  assert.equal(mixedScripts.runTestScripts, true);
  assert.equal(mixedScripts.runTestFrontend, false);
  assert.equal(mixedScripts.runTestBackend, true);
  assert.equal(mixedScripts.runPostgres, false);
  assert.equal(mixedScripts.runE2e, true);
  assert.equal(mixedScripts.runStorybook, false);
});

test("TC-09 (AC-03): 一時 Git リポジトリでの削除・改名（--no-renames）で旧パス・削除パスが欠落しない", () => {
  const repo = createTempGitRepo();
  try {
    // (a) scripts/backend/e2e-db.mts の削除
    repo.git("checkout", "-b", "case-delete", "main");
    repo.git("rm", "scripts/backend/e2e-db.mts");
    repo.git("commit", "-m", "chore: delete e2e-db");

    const deletedFiles = collectPrChangedFiles({ cwd: repo.cwd, baseRef: "main" });
    assert.deepEqual(deletedFiles, ["scripts/backend/e2e-db.mts"]);
    const deleteResult = selectCiJobs({ eventName: "pull_request", changedFiles: deletedFiles });
    assert.equal(deleteResult.runTestScripts, true);
    assert.equal(deleteResult.runE2e, true);
    assert.equal(deleteResult.runTestFrontend, false);
    assert.equal(deleteResult.runTestBackend, false);
    assert.equal(deleteResult.runPostgres, false);
    assert.equal(deleteResult.runStorybook, false);

    // (b) scripts/backend/check_glossary_sync.py -> scripts/shared/renamed-helper.py へ改名
    repo.git("checkout", "-b", "case-rename-script", "main");
    mkdirSync(path.join(repo.cwd, "scripts", "shared"), { recursive: true });
    repo.git("mv", "scripts/backend/check_glossary_sync.py", "scripts/shared/renamed-helper.py");
    repo.git("commit", "-m", "chore: rename script");

    const renamedScriptFiles = collectPrChangedFiles({ cwd: repo.cwd, baseRef: "main" });
    assert.deepEqual(renamedScriptFiles?.slice().sort(), [
      "scripts/backend/check_glossary_sync.py",
      "scripts/shared/renamed-helper.py",
    ]);
    const renameScriptResult = selectCiJobs({
      eventName: "pull_request",
      changedFiles: renamedScriptFiles,
    });
    assert.equal(renameScriptResult.runHeavy, true);
    assert.equal(renameScriptResult.runAllUnitTests, true);
    assert.equal(renameScriptResult.runTestScripts, true);
    assert.equal(renameScriptResult.runTestFrontend, true);
    assert.equal(renameScriptResult.runTestBackend, true);
    assert.equal(renameScriptResult.runPostgres, true);
    assert.equal(renameScriptResult.runE2e, true);
    assert.equal(renameScriptResult.runStorybook, true);
    assert.equal(renameScriptResult.fallbackReason, "unknown_path");

    // (c) backend/app/sample.py -> docs/sample.md へ改名
    repo.git("checkout", "-b", "case-rename-backend", "main");
    repo.git("mv", "backend/app/sample.py", "docs/sample.md");
    repo.git("commit", "-m", "chore: move backend file to docs");

    const renamedBackendFiles = collectPrChangedFiles({ cwd: repo.cwd, baseRef: "main" });
    assert.deepEqual(renamedBackendFiles?.slice().sort(), [
      "backend/app/sample.py",
      "docs/sample.md",
    ]);
    const renameBackendResult = selectCiJobs({
      eventName: "pull_request",
      changedFiles: renamedBackendFiles,
    });
    assert.equal(renameBackendResult.runTestBackend, true);
    assert.equal(renameBackendResult.runPostgres, true);
    assert.equal(renameBackendResult.runE2e, true);
  } finally {
    repo.cleanup();
  }
});

test("TC-10 (AC-03): ロックファイル・CI 設定・判定スクリプト自身の変更では全体を実行する", () => {
  const fullRunTriggers = [
    "package.json",
    "pnpm-lock.yaml",
    "pnpm-workspace.yaml",
    ".github/workflows/ci.yml",
    "scripts/shared/select-ci-jobs.mts",
  ];

  for (const filePath of fullRunTriggers) {
    const result = selectCiJobs({
      eventName: "pull_request",
      changedFiles: [filePath],
    });

    assert.equal(result.runHeavy, true, `${filePath}: runHeavy`);
    assert.equal(result.runAllUnitTests, true, `${filePath}: runAllUnitTests`);
    assert.equal(result.runTestScripts, true, `${filePath}: runTestScripts`);
    assert.equal(result.runTestFrontend, true, `${filePath}: runTestFrontend`);
    assert.equal(result.runTestBackend, true, `${filePath}: runTestBackend`);
    assert.equal(result.runPostgres, true, `${filePath}: runPostgres`);
    assert.equal(result.runE2e, true, `${filePath}: runE2e`);
    assert.equal(result.runStorybook, true, `${filePath}: runStorybook`);
    assert.ok(result.summary.trim().length > 0, `${filePath}: summary が空でないこと`);
    for (const key of ALL_JOB_KEYS) {
      assert.ok(
        result.reasons[key].trim().length > 0,
        `${filePath}: ${key} の実行理由が記録されること`,
      );
    }
  }
});

test("TC-11 (AC-03): 差分取得失敗・空差分・未知パス・非 PR イベントではフェイルセーフで全体を実行し理由を記録する", () => {
  const failSafeCases: readonly {
    label: string;
    eventName: string;
    changedFiles: readonly string[] | null;
    expectedReason: "diff_failed" | "empty_diff" | "unknown_path" | "non_pull_request";
  }[] = [
    {
      label: "差分取得失敗 (null)",
      eventName: "pull_request",
      changedFiles: null,
      expectedReason: "diff_failed",
    },
    {
      label: "空差分 ([])",
      eventName: "pull_request",
      changedFiles: [],
      expectedReason: "empty_diff",
    },
    {
      label: "未知の Script",
      eventName: "pull_request",
      changedFiles: ["scripts/shared/unclassified-new-tool.mts"],
      expectedReason: "unknown_path",
    },
    {
      label: "束の未知 Script",
      eventName: "pull_request",
      changedFiles: [".agents/skills/docs-maintenance/scripts/new-check.mts"],
      expectedReason: "unknown_path",
    },
    {
      label: "未知のルートファイル",
      eventName: "pull_request",
      changedFiles: ["unknown-root.conf"],
      expectedReason: "unknown_path",
    },
    {
      label: "main push イベント",
      eventName: "push",
      changedFiles: ["docs/INDEX.md"],
      expectedReason: "non_pull_request",
    },
    {
      label: "workflow_dispatch イベント",
      eventName: "workflow_dispatch",
      changedFiles: ["docs/INDEX.md"],
      expectedReason: "non_pull_request",
    },
  ];

  for (const testCase of failSafeCases) {
    const result = selectCiJobs({
      eventName: testCase.eventName,
      changedFiles: testCase.changedFiles,
    });

    assert.equal(result.runHeavy, true, `${testCase.label}: runHeavy`);
    assert.equal(result.runAllUnitTests, true, `${testCase.label}: runAllUnitTests`);
    assert.equal(result.runTestScripts, true, `${testCase.label}: runTestScripts`);
    assert.equal(result.runTestFrontend, true, `${testCase.label}: runTestFrontend`);
    assert.equal(result.runTestBackend, true, `${testCase.label}: runTestBackend`);
    assert.equal(result.runPostgres, true, `${testCase.label}: runPostgres`);
    assert.equal(result.runE2e, true, `${testCase.label}: runE2e`);
    assert.equal(result.runStorybook, true, `${testCase.label}: runStorybook`);
    assert.equal(
      result.fallbackReason,
      testCase.expectedReason,
      `${testCase.label}: fallbackReason`,
    );
    assert.ok(
      result.summary.includes(testCase.expectedReason),
      `${testCase.label}: summary に ${testCase.expectedReason} が含まれること (${result.summary})`,
    );
  }

  // CLI 実行時に存在しない baseRef で差分取得が失敗しても終了コード 0 で全体実行＋diff_failed を出力すること。
  const repo = createTempGitRepo();
  try {
    const githubOutputPath = path.join(repo.cwd, "github_output.txt");
    const stepSummaryPath = path.join(repo.cwd, "step_summary.md");
    writeFileSync(githubOutputPath, "", "utf8");
    writeFileSync(stepSummaryPath, "", "utf8");

    const cliResult = spawnSync(
      process.execPath,
      [cliScriptPath, "--event", "pull_request", "--base-ref", "nonexistent-base-ref-939"],
      {
        cwd: repo.cwd,
        encoding: "utf8",
        env: {
          ...process.env,
          GITHUB_OUTPUT: githubOutputPath,
          GITHUB_STEP_SUMMARY: stepSummaryPath,
        },
      },
    );

    assert.equal(cliResult.status, 0, `CLI が非ゼロ終了した: ${cliResult.stderr}`);
    const outputs = parseGithubOutput(readFileSync(githubOutputPath, "utf8"));
    for (const key of [
      "run_heavy",
      "run_all_unit_tests",
      "run_test_scripts",
      "run_test_frontend",
      "run_test_backend",
      "run_postgres",
      "run_e2e",
      "run_storybook",
    ]) {
      assert.equal(outputs.get(key), "true", `GITHUB_OUTPUT の ${key} が true であること`);
    }
    assert.match(outputs.get("summary") ?? "", /diff_failed/);
    assert.match(readFileSync(stepSummaryPath, "utf8"), /diff_failed/);
  } finally {
    repo.cleanup();
  }
});

test("TC-12 (AC-01/AC-04): ci.yml で必須チェック Check が常時実行・選別分岐し、changes と test が細分化出力・分岐ステップを持つ", () => {
  interface WorkflowStep {
    name?: string;
    id?: string;
    if?: string;
    run?: string;
    uses?: string;
    with?: Record<string, unknown>;
  }
  interface WorkflowJob {
    name?: string;
    if?: string;
    needs?: string | string[];
    outputs?: Record<string, string>;
    steps?: WorkflowStep[];
  }
  interface WorkflowYaml {
    jobs: Record<string, WorkflowJob>;
  }

  const ciYaml = parseYaml(
    readFileSync(path.join(repoRoot, ".github", "workflows", "ci.yml"), "utf8"),
  ) as WorkflowYaml;

  // 1. 必須チェック Check は changes の成否にかかわらず常時実行されること（永続待ち防止）。
  // AC-01 の選別では needs: changes と if: always() の組み合わせで常時実行を保証し、
  // 判定不能時は full 側へフォールバックする。if なし・needs なしの旧契約は廃止。
  const checkJob = ciYaml.jobs.check;
  assert.ok(checkJob, "jobs.check が存在すること");
  assert.equal(checkJob.name, "Check");
  assert.equal(checkJob.if, "always()", "jobs.check は常時実行（if: always()）であること");
  const checkNeeds = Array.isArray(checkJob.needs) ? checkJob.needs : [checkJob.needs];
  assert.equal(
    checkNeeds.includes("changes"),
    true,
    "jobs.check は changes の出力を参照するため needs: changes を持つこと",
  );
  // checkout は浅いクローンでよい（AC-04。完全履歴が必要なのは changes ジョブのみ）。
  const checkCheckout = (checkJob.steps ?? []).find((step) =>
    step.uses?.startsWith("actions/checkout"),
  );
  assert.ok(checkCheckout, "jobs.check に checkout ステップがあること");
  assert.notEqual(
    checkCheckout?.with?.["fetch-depth"],
    0,
    "jobs.check の checkout に fetch-depth: 0 を付けてはならない",
  );
  // full / light の分岐ステップを持ち、light 側は docs-only（run_heavy == 'false'）のときだけ実行されること。
  const checkSteps = checkJob.steps ?? [];
  assert.equal(
    checkSteps.some(
      (step) =>
        step.run?.trim() === "pnpm check" &&
        (step.if?.includes("run_heavy") ?? false) &&
        (step.if?.includes("result") ?? false),
    ),
    true,
    "jobs.check に run_heavy に応じた pnpm check（full）分岐ステップがあること",
  );
  assert.equal(
    checkSteps.some(
      (step) =>
        step.run?.trim() === "pnpm check:light" &&
        (step.if?.includes("run_heavy") ?? false) &&
        (step.if?.includes("'false'") ?? false),
    ),
    true,
    "jobs.check に docs-only 時の pnpm check:light 分岐ステップがあること",
  );
  // ソース由来の増分キャッシュはローリング方式（実行ごとのユニークキー＋restore-keys）で
  // 保存を継続し、初回スナップショットへの凍結を防ぐ。lock ハッシュのみのキー（exact hit で
  // 保存スキップ）は禁止。依存内容で一意に定まる pnpm store 等は対象外。
  for (const [jobName, cachePrefix] of [
    ["check", "check-cache-"],
    ["storybook", "storybook-cache-"],
  ] as const) {
    const cacheStep = (ciYaml.jobs[jobName]?.steps ?? []).find((step) =>
      String(step.with?.["key"] ?? "").includes(cachePrefix),
    );
    assert.ok(cacheStep, `jobs.${jobName} に ${cachePrefix} の復元ステップがあること`);
    assert.match(
      String(cacheStep?.with?.["key"] ?? ""),
      /github\.sha/,
      `jobs.${jobName} の増分キャッシュキーは実行ごとに変わる必要がある`,
    );
    assert.ok(
      String(cacheStep?.with?.["restore-keys"] ?? "").includes(cachePrefix),
      `jobs.${jobName} の増分キャッシュは restore-keys で前方一致復元する必要がある`,
    );
  }

  // 2. changes ジョブが select-ci-jobs.mts を呼び出し、必要な出力をすべて公開すること。
  const changesJob = ciYaml.jobs.changes;
  assert.ok(changesJob, "jobs.changes が存在すること");
  const expectedOutputs = [
    "run_heavy",
    "run_all_unit_tests",
    "run_test_scripts",
    "run_test_frontend",
    "run_test_backend",
    "run_postgres",
    "run_e2e",
    "run_storybook",
    "summary",
  ];
  for (const outputName of expectedOutputs) {
    assert.ok(
      changesJob.outputs?.[outputName],
      `jobs.changes.outputs.${outputName} が定義されていること`,
    );
  }
  assert.equal(
    (changesJob.steps ?? []).some((step) =>
      step.run?.includes("scripts/shared/select-ci-jobs.mts"),
    ),
    true,
    "jobs.changes が scripts/shared/select-ci-jobs.mts を実行すること",
  );

  // 3. test ジョブが run_all_unit_tests と部分実行の分岐ステップを持つこと。
  const testJob = ciYaml.jobs.test;
  assert.ok(testJob, "jobs.test が存在すること");
  const testSteps = testJob.steps ?? [];
  assert.equal(
    testSteps.some(
      (step) =>
        step.run?.trim() === "pnpm test" && (step.if?.includes("run_all_unit_tests") ?? false),
    ),
    true,
    "jobs.test に run_all_unit_tests 条件付きの pnpm test ステップがあること",
  );
  for (const [scriptCmd, outputKey] of [
    ["pnpm test:scripts", "run_test_scripts"],
    ["pnpm test:frontend", "run_test_frontend"],
    ["pnpm test:backend", "run_test_backend"],
  ] as const) {
    assert.equal(
      testSteps.some(
        (step) =>
          step.run?.trim() === scriptCmd &&
          (step.if?.includes(outputKey) ?? false) &&
          (step.if?.includes("run_all_unit_tests") ?? false),
      ),
      true,
      `jobs.test に ${outputKey} に応じた ${scriptCmd} 分岐ステップがあること`,
    );
  }

  // 4. 他の条件付きジョブの既存契約が維持されていること。
  assert.match(ciYaml.jobs["postgres-integration"]?.if ?? "", /run_postgres/);
  assert.match(ciYaml.jobs.e2e?.if ?? "", /run_e2e/);
  assert.match(ciYaml.jobs.storybook?.if ?? "", /run_storybook/);
  assert.match(ciYaml.jobs.build?.if ?? "", /github\.event_name != 'pull_request'/);
  assert.match(ciYaml.jobs.build?.if ?? "", /run_storybook/);
});

test("TC-13 (AC-04): CLI が GITHUB_OUTPUT に全フラグと summary を出力し、GITHUB_STEP_SUMMARY にジョブごとの実行・スキップ理由の表を出力する", () => {
  const repo = createTempGitRepo();
  try {
    repo.git("checkout", "-b", "case-scripts-only", "main");
    repo.writeRepoFile(
      ".agents/skills/docs-maintenance/scripts/check-docs.mts",
      "export const docs = 2;\n",
    );
    repo.git("add", ".agents/skills/docs-maintenance/scripts/check-docs.mts");
    repo.git("commit", "-m", "chore: update docs script");

    const githubOutputPath = path.join(repo.cwd, "github_output.txt");
    const stepSummaryPath = path.join(repo.cwd, "step_summary.md");
    writeFileSync(githubOutputPath, "", "utf8");
    writeFileSync(stepSummaryPath, "", "utf8");

    const cliResult = spawnSync(
      process.execPath,
      [cliScriptPath, "--event", "pull_request", "--base-ref", "main"],
      {
        cwd: repo.cwd,
        encoding: "utf8",
        env: {
          ...process.env,
          GITHUB_OUTPUT: githubOutputPath,
          GITHUB_STEP_SUMMARY: stepSummaryPath,
        },
      },
    );

    assert.equal(cliResult.status, 0, `CLI が非ゼロ終了した: ${cliResult.stderr}`);

    const outputs = parseGithubOutput(readFileSync(githubOutputPath, "utf8"));
    assert.equal(outputs.get("run_heavy"), "true");
    assert.equal(outputs.get("run_all_unit_tests"), "false");
    assert.equal(outputs.get("run_test_scripts"), "true");
    assert.equal(outputs.get("run_test_frontend"), "false");
    assert.equal(outputs.get("run_test_backend"), "false");
    assert.equal(outputs.get("run_postgres"), "false");
    assert.equal(outputs.get("run_e2e"), "false");
    assert.equal(outputs.get("run_storybook"), "false");
    assert.ok((outputs.get("summary") ?? "").trim().length > 0, "summary が出力されること");

    const stepSummary = readFileSync(stepSummaryPath, "utf8");
    assert.match(stepSummary, /\|/, "GITHUB_STEP_SUMMARY に Markdown テーブルが含まれること");
    assert.match(
      stepSummary,
      /skip|スキップ|省略/i,
      "GITHUB_STEP_SUMMARY にスキップ状態・理由が含まれること",
    );
    assert.match(
      stepSummary,
      /scripts\/docs-okf\/check-docs\.mts|test:scripts|testScripts/,
      "GITHUB_STEP_SUMMARY に対象ジョブまたは変更ファイルの情報が含まれること",
    );
  } finally {
    repo.cleanup();
  }
});

test("TC-14 (AC-03): GITHUB_OUTPUT への追記に失敗したとき CLI は非ゼロ終了する", () => {
  const repo = createTempGitRepo();
  try {
    repo.git("checkout", "-b", "case-output-error", "main");
    repo.writeRepoFile(
      ".agents/skills/docs-maintenance/scripts/check-docs.mts",
      "export const docs = 2;\n",
    );
    repo.git("add", ".agents/skills/docs-maintenance/scripts/check-docs.mts");
    repo.git("commit", "-m", "chore: update docs script");

    // ディレクトリパスを GITHUB_OUTPUT に渡して appendFileSync を失敗させる
    const badOutputPath = path.join(repo.cwd, "not-a-file");
    mkdirSync(badOutputPath, { recursive: true });

    const cliResult = spawnSync(
      process.execPath,
      [cliScriptPath, "--event", "pull_request", "--base-ref", "main"],
      {
        cwd: repo.cwd,
        encoding: "utf8",
        env: {
          ...process.env,
          GITHUB_OUTPUT: badOutputPath,
        },
      },
    );

    assert.notEqual(
      cliResult.status,
      0,
      "GITHUB_OUTPUT への追記失敗時に終了コード 0 で握り潰してはならない",
    );
  } finally {
    repo.cleanup();
  }
});

test("TC-15 (AC-03): アプリ配下の .md ファイル変更は文書扱いせず対象アプリのテストを実行する", () => {
  const backendMd = selectCiJobs({
    eventName: "pull_request",
    changedFiles: ["backend/tests/fixtures/sample.md"],
  });
  assert.equal(backendMd.runTestBackend, true);
  assert.equal(backendMd.runPostgres, true);
  assert.equal(backendMd.runE2e, true);

  const frontendMd = selectCiJobs({
    eventName: "pull_request",
    changedFiles: ["frontend/src/fixtures/sample.md"],
  });
  assert.equal(frontendMd.runTestFrontend, true);
  assert.equal(frontendMd.runE2e, true);
  assert.equal(frontendMd.runStorybook, true);
});
