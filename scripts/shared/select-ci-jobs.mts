import { execFileSync } from "node:child_process";
import { appendFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

/** CI ジョブ単位の影響フラグ。 */
export interface CiJobImpact {
  readonly testScripts: boolean;
  readonly testFrontend: boolean;
  readonly testBackend: boolean;
  readonly postgres: boolean;
  readonly e2e: boolean;
  readonly storybook: boolean;
}

/** 判定対象ジョブのキー。 */
export type CiJobKey = keyof CiJobImpact;

/** 安全側（全体実行）へフォールバックした理由コード。 */
export type CiFallbackReason = "non_pull_request" | "diff_failed" | "empty_diff" | "unknown_path";

/** CI ジョブ選択への入力。 */
export interface CiJobSelectionInput {
  readonly eventName: string;
  readonly changedFiles: readonly string[] | null;
}

/** CI ジョブ選択の結果。 */
export interface CiJobSelectionResult {
  readonly runHeavy: boolean;
  readonly runAllUnitTests: boolean;
  readonly runTestScripts: boolean;
  readonly runTestFrontend: boolean;
  readonly runTestBackend: boolean;
  readonly runPostgres: boolean;
  readonly runE2e: boolean;
  readonly runStorybook: boolean;
  readonly fallbackReason: CiFallbackReason | null;
  readonly reasons: Readonly<Record<CiJobKey, string>>;
  readonly summary: string;
}

const JOB_KEYS: readonly CiJobKey[] = [
  "testScripts",
  "testFrontend",
  "testBackend",
  "postgres",
  "e2e",
  "storybook",
];

const JOB_LABELS: Readonly<Record<CiJobKey, string>> = {
  testScripts: "test:scripts",
  testFrontend: "test:frontend",
  testBackend: "test:backend",
  postgres: "postgres",
  e2e: "e2e",
  storybook: "storybook",
};

/** Scripts テストのみに影響するジョブ集合。 */
const SCRIPTS_ONLY_IMPACT: CiJobImpact = {
  testScripts: true,
  testFrontend: false,
  testBackend: false,
  postgres: false,
  e2e: false,
  storybook: false,
};

/** Backend テストから参照される Python 検査器・ランナーのジョブ集合。 */
const BACKEND_PYTHON_IMPACT: CiJobImpact = {
  testScripts: true,
  testFrontend: false,
  testBackend: true,
  postgres: false,
  e2e: false,
  storybook: false,
};

/** E2E 起動スクリプトのジョブ集合。 */
const E2E_SCRIPT_IMPACT: CiJobImpact = {
  testScripts: true,
  testFrontend: false,
  testBackend: false,
  postgres: false,
  e2e: true,
  storybook: false,
};

/** API 型生成スクリプトのジョブ集合。 */
const API_TYPES_IMPACT: CiJobImpact = {
  testScripts: true,
  testFrontend: true,
  testBackend: false,
  postgres: false,
  e2e: true,
  storybook: true,
};

/** 共通ツール tool-runner.mts のジョブ集合。 */
const TOOL_RUNNER_IMPACT: CiJobImpact = {
  testScripts: true,
  testFrontend: true,
  testBackend: true,
  postgres: false,
  e2e: true,
  storybook: true,
};

/** 全ジョブを実行するジョブ集合。 */
const ALL_JOBS_IMPACT: CiJobImpact = {
  testScripts: true,
  testFrontend: true,
  testBackend: true,
  postgres: true,
  e2e: true,
  storybook: true,
};

/** 重いジョブを一切追加しないジョブ集合（文書・エージェント手順のみ）。 */
const NO_JOBS_IMPACT: CiJobImpact = {
  testScripts: false,
  testFrontend: false,
  testBackend: false,
  postgres: false,
  e2e: false,
  storybook: false,
};

/** 共有設定 JSON（.agents/project/config/*.json、scripts/config/*.json）のジョブ集合。 */
const SHARED_CONFIG_IMPACT: CiJobImpact = {
  testScripts: true,
  testFrontend: true,
  testBackend: true,
  postgres: false,
  e2e: false,
  storybook: false,
};

/** backend/ 配下および compose.yaml のジョブ集合。 */
const BACKEND_APP_IMPACT: CiJobImpact = {
  testScripts: true,
  testFrontend: true,
  testBackend: true,
  postgres: true,
  e2e: true,
  storybook: false,
};

/** frontend/ 配下のジョブ集合。 */
const FRONTEND_APP_IMPACT: CiJobImpact = {
  testScripts: true,
  testFrontend: true,
  testBackend: true,
  postgres: false,
  e2e: true,
  storybook: true,
};

/** ruff.toml のジョブ集合。 */
const RUFF_IMPACT: CiJobImpact = {
  testScripts: true,
  testFrontend: true,
  testBackend: true,
  postgres: true,
  e2e: false,
  storybook: false,
};

/** 常に全体実行とするルートファイル。 */
const FULL_RUN_PATHS: ReadonlySet<string> = new Set([
  "package.json",
  "pnpm-lock.yaml",
  "pnpm-workspace.yaml",
]);

/**
 * scripts/ 配下の非テストファイルと影響先ジョブの対応表。
 * 表にない scripts/ 配下のファイルは未知パスとして全体実行にフォールバックする。
 */
export const SCRIPT_CI_IMPACT_TABLE: Readonly<Record<string, CiJobImpact>> = {
  "scripts/backend/check_application_import_contracts.py": BACKEND_PYTHON_IMPACT,
  "scripts/backend/check_backend_dead_code.py": BACKEND_PYTHON_IMPACT,
  "scripts/backend/check_glossary_sync.py": BACKEND_PYTHON_IMPACT,
  "scripts/backend/check-store-domain-layout.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/backend/check_test_assertions.py": BACKEND_PYTHON_IMPACT,
  "scripts/backend/e2e-db.mts": E2E_SCRIPT_IMPACT,
  "scripts/backend/format-backend.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/backend/lint-backend.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/backend/run_backend_mutation.py": BACKEND_PYTHON_IMPACT,
  "scripts/backend/run-dev-backend.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/backend/start-e2e-backend.mts": E2E_SCRIPT_IMPACT,
  "scripts/biome.json": SCRIPTS_ONLY_IMPACT,
  "scripts/config/assertions.config.json": SHARED_CONFIG_IMPACT,
  "scripts/config/boundaries.config.json": SHARED_CONFIG_IMPACT,
  "scripts/config/dead-code.config.json": SHARED_CONFIG_IMPACT,
  "scripts/config/dependencies.config.json": SHARED_CONFIG_IMPACT,
  ".agents/skills/docs-maintenance/scripts/check-docs-okf.mts": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/docs-maintenance/scripts/check-docs.mts": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/docs-maintenance/scripts/check-reference-manifest.mts": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/docs-maintenance/scripts/check-usecase-e2e-coverage.mts": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/docs-maintenance/scripts/docs-okf.mts": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/docs-maintenance/scripts/generate-docs-index.mts": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/docs-maintenance/scripts/generate-okf-migration-progress.mts":
    SCRIPTS_ONLY_IMPACT,
  ".agents/skills/docs-maintenance/scripts/generate-usecase-catalog.mts": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/docs-maintenance/scripts/okf-config.mts": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/docs-maintenance/scripts/okf-frontmatter.mts": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/docs-maintenance/scripts/okf-index.mts": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/docs-maintenance/scripts/okf-validate.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/frontend/check-source-boundaries.mts": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/issue-refinement/scripts/check-readiness.mts": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/issue-router/scripts/resolve-routing.mjs": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/issue-router/scripts/review-evidence.mjs": SCRIPTS_ONLY_IMPACT,
  ".agents/skills/issue-router/scripts/review-rounds.mjs": SCRIPTS_ONLY_IMPACT,
  "scripts/frontend/generate-api-types.mts": API_TYPES_IMPACT,
  "scripts/shared/check-dependencies.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/shared/check-layers.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/shared/check-local-paths.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/shared/check-skills.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/shared/format-file.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/shared/install-git-hooks.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/shared/mask-code.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/shared/run-git-hook.mts": SCRIPTS_ONLY_IMPACT,
  "scripts/shared/select-ci-jobs.mts": ALL_JOBS_IMPACT,
  "scripts/shared/tool-runner.mts": TOOL_RUNNER_IMPACT,
  "scripts/tsconfig.json": SCRIPTS_ONLY_IMPACT,
};

/** パス表記を POSIX 形式に正規化する。 */
function normalizePath(filePath: string): string {
  return filePath.replace(/\\/g, "/").replace(/^\.\//, "");
}

/**
 * 変更パス 1 件の影響先ジョブを分類する。
 * 分類できないパスは null を返し、呼び出し元が全体実行へフォールバックする。
 */
function classifyChangedPath(filePath: string): CiJobImpact | null {
  const normalized = normalizePath(filePath);
  if (normalized.startsWith("scripts/")) {
    if (normalized.endsWith(".test.mts")) {
      return SCRIPTS_ONLY_IMPACT;
    }
    return SCRIPT_CI_IMPACT_TABLE[normalized] ?? null;
  }
  if (FULL_RUN_PATHS.has(normalized) || normalized.startsWith(".github/workflows/")) {
    return ALL_JOBS_IMPACT;
  }
  // scripts/config/*.json は先行する scripts/ 分岐の表引きで処理する（未登録は全体実行へフォールバック）。
  if (normalized.startsWith(".agents/project/config/") && normalized.endsWith(".json")) {
    return SHARED_CONFIG_IMPACT;
  }
  if (normalized.startsWith(".agents/skills/") && normalized.includes("/scripts/")) {
    if (normalized.endsWith(".test.mts") || normalized.endsWith(".test.mjs")) {
      return SCRIPTS_ONLY_IMPACT;
    }
    // 束の未知 Script は scripts/ 配下と同じく全体実行へフォールバックする。
    return SCRIPT_CI_IMPACT_TABLE[normalized] ?? null;
  }
  if (normalized.startsWith(".agents/")) {
    return NO_JOBS_IMPACT;
  }
  if (normalized.startsWith("backend/")) {
    return BACKEND_APP_IMPACT;
  }
  if (normalized.startsWith("frontend/")) {
    return FRONTEND_APP_IMPACT;
  }
  if (normalized.endsWith(".md")) {
    return NO_JOBS_IMPACT;
  }
  if (normalized === "compose.yaml") {
    return BACKEND_APP_IMPACT;
  }
  if (normalized === "ruff.toml") {
    return RUFF_IMPACT;
  }
  return null;
}

/** 安全側（全体実行）の結果を作成する。 */
function fullRunResult(reason: CiFallbackReason, detail: string): CiJobSelectionResult {
  const reasons: Record<CiJobKey, string> = {
    testScripts: "",
    testFrontend: "",
    testBackend: "",
    postgres: "",
    e2e: "",
    storybook: "",
  };
  for (const key of JOB_KEYS) {
    reasons[key] = `実行: ${reason} のため全体実行（${detail}）`;
  }
  return {
    runHeavy: true,
    runAllUnitTests: true,
    runTestScripts: true,
    runTestFrontend: true,
    runTestBackend: true,
    runPostgres: true,
    runE2e: true,
    runStorybook: true,
    fallbackReason: reason,
    reasons,
    summary: `${reason}: ${detail} のため全体実行を選択しました`,
  };
}

/** 変更ファイルとイベント種別から実行対象 CI ジョブを選択する。 */
export function selectCiJobs(input: CiJobSelectionInput): CiJobSelectionResult {
  if (input.eventName !== "pull_request") {
    return fullRunResult("non_pull_request", `event=${input.eventName}`);
  }
  if (input.changedFiles === null) {
    return fullRunResult("diff_failed", "git diff の取得に失敗しました");
  }
  const changedFiles = input.changedFiles
    .map((filePath) => normalizePath(filePath))
    .filter((filePath) => filePath.length > 0);
  if (changedFiles.length === 0) {
    return fullRunResult("empty_diff", "変更ファイルがありません");
  }

  const selected: Record<CiJobKey, boolean> = {
    testScripts: false,
    testFrontend: false,
    testBackend: false,
    postgres: false,
    e2e: false,
    storybook: false,
  };
  const contributors: Record<CiJobKey, string[]> = {
    testScripts: [],
    testFrontend: [],
    testBackend: [],
    postgres: [],
    e2e: [],
    storybook: [],
  };

  for (const filePath of changedFiles) {
    const impact = classifyChangedPath(filePath);
    if (impact === null) {
      return fullRunResult("unknown_path", `分類できないパス ${filePath}`);
    }
    for (const key of JOB_KEYS) {
      if (impact[key]) {
        selected[key] = true;
        contributors[key].push(filePath);
      }
    }
  }

  const changedFilesText = changedFiles.join(", ");
  const reasons: Record<CiJobKey, string> = {
    testScripts: "",
    testFrontend: "",
    testBackend: "",
    postgres: "",
    e2e: "",
    storybook: "",
  };
  for (const key of JOB_KEYS) {
    reasons[key] = selected[key]
      ? `実行: 影響する変更があります（${contributors[key].join(", ")}）`
      : `スキップ: 影響する変更がありません（変更ファイル: ${changedFilesText}）`;
  }

  return {
    runHeavy: JOB_KEYS.some((key) => selected[key]),
    runAllUnitTests: selected.testScripts && selected.testFrontend && selected.testBackend,
    runTestScripts: selected.testScripts,
    runTestFrontend: selected.testFrontend,
    runTestBackend: selected.testBackend,
    runPostgres: selected.postgres,
    runE2e: selected.e2e,
    runStorybook: selected.storybook,
    fallbackReason: null,
    reasons,
    summary: `pull_request の変更 ${changedFiles.length} ファイル（${changedFilesText}）に応じて CI ジョブを選択しました`,
  };
}

/**
 * PR の変更ファイル一覧を git diff から取得する。
 * 削除・改名時の旧パスも欠落しないよう --no-renames を使用し、
 * 取得に失敗した場合は null を返してフルフォールバックを促す。
 */
export function collectPrChangedFiles(options: { cwd: string; baseRef: string }): string[] | null {
  const baseRef = options.baseRef.trim();
  if (baseRef.length === 0) {
    return null;
  }
  const ref = baseRef.startsWith("origin/") ? baseRef : `origin/${baseRef}`;
  try {
    const output = execFileSync(
      "git",
      ["-C", options.cwd, "diff", "--no-renames", "--name-only", "-z", `${ref}...HEAD`],
      { encoding: "utf8" },
    );
    return output.split("\0").filter((filePath) => filePath.length > 0);
  } catch {
    return null;
  }
}

/** CLI 引数を解析する。 */
function parseCliArgs(argv: readonly string[]): { event: string; baseRef: string } {
  let event = process.env.GITHUB_EVENT_NAME ?? "pull_request";
  let baseRef = process.env.GITHUB_BASE_REF ?? "main";
  for (let index = 0; index < argv.length; index += 1) {
    const arg = argv[index];
    const next = argv[index + 1];
    if (arg === "--event" && next !== undefined) {
      event = next;
      index += 1;
    } else if (arg?.startsWith("--event=")) {
      event = arg.slice("--event=".length);
    } else if (arg === "--base-ref" && next !== undefined) {
      baseRef = next;
      index += 1;
    } else if (arg?.startsWith("--base-ref=")) {
      baseRef = arg.slice("--base-ref=".length);
    }
  }
  return { event, baseRef };
}

/** 結果を GITHUB_OUTPUT 用の key=value ペアに変換する。 */
function toGithubOutputs(result: CiJobSelectionResult): readonly (readonly [string, string])[] {
  return [
    ["run_heavy", String(result.runHeavy)],
    ["run_all_unit_tests", String(result.runAllUnitTests)],
    ["run_test_scripts", String(result.runTestScripts)],
    ["run_test_frontend", String(result.runTestFrontend)],
    ["run_test_backend", String(result.runTestBackend)],
    ["run_postgres", String(result.runPostgres)],
    ["run_e2e", String(result.runE2e)],
    ["run_storybook", String(result.runStorybook)],
    ["summary", result.summary.replace(/\s*\n\s*/g, " ")],
  ];
}

/** GITHUB_STEP_SUMMARY 用のジョブ別判定表を作成する。 */
function buildStepSummary(
  result: CiJobSelectionResult,
  changedFiles: readonly string[] | null,
): string[] {
  const ranFlags: Record<CiJobKey, boolean> = {
    testScripts: result.runTestScripts,
    testFrontend: result.runTestFrontend,
    testBackend: result.runTestBackend,
    postgres: result.runPostgres,
    e2e: result.runE2e,
    storybook: result.runStorybook,
  };
  const lines = [
    "### CI ジョブ選択結果",
    "",
    `summary: ${result.summary}`,
    "",
    "| ジョブ | 判定 | 理由 |",
    "| --- | --- | --- |",
  ];
  for (const key of JOB_KEYS) {
    lines.push(
      `| ${JOB_LABELS[key]} | ${ranFlags[key] ? "run" : "skip"} | ${result.reasons[key]} |`,
    );
  }
  lines.push("");
  lines.push(
    `変更ファイル: ${changedFiles === null ? "（取得できませんでした）" : changedFiles.join(", ")}`,
  );
  lines.push(`fallback_reason: ${result.fallbackReason ?? "なし"}`);
  return lines;
}

/** CLI 入口。判定不能時は全体実行を出力し、GITHUB_OUTPUT 追記失敗時は非ゼロ終了する。 */
function runCli(): void {
  let result: CiJobSelectionResult;
  let changedFiles: string[] | null = null;
  try {
    const { event, baseRef } = parseCliArgs(process.argv.slice(2));
    changedFiles =
      event === "pull_request" ? collectPrChangedFiles({ cwd: process.cwd(), baseRef }) : null;
    result = selectCiJobs({ eventName: event, changedFiles });
  } catch {
    result = selectCiJobs({ eventName: "pull_request", changedFiles: null });
  }

  const outputText = `${toGithubOutputs(result)
    .map(([key, value]) => `${key}=${value}`)
    .join("\n")}\n`;
  const summaryText = `${buildStepSummary(result, changedFiles).join("\n")}\n`;

  const githubOutput = process.env.GITHUB_OUTPUT;
  if (githubOutput) {
    appendFileSync(githubOutput, outputText, "utf8");
  }
  const stepSummary = process.env.GITHUB_STEP_SUMMARY;
  if (stepSummary) {
    try {
      appendFileSync(stepSummary, summaryText, "utf8");
    } catch {
      // 出力ファイルへの追記に失敗しても標準出力の要約で継続する。
    }
  }
  process.stdout.write(summaryText);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runCli();
}
