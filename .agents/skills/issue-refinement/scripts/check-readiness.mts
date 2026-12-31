import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

/** work_item.yml の正本定義に対応する 12 個の共通不変条件（INV）ID。 */
export const CANONICAL_INV_IDS = [
  "INV-E1",
  "INV-E2",
  "INV-E3",
  "INV-E4",
  "INV-E5",
  "INV-E6",
  "INV-T1",
  "INV-A1",
  "INV-C1",
  "INV-S1",
  "INV-D1",
  "INV-X1",
] as const;

export type CanonicalInvId = (typeof CANONICAL_INV_IDS)[number];

export type IssueType = "work_item" | "bug" | "maintenance" | "feature_request";

export type IssueScope = "implementation" | "parent";

export type ReadinessStatus = "pass" | "invalid" | "unknown";

export type DiagnosticSeverity = "invalid" | "unknown";

export interface ReadinessCommentInput {
  /** コメント本文。 */
  body: string;
  /** コメントの識別子や URL（診断の補助参照用・任意）。 */
  id?: string;
}

export interface ReadinessSplitDecisionInput {
  /** 分割判定の結果。 */
  decision?: "no-split" | "split-required" | "unknown" | null;
  /** 判定の根拠メモ（任意）。 */
  rationale?: string | null;
}

export interface ReadinessInput {
  /** Issue の型。 */
  issueType?: IssueType | string | null;
  /** 親 Issue か実装単位かの区分（要望段階は省略可）。 */
  scope?: IssueScope | string | null;
  /** Issue 本文（Markdown）。未取得は null / undefined。 */
  body?: string | null;
  /** ラベル一覧。未取得は null / undefined、取得済み 0 件は空配列。 */
  labels?: readonly string[] | null;
  /** コメント一覧。未取得は null / undefined、全件取得済み 0 件は空配列。 */
  comments?: readonly (string | ReadinessCommentInput)[] | null;
  /** コメントを全件取得済みか（false の場合は未取得扱い）。 */
  commentsComplete?: boolean;
  /** 分割判定の入力。 */
  splitDecision?: ReadinessSplitDecisionInput | "no-split" | "split-required" | "unknown" | null;
  /** 呼び出し経路の識別（通常経路と issue-router で判定結果を変えない）。 */
  entryPoint?: "standard" | "issue-router" | string;
}

export interface ReadinessDiagnostic {
  /** 機械判別用の理由コード。 */
  code: string;
  /** 明確な不備（invalid）か、証拠不足・解釈不能（unknown）か。 */
  severity: DiagnosticSeverity;
  /** 該当欄または入力名。 */
  field: string;
  /** 該当行番号（1 始まり）または対象 ID。 */
  location?: string | number;
  /** 検出内容の説明。 */
  message: string;
  /** 補うべき情報・次アクションの案内。 */
  hint: string;
}

export interface ReadinessSummary {
  issueType: IssueType | null;
  scope: IssueScope | null;
  definedAcIds: string[];
  complexityLabels: string[];
  invalidCount: number;
  unknownCount: number;
}

export interface ReadinessResult {
  status: ReadinessStatus;
  canProceedToHumanReview: boolean;
  summary: ReadinessSummary;
  diagnostics: ReadinessDiagnostic[];
  advisory: string;
}

/**
 * ready 遷移前の構造不整合・入力不足を読み取り専用で検査する。
 * Red フェーズの契約骨格（実装本体は Green 工程で実装する）。
 */
export function checkReadiness(_input: unknown): ReadinessResult {
  return {
    status: "unknown",
    canProceedToHumanReview: false,
    summary: {
      issueType: null,
      scope: null,
      definedAcIds: [],
      complexityLabels: [],
      invalidCount: 0,
      unknownCount: 1,
    },
    diagnostics: [
      {
        code: "not-implemented",
        severity: "unknown",
        field: "input",
        message: "未実装の契約骨格です。",
        hint: "Green 工程で実装します。",
      },
    ],
    advisory: "",
  };
}

function main(): void {
  const raw = readFileSync(0, "utf8");
  const parsed: unknown = JSON.parse(raw);
  console.log(JSON.stringify(checkReadiness(parsed), null, 2));
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  try {
    main();
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error);
    console.error(message);
    process.exitCode = 1;
  }
}
