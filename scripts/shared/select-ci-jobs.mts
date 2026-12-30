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

/** scripts/ 配下の非テストファイルと影響先ジョブの対応表（Green 工程で実装）。 */
export const SCRIPT_CI_IMPACT_TABLE: Readonly<Record<string, CiJobImpact>> = {};

/** 変更ファイルとイベント種別から実行対象 CI ジョブを選択する（Green 工程で実装）。 */
export function selectCiJobs(_input: CiJobSelectionInput): CiJobSelectionResult {
  return {
    runHeavy: true,
    runAllUnitTests: true,
    runTestScripts: true,
    runTestFrontend: true,
    runTestBackend: true,
    runPostgres: true,
    runE2e: true,
    runStorybook: true,
    fallbackReason: null,
    reasons: {
      testScripts: "",
      testFrontend: "",
      testBackend: "",
      postgres: "",
      e2e: "",
      storybook: "",
    },
    summary: "",
  };
}

/** PR の変更ファイル一覧を git diff から取得する（Green 工程で実装）。 */
export function collectPrChangedFiles(_options: { cwd: string; baseRef: string }): string[] | null {
  return null;
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  // CLI 入口の契約骨格（Green 工程で実装）。
  process.exit(0);
}
