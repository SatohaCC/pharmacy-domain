/**
 * 文書整合検査 7 項目を単一プロセス（用語集検査のみ Python 直接起動）で一括実行する。
 * 個別の check:* スクリプトは単独実行用にそのまま維持する。
 */
import { existsSync, readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import {
  type CommandResult,
  resolvePythonExe,
  runCaptured,
} from "../../../../scripts/shared/tool-runner.mts";
import { checkReferenceManifest } from "./check-reference-manifest.mts";
import { checkUsecaseE2eCoverage } from "./check-usecase-e2e-coverage.mts";
import {
  checkDocsOkf,
  findStaleIndexes,
  loadOkfConfig,
  type OkfConfig,
  parseOkfCliArgs,
} from "./docs-okf.mts";
import { checkOkfMigrationProgress } from "./generate-okf-migration-progress.mts";
import { renderUsecaseCatalog } from "./generate-usecase-catalog.mts";

export interface DocsCheckStepResult {
  id: string;
  label: string;
  problems: string[];
}

export type GlossaryCheckRunner = (root: string) => CommandResult;

function defaultGlossaryRunner(root: string): CommandResult {
  const python = resolvePythonExe(root);
  if (!python) {
    return {
      status: 1,
      output: "backend/.venv の Python が見つかりません。pnpm install を実行してください。",
    };
  }
  return runCaptured(
    python,
    ["-B", "-X", "utf8", "../.agents/skills/domain-glossary-sync/scripts/check-glossary-sync.py"],
    path.join(root, "backend"),
  );
}

function collectStepProblems(run: () => string[]): string[] {
  try {
    return run();
  } catch (error) {
    return [error instanceof Error ? error.message : String(error)];
  }
}

function checkUsecaseCatalog(root: string, config: OkfConfig): string[] {
  const output = renderUsecaseCatalog(root, config);
  const catalog = config.usecaseCatalogPath;
  const target = path.join(root, catalog);
  if (!existsSync(target) || readFileSync(target, "utf8").replaceAll("\r\n", "\n") !== output) {
    return [`${catalog} が入力源と一致しません。pnpm gen:usecase-catalog を実行してください。`];
  }
  return [];
}

/** 7 つの文書整合検査を順に実行し、ステップごとの結果一覧を返す。 */
export function runDocsChecks({
  root,
  config,
  configPath,
  runGlossary = defaultGlossaryRunner,
}: {
  root: string;
  config?: OkfConfig;
  configPath?: string;
  runGlossary?: GlossaryCheckRunner;
}): DocsCheckStepResult[] {
  const cfg = config ?? loadOkfConfig(root, configPath);
  const glossaryProblems = collectStepProblems(() => {
    const glossaryResult = runGlossary(root);
    return glossaryResult.status === 0
      ? []
      : [glossaryResult.output.trim() || "用語集同期検査が失敗しました。"];
  });

  return [
    {
      id: "docs-okf",
      label: "OKF 文書検査",
      problems: collectStepProblems(() => checkDocsOkf({ root, config: cfg })),
    },
    {
      id: "docs-glossary",
      label: "用語集同期検査",
      problems: glossaryProblems,
    },
    {
      id: "docs-index",
      label: "索引鮮度検査",
      problems: collectStepProblems(() => findStaleIndexes(root, cfg)),
    },
    {
      id: "usecase-e2e",
      label: "ユースケース E2E 対応検査",
      problems: collectStepProblems(() => checkUsecaseE2eCoverage({ root, config: cfg })),
    },
    {
      id: "usecase-catalog",
      label: "ユースケース一覧鮮度検査",
      problems: collectStepProblems(() => checkUsecaseCatalog(root, cfg)),
    },
    {
      id: "okf-migration-progress",
      label: "OKF 移行進捗鮮度検査",
      problems: collectStepProblems(() => checkOkfMigrationProgress(root, cfg)),
    },
    {
      id: "reference-manifest",
      label: "根拠資料マニフェスト検査",
      problems: collectStepProblems(() => checkReferenceManifest(root, cfg)),
    },
  ];
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  const args = process.argv.slice(2);
  const fallbackRoot = path.resolve(import.meta.dirname, "../../../../");
  let results: DocsCheckStepResult[];
  try {
    const { root, configPath } = parseOkfCliArgs(args, { fallbackRoot, allowedFlags: [] });
    results = runDocsChecks({ root, configPath });
  } catch (error) {
    console.error(error instanceof Error ? error.message : String(error));
    process.exit(1);
    throw error;
  }

  let failed = false;
  for (const result of results) {
    if (result.problems.length > 0) {
      failed = true;
      console.error(`[check:docs] ${result.label} (${result.id}): 失敗`);
      for (const problem of result.problems) {
        console.error(problem);
      }
    }
  }
  if (failed) {
    process.exitCode = 1;
  } else {
    console.log("文書整合検査（7 項目）に問題はありませんでした。");
  }
}
