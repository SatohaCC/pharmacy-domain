/**
 * Issue ラベルと ready 終了条件の機械検査（#630 AC-03）。
 *
 * ラベルは PR 差分に現れないため、issues イベントのワークフロー
 * （.github/workflows/issue-labels.yml）から実行する。
 * 定義の正本は dev-workflow Skill の「共通定義」とラベル運用節。
 */
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";

export interface IssueLabelInput {
  labels: readonly string[];
  body: string;
  /** Sub-issues が実在するなど、本文外の情報で親 Issue と判定された場合に true。 */
  isParent?: boolean;
  state?: string;
}

const COMPLEXITY_VALUES = new Set(["trivial", "low", "mid", "high"]);
const INV_IDS = [
  "INV-E1", "INV-E2", "INV-E3", "INV-E4", "INV-E5", "INV-E6",
  "INV-T1", "INV-A1", "INV-C1", "INV-S1", "INV-D1", "INV-X1",
] as const;

/** 見出し配下の本文行（次の見出しまで）を返す。見出しがなければ null。 */
function sectionLines(body: string, headingIncludes: string): string[] | null {
  const lines = body.replaceAll("\r\n", "\n").split("\n");
  const start = lines.findIndex((line) => {
    const match = /^#{1,6}\s+(.*)$/.exec(line);
    return match !== null && match[1]!.includes(headingIncludes);
  });
  if (start < 0) return null;
  const collected: string[] = [];
  for (const line of lines.slice(start + 1)) {
    if (/^#{1,6}\s+/.test(line)) break;
    collected.push(line);
  }
  return collected;
}

function sectionText(body: string, headingIncludes: string): string | null {
  const lines = sectionLines(body, headingIncludes);
  if (lines === null) return null;
  const text = lines.map((line) => line.trim()).filter(Boolean).join("\n");
  return text === "_No response_" ? "" : text;
}

/**
 * プレースホルダ（`...`・`…`・`<...>`・TODO 等）だけの記載か。
 * テンプレートの記入例をそのまま残した状態を「記載あり」と誤認しない（#638 レビュー）。
 */
function isPlaceholder(value: string): boolean {
  const stripped = value.trim().replace(/^[`「『\s]+|[`」』\s]+$/g, "");
  return (
    stripped === "" ||
    /^(?:TODO|TBD|未記入|未決|<.*>)$/i.test(stripped) ||
    /^[.…・\-—_~〜\s]+$/.test(stripped) ||
    /^(?:\.\.\.|…)+$/.test(stripped.replace(/[（）()[\]【】]/g, ""))
  );
}

/** `changed_files_estimate` のような項目に実質的な値が書かれているか。 */
function hasFieldValue(body: string, field: string): boolean {
  const match = new RegExp(`^[^\\n]*${field}[^\\n:：]*[:：][ \\t]*(.+)$`, "m").exec(body);
  if (!match) return false;
  return !isPlaceholder(match[1]!);
}

function isFeatureRequest(body: string): boolean {
  return body.includes("背景・業務課題") && body.includes("実現したいこと");
}

function declaresParent(body: string): boolean {
  return /^種別[:：][ \t]*親\s*Issue[ \t]*$/m.test(body);
}

function isParentIssue(input: IssueLabelInput): boolean {
  return input.isParent === true || declaresParent(input.body);
}

/** ラベル・本文の違反一覧を返す。違反がなければ空配列。 */
export function validateIssueLabels(input: IssueLabelInput): string[] {
  if (input.state === "closed") return [];
  const errors: string[] = [];
  const labels = new Set(input.labels);
  const complexity = input.labels.filter((label) => label.startsWith("complexity:"));
  const refining = labels.has("refining");
  const ready = labels.has("ready");

  if (refining && ready) {
    errors.push("refining と ready が同時についています。どちらか一方にしてください");
  }
  for (const label of complexity) {
    if (!COMPLEXITY_VALUES.has(label.slice("complexity:".length))) {
      errors.push(`${label} は既知の complexity ラベルではありません`);
    }
  }

  // 要望段階（feature_request）は精査状態・難易度を持たない。
  // 実装へ進む場合は作業タスクへ変換・起票する（変換漏れをここで止める）。
  if (isFeatureRequest(input.body) && !isParentIssue(input)) {
    if (refining || ready || complexity.length > 0) {
      errors.push(
        "要望段階の Issue に refining / ready / complexity:* は付けられません。" +
          "作業タスクテンプレートへ変換・起票してから精査してください",
      );
    }
    return errors;
  }

  // Sub-issues の実在だけで親とみなすと、ready・complexity 付きの実装 Issue が
  // ready 終了条件の検査を素通りする。本文に種別明記がない場合は親として扱わず、
  // 明記を促したうえで通常の実装 Issue として検査する（#638 レビュー）。
  const subIssuesOnlyParent =
    input.isParent === true &&
    !declaresParent(input.body) &&
    (ready || complexity.length > 0);
  if (subIssuesOnlyParent) {
    errors.push(
      "Sub-issues がある親 Issue は本文に「種別: 親Issue」を明記し、ready と complexity:* を外してください",
    );
  } else if (isParentIssue(input)) {
    if (complexity.length !== 0) {
      errors.push("親 Issue に complexity:* は付けられません（0件にしてください）");
    }
    if (ready) {
      errors.push("親 Issue に ready は付けられません（着手対象はサブ Issue です）");
    }
    return errors;
  }

  // 実装単位の Issue（精査状態または難易度が付いている、または実装系テンプレートの本文）。
  const implementationBody =
    /アクターと目的|概要・反例|目的・背景|保全条件/.test(input.body);
  if (!refining && !ready && complexity.length === 0 && !implementationBody) {
    return errors;
  }
  if (complexity.length !== 1) {
    errors.push(
      `実装 Issue の complexity:* はちょうど1件必要です（現在 ${complexity.length} 件）`,
    );
  }
  if (!refining && !ready) {
    errors.push("実装 Issue には refining か ready のどちらかが必要です");
  }
  if (!ready) return errors;

  // ready 終了条件の機械検査（文章だけのゲートにしない範囲）。
  const openQuestions = sectionText(input.body, "未決事項");
  // 先頭行だけ見ると「なし」の後ろに未決が残っていても通る。欄全体が「なし」のみを許す。
  const openQuestionsWhole = openQuestions
    ?.split("\n")
    .map((line) => line.replace(/^[-*]\s*/, "").trim())
    .filter(Boolean)
    .join("\n");
  if (openQuestionsWhole !== "なし" && openQuestionsWhole !== "なし。") {
    errors.push("ready には未決事項欄全体が「なし」であることが必要です");
  }
  if (!hasFieldValue(input.body, "changed_files_estimate")) {
    errors.push("ready には changed_files_estimate の記載が必要です");
  }
  if (!hasFieldValue(input.body, "complexity_rationale")) {
    errors.push("ready には complexity_rationale（難易度根拠）の記載が必要です");
  }
  if (!/^\s*(?:[-*]|\d+\.)\s+(?:\[[ xX]\]\s+)?(?:\*\*)?AC-\d{2,}\b/m.test(input.body)) {
    errors.push("ready には AC-01 形式の受入条件が必要です");
  }
  const scope = ["範囲外", "保全する範囲", "変えないもの"]
    .map((heading) => sectionText(input.body, heading))
    .find((text) => text !== null && text !== "" && !isPlaceholder(text.replace(/^[-*]\s*/, "")));
  const inlineScope = /^.*範囲外[:：][ \t]*(.+)$/m.exec(input.body)?.[1];
  if (scope === undefined && (inlineScope === undefined || isPlaceholder(inlineScope))) {
    errors.push("ready には範囲外（または保全する範囲）の明記が必要です");
  }
  if (input.body.includes("INV 発動判定（記入欄）")) {
    for (const inv of INV_IDS) {
      const judgment = new RegExp(`^[^\\n]*${inv}[:：][ \\t]*(.+)$`, "m").exec(input.body)?.[1];
      if (judgment === undefined || isPlaceholder(judgment)) {
        errors.push(`ready には ${inv} の発動判定（発動 AC または対象外理由）が必要です`);
      }
    }
  } else if (
    !/INV-T1[^\n]*(?:発動|対象外|免除)/.test(input.body) &&
    !/(?:発動|対象外|免除)/.test(sectionText(input.body, "INV-T1") ?? "")
  ) {
    errors.push("ready には INV-T1 の発動判定（発動 AC または免除理由）が必要です");
  }
  return errors;
}

interface IssueEvent {
  issue?: {
    number: number;
    body: string | null;
    state: string;
    labels: { name: string }[];
    pull_request?: unknown;
  };
  repository?: { full_name: string };
}

/** Sub-issues の実在で親 Issue かを判定する。判定できない場合は失敗させる。 */
function hasSubIssues(repository: string, issueNumber: number): boolean {
  const output = execFileSync(
    "gh",
    ["api", `repos/${repository}/issues/${issueNumber}/sub_issues`, "--jq", "length"],
    { encoding: "utf8" },
  );
  return Number(output.trim()) > 0;
}

function checkCi(): void {
  const eventPath = process.env.GITHUB_EVENT_PATH;
  if (!eventPath) throw new Error("GITHUB_EVENT_PATH がありません");
  const event = JSON.parse(readFileSync(eventPath, "utf8")) as IssueEvent;
  const issue = event.issue;
  if (!issue || issue.pull_request) return;
  const repository = event.repository?.full_name ?? process.env.GITHUB_REPOSITORY ?? "";
  const isParent = repository ? hasSubIssues(repository, issue.number) : false;
  const errors = validateIssueLabels({
    labels: issue.labels.map((label) => label.name),
    body: issue.body ?? "",
    isParent,
    state: issue.state,
  });
  if (errors.length > 0) {
    console.error(errors.map((error) => `#${issue.number}: ${error}`).join("\n"));
    process.exitCode = 1;
  }
}

if (import.meta.main) {
  try {
    if (process.argv[2] !== "ci") {
      throw new Error("使い方: node scripts/check-issue-labels.mts ci");
    }
    checkCi();
  } catch (error) {
    console.error(`[ラベル検査] ${error instanceof Error ? error.message : String(error)}`);
    process.exitCode = 1;
  }
}
