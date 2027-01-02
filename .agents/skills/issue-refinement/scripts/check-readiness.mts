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

interface NumberedLine {
  lineNumber: number;
  text: string;
}

interface ParsedSection {
  key: SectionKey | "other";
  rawTitle: string;
  level: number;
  lineNumber: number;
  lines: NumberedLine[];
}

type SectionKey =
  | "actor_purpose"
  | "bug_summary"
  | "violated_promise"
  | "preconditions"
  | "basic_flow"
  | "exceptions"
  | "usecase_combined"
  | "scope_change"
  | "acceptance_criteria"
  | "inv_t1_exemption"
  | "inv_assessment"
  | "open_questions"
  | "out_of_scope"
  | "technical_scope"
  | "references"
  | "proposal"
  | "split_decision";

interface AcDefinition {
  key: string;
  displayId: string;
  lineNumber: number;
  hasValidDescription: boolean;
}

interface AcReference {
  key: string;
  displayId: string;
  lineNumber: number;
  field: string;
}

const VALID_ISSUE_TYPES = new Set<IssueType>([
  "work_item",
  "bug",
  "maintenance",
  "feature_request",
]);

const VALID_SCOPES = new Set<IssueScope>(["implementation", "parent"]);

const VALID_COMPLEXITY_LABELS = new Set<string>([
  "complexity:trivial",
  "complexity:low",
  "complexity:mid",
  "complexity:high",
]);

const ADVISORY_TEXT =
  "機械検査は構造上の不備・入力不足のみを検出します。pass であっても要求・分割の妥当性承認や着手許可を自動決定しないため、担当者が内容を確認して判断してください。";

const PENDING_PATTERN =
  /精査で(?:判定|決め)|後で(?:判定|決め)|未判定|未決|要確認|検討中|\bTBD\b|\bTODO\b/i;

/** INV 個別エントリ用の判定待ちパターン（ステータス冒頭または明示的な先送り定型表現に限定）。 */
const INV_ENTRY_PENDING_PATTERN =
  /^(?:精査で(?:判定|決め)|後で(?:判定|決め)|未判定|未決|未定|要確認|要検討|検討中|保留|\bTBD\b|\bTODO\b)|精査で(?:判定|決め)|後で(?:判定|決め)|未判定|\bTBD\b|\bTODO\b/i;

/** 重複見出しを人照合（unknown）へ倒す対象となる主要セクション種別。 */
const UNIQUE_SECTION_KEYS: ReadonlyArray<{ key: SectionKey; label: string }> = [
  { key: "acceptance_criteria", label: "受入条件（AC）" },
  { key: "inv_assessment", label: "INV 発動判定" },
  { key: "open_questions", label: "未決事項" },
  { key: "out_of_scope", label: "範囲外" },
  { key: "scope_change", label: "変えるもの／変えないもの" },
  { key: "violated_promise", label: "違反している既存の約束" },
  { key: "bug_summary", label: "概要・反例" },
  { key: "inv_t1_exemption", label: "反証テスト（INV-T1）免除理由" },
  { key: "split_decision", label: "分割判定" },
];

/** テンプレートの未記入プレースホルダ・空値（括弧包み・自由形式プレースホルダ含む）かを判定する。 */
function isPlaceholderText(value: string): boolean {
  let cleaned = stripInlineDecoration(value)
    .replace(/^[\s:：\-—・|]+/u, "")
    .replace(/[\s。.・\-—|]+$/gu, "")
    .trim();

  // 外側を括弧（（）/ () / 【】 / [] / 「」 / <>）で包んだプレースホルダを剥がす（例: （...）、（未定）、[TBD]）。
  while (cleaned.length > 0) {
    const wrapped =
      /^(?:（([^（）]*)）|\(([^()]*)\)|【([^【】]*)】|\[([^[\]]*)\]|「([^「」]*)」|<([^<>]*)>)$/.exec(
        cleaned,
      );
    if (!wrapped) {
      break;
    }
    cleaned = (
      wrapped[1] ??
      wrapped[2] ??
      wrapped[3] ??
      wrapped[4] ??
      wrapped[5] ??
      wrapped[6] ??
      ""
    )
      .replace(/^[\s:：\-—・|]+/u, "")
      .replace(/[\s。.・\-—|]+$/gu, "")
      .trim();
  }

  return (
    cleaned.length === 0 ||
    /^(?:\.{2,}|…+|_?No response_?|未定(?:です)?|未記入(?:です)?|未決(?:です)?|未記載(?:です)?|未添付(?:です)?|未作成(?:です)?|未実施(?:です)?|作成予定(?:です)?|実施予定(?:です)?|(?:あとで|後で)(?:書く|書きます|記入|記載|追記|埋める|決める|作成)|TBD|TODO|FIXME|XXX+|TBA|WIP|なし|無し|-|N\/A)$/i.test(
      cleaned,
    )
  );
}

/** テンプレートの説明見出し（正本定義など記入欄ではない見出し）かを判定する。 */
function isIgnoredTemplateHeading(rawTitle: string): boolean {
  const title = normalizeHeadingTitle(rawTitle);
  return /（正本定義）|\(正本定義\)/.test(title) || /起票と精査/.test(title);
}

function normalizeNewlines(text: string): string {
  return text.replaceAll("\r\n", "\n").replaceAll("\r", "\n");
}

/**
 * フェンスコードブロックと HTML コメントを、行番号を保ったまま空白化して返す。
 * コメントやコード例の中の AC / INV ID を実データとして誤検出しないための前処理。
 */
function maskNonContentLines(rawText: string): NumberedLine[] {
  const normalized = normalizeNewlines(rawText);
  // HTML コメントを行数を維持したまま空白に置換する。
  const withoutComments = normalized.replace(/<!--[\s\S]*?-->/g, (matched) =>
    matched.replace(/[^\n]/g, " "),
  );

  let fenceChar = "";
  let fenceLength = 0;
  return withoutComments.split("\n").map((line, index) => {
    const marker = /^\s{0,3}(`{3,}|~{3,})/.exec(line)?.[1];
    if (marker) {
      if (fenceChar === "") {
        fenceChar = marker[0] ?? "`";
        fenceLength = marker.length;
        return { lineNumber: index + 1, text: "" };
      }
      if (marker[0] === fenceChar && marker.length >= fenceLength) {
        fenceChar = "";
        fenceLength = 0;
      }
      return { lineNumber: index + 1, text: "" };
    }
    return {
      lineNumber: index + 1,
      text: fenceChar === "" ? line : "",
    };
  });
}

/** 見出しの装飾・記号・先頭連番を取り除き、正規化した見出し文字列を返す。 */
function normalizeHeadingTitle(raw: string): string {
  return raw
    .replace(/[ \t]+#+[ \t]*$/, "")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/[*_`~]/g, "")
    .replace(/^[\s【】［］[\]「」『』()（）・:：\-—]+/u, "")
    .replace(/^[^\p{L}\p{N}]+/gu, "")
    .replace(/^\d+(?:\.\d+)*\s*[.)．、・:：\s]\s*/u, "")
    .replace(/[【】［］[\]]/gu, "")
    .replace(/\s+/g, " ")
    .trim();
}

/** 正規化見出しを既知のセクション種別へ対応付ける。 */
function classifyHeading(rawTitle: string): SectionKey | "other" {
  const title = normalizeHeadingTitle(rawTitle);
  if (!title) {
    return "other";
  }
  // テンプレートの説明見出し（正本定義）は記入欄として扱わない。
  if (/（正本定義）|\(正本定義\)/.test(title) || /起票と精査/.test(title)) {
    return "other";
  }
  if (
    /^(?:反証テスト(?:[（(]INV-T1[）)])?\s*免除理由|INV-T1\s*免除理由|免除理由|免除根拠)/i.test(
      title,
    )
  ) {
    return "inv_t1_exemption";
  }
  if (/^(?:関連\s*)?INV\s*(?:（[^）]*）|\([^)]*\))?\s*発動判定/i.test(title)) {
    return "inv_assessment";
  }
  if (
    /^(?:受入条件|回帰\s*AC|保全条件(?:[・/]?受入条件|[・/]?AC)?|AC(?:\s|[（(]|$))/i.test(title)
  ) {
    return "acceptance_criteria";
  }
  if (/^(?:違反している既存の約束|違反した約束|違反している約束)/.test(title)) {
    return "violated_promise";
  }
  if (/^(?:概要[・/]?反例|不具合の概要|反例)/.test(title)) {
    return "bug_summary";
  }
  if (/^(?:変えるもの[／/・]?変えないもの|変更範囲)/.test(title)) {
    return "scope_change";
  }
  if (/^(?:未決事項|未決(?:\s|[（(]|$))/.test(title)) {
    return "open_questions";
  }
  if (/^(?:範囲外|対象外|対象範囲[・/]?業務制約)/.test(title)) {
    return "out_of_scope";
  }
  if (/^(?:基本の流れ|基本フロー)/.test(title)) {
    return "basic_flow";
  }
  if (/^(?:例外[・/]?禁止|例外(?:\s|[（(]|$)|禁止事項)/.test(title)) {
    return "exceptions";
  }
  if (/^前提条件/.test(title)) {
    return "preconditions";
  }
  if (/^ユースケース/.test(title)) {
    return "usecase_combined";
  }
  if (/^実現したいこと/.test(title)) {
    return "proposal";
  }
  if (
    /^(?:アクターと目的|目的[・/]?背景|目的(?:\s|[（(]|$)|背景[・/]?業務課題|背景(?:\s|[（(]|$))/.test(
      title,
    )
  ) {
    return "actor_purpose";
  }
  if (/^(?:分割判定|分割要否|分割チェック)/.test(title)) {
    return "split_decision";
  }
  if (/^(?:技術方針|技術メモ|技術(?:\s|[（(]|$))/.test(title)) {
    return "technical_scope";
  }
  if (/^(?:親\s*Issue|参照先|関連\s*Issue|根拠[・/]?参照先)/i.test(title)) {
    return "references";
  }
  return "other";
}

/** Markdown 本文を見出しレベル付きでセクション配列へ分割する。
 * 親セクション配下の未分類子見出し（例: 受入条件配下の `#### 基本`、未決事項配下の `#### 補足`）は親セクションへ継承し、
 * 「（正本定義）」見出し配下は記入欄へ継承しない。
 */
function parseSections(lines: readonly NumberedLine[]): ParsedSection[] {
  const sections: ParsedSection[] = [];
  const stack: Array<{ section: ParsedSection | null; level: number; ignored: boolean }> = [];
  let current: ParsedSection | null = null;

  for (const line of lines) {
    const headingMatch = /^\s{0,3}(#{1,6})[ \t]+(.+?)[ \t]*$/.exec(line.text);
    if (headingMatch) {
      const level = (headingMatch[1] ?? "#").length;
      const rawTitle = (headingMatch[2] ?? "").replace(/[ \t]+#+[ \t]*$/, "").trim();

      while (stack.length > 0 && (stack[stack.length - 1]?.level ?? 0) >= level) {
        stack.pop();
      }

      const parentFrame = stack[stack.length - 1];
      if (parentFrame?.ignored || isIgnoredTemplateHeading(rawTitle)) {
        stack.push({ section: null, level, ignored: true });
        current = null;
        continue;
      }

      const classified = classifyHeading(rawTitle);
      const parentSection = parentFrame?.section ?? null;

      // 受入条件配下の「#### 例外」等の子見出しも親セクションへ継承する（禁止事項・基本の流れは除く）。
      const isAcSubgroupHeading =
        parentSection?.key === "acceptance_criteria" &&
        classified === "exceptions" &&
        !/禁止/.test(normalizeHeadingTitle(rawTitle));

      if (
        (classified === "other" || isAcSubgroupHeading) &&
        parentSection &&
        parentSection.key !== "other"
      ) {
        stack.push({ section: parentSection, level, ignored: false });
        current = parentSection;
        continue;
      }

      const nextSection: ParsedSection = {
        key: classified,
        rawTitle,
        level,
        lineNumber: line.lineNumber,
        lines: [],
      };
      sections.push(nextSection);
      stack.push({ section: nextSection, level, ignored: false });
      current = nextSection;
      continue;
    }
    if (current) {
      current.lines.push(line);
    }
  }
  return sections;
}

function getSectionsByKey(sections: readonly ParsedSection[], key: SectionKey): ParsedSection[] {
  return sections.filter((section) => section.key === key);
}

/** GitHub Issue Forms の未記入プレースホルダ（`_No response_`）か判定する。 */
function isEmptyOrNoResponse(text: string): boolean {
  const trimmed = text.trim();
  return trimmed.length === 0 || /^_?No response_?$/i.test(trimmed);
}

function nonEmptyContentLines(sections: readonly ParsedSection[]): NumberedLine[] {
  const result: NumberedLine[] = [];
  for (const section of sections) {
    for (const line of section.lines) {
      if (!isEmptyOrNoResponse(line.text)) {
        result.push(line);
      }
    }
  }
  return result;
}

function isTableSeparatorLine(trimmed: string): boolean {
  return /^\|?[\s:-]+(?:\|[\s:-]+)+\|?$/.test(trimmed);
}

/** 箇条書き行（`- ...` 等）内の ` | ` を表行と誤認しない Markdown 表行判定。 */
function isMarkdownTableRow(trimmed: string): boolean {
  if (/^(?:[-*+]|\d+[.)])\s+/.test(trimmed)) {
    return false;
  }
  return trimmed.startsWith("|") || /\s\|\s/.test(trimmed);
}

function splitTableCells(trimmed: string): string[] {
  const stripped = trimmed.replace(/^\|/, "").replace(/\|$/, "");
  return stripped.split("|").map((cell) => cell.trim());
}

function stripInlineDecoration(text: string): string {
  return text
    .replace(/\*\*|__|~~|`/g, "")
    .replace(/(^|\s)\*(?=\S)|(?<=\S)\*(?=\s|$)/g, "$1")
    .trim();
}

/** AC 番号を比較用キー（数値正規化）へ変換する。例: AC-01 -> 1, AC-1a -> 1A */
function normalizeAcKey(rawNumber: string): string {
  const match = /^0*(\d+)([A-Za-z]?)$/.exec(rawNumber);
  if (!match) {
    return rawNumber.toUpperCase();
  }
  const num = Number.parseInt(match[1] ?? "0", 10);
  const suffix = (match[2] ?? "").toUpperCase();
  return `${num}${suffix}`;
}

function formatAcDisplayId(rawNumber: string): string {
  const match = /^(\d+)([A-Za-z]?)$/.exec(rawNumber);
  if (!match) {
    return `AC-${rawNumber}`;
  }
  const digits = match[1] ?? "";
  const suffix = (match[2] ?? "").toUpperCase();
  const padded = digits.length === 1 ? `0${digits}` : digits;
  return `AC-${padded}${suffix}`;
}

/** AC ID の直後から先頭タグ括弧（（対応: ...）: 等）を除いた本文文字列を取り出す。 */
function extractInlineAcDescription(afterId: string): string {
  const trimmed = afterId.trim();
  const colonTag = /^(?:（[^）]*）|\([^)]*\))\s*[:：]\s*(.*)$/.exec(trimmed);
  if (colonTag) {
    return (colonTag[1] ?? "").trim();
  }
  if (/^(?:（(?:対応|反例|同種)[^）]*）|\((?:対応|反例|同種)[^)]*\))$/.test(trimmed)) {
    return "";
  }
  return trimmed.replace(/^[:：\-—・]+\s*/, "").trim();
}

/**
 * 受入条件セクションから AC 定義を抽出する。
 * 本文中の他 AC 参照（例: AC-02 の説明内にある AC-01）は定義と区別し、行頭または表の先頭セルのみを定義とする。
 * 継続行・子箇条書きを含めた本文が空またはプレースホルダ（... / … / _No response_）かも判定する。
 */
function extractAcDefinitions(acSections: readonly ParsedSection[]): {
  definitions: AcDefinition[];
  definitionBodyTexts: Array<{ lineNumber: number; text: string }>;
} {
  const definitions: AcDefinition[] = [];
  const definitionBodyTexts: Array<{ lineNumber: number; text: string }> = [];

  for (const section of acSections) {
    let activeDef: {
      def: AcDefinition;
      indent: number;
      isListItem: boolean;
      sawBlankSinceDef: boolean;
    } | null = null;

    for (const line of section.lines) {
      const trimmed = line.text.trim();
      if (trimmed.length === 0) {
        if (activeDef) {
          activeDef.sawBlankSinceDef = true;
        }
        continue;
      }
      if (isEmptyOrNoResponse(trimmed) || isTableSeparatorLine(trimmed)) {
        continue;
      }

      // Markdown 表形式: 先頭セルに AC-xx がある行を定義として扱う。
      if (isMarkdownTableRow(trimmed)) {
        activeDef = null;
        const cells = splitTableCells(trimmed);
        const firstCell = stripInlineDecoration(cells[0] ?? "");
        const cellMatch = /^(?:\[)?AC-(\d+[A-Za-z]?)(?:\])?(?:\s|[（(:：]|$)/i.exec(firstCell);
        if (cellMatch?.[1]) {
          const restCellsText = cells.slice(1).join(" ");
          definitions.push({
            key: normalizeAcKey(cellMatch[1]),
            displayId: formatAcDisplayId(cellMatch[1]),
            lineNumber: line.lineNumber,
            hasValidDescription: !isPlaceholderText(restCellsText),
          });
          definitionBodyTexts.push({
            lineNumber: line.lineNumber,
            text: restCellsText,
          });
        }
        continue;
      }

      const indent = /^(\s*)/.exec(line.text)?.[1]?.length ?? 0;
      const listMatch = /^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?(.*)$/.exec(line.text);
      const candidateRaw = listMatch ? (listMatch[1] ?? "") : trimmed;
      const cleaned = stripInlineDecoration(candidateRaw);
      const idMatch = /^(?:\[)?AC-(\d+[A-Za-z]?)(?:\])?(?:\s|[（(:：、。]|$)/i.exec(cleaned);
      if (idMatch?.[1]) {
        const afterId = cleaned.slice(
          idMatch[0].length - (idMatch[0].endsWith("（") || idMatch[0].endsWith("(") ? 1 : 0),
        );
        const inlineDesc = extractInlineAcDescription(afterId);
        const def: AcDefinition = {
          key: normalizeAcKey(idMatch[1]),
          displayId: formatAcDisplayId(idMatch[1]),
          lineNumber: line.lineNumber,
          hasValidDescription: !isPlaceholderText(inlineDesc),
        };
        definitions.push(def);
        definitionBodyTexts.push({
          lineNumber: line.lineNumber,
          text: cleaned.slice(idMatch[0].length),
        });
        activeDef = {
          def,
          indent,
          isListItem: Boolean(listMatch),
          sawBlankSinceDef: false,
        };
      } else {
        // 複数行 AC の継続行・子箇条書きを直前 AC の本文およびローカル AC 参照検査へ含める。
        if (activeDef) {
          const isIndentedContinuation = indent > activeDef.indent;
          const isLazyContinuation = !activeDef.sawBlankSinceDef && !listMatch;
          if (isIndentedContinuation || isLazyContinuation) {
            const continuationText = listMatch ? (listMatch[1] ?? "") : trimmed;
            if (!isPlaceholderText(continuationText)) {
              activeDef.def.hasValidDescription = true;
            }
          } else {
            activeDef = null;
          }
        }
        definitionBodyTexts.push({
          lineNumber: line.lineNumber,
          text: trimmed,
        });
      }
    }
  }

  return { definitions, definitionBodyTexts };
}

/**
 * テキストから同一 Issue 内の AC 参照を抽出する。
 * 親 Issue / 別 Issue への参照、外部リンク、例示（例: AC-99）、欠番注記は除外する。
 */
function extractLocalAcReferences(text: string, lineNumber: number, field: string): AcReference[] {
  // 先にリンク URL を除去し、装飾（バッククォート・太字）を剥がしてから除外ルールを適用する。
  let cleaned = text
    .replace(/\[([^\]]*(?:親|#[0-9]+)[^\]]*)\]\([^)]*\)/g, "親Issue ")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1");

  cleaned = stripInlineDecoration(cleaned)
    // 例示括弧（例: `AC-99`）を除外
    .replace(/[（(]\s*(?:例|e\.g\.)\s*[:：][^）)]*[）)]/gi, " ")
    // 「AC-02 は意図的に欠番」等の欠番・廃止注記を除外
    .replace(
      /(?<![A-Za-z0-9_-])AC-\d+[A-Za-z]?\s*は(?:意図的に)?(?:欠番|削除|廃止|統合|移動)/gi,
      " ",
    )
    // 親 Issue・別 Issue・#番号 に続く AC 参照を除外
    .replace(
      /(?:親(?:\s*Issue)?(?:\s*#\d+)?|別\s*Issue|他\s*Issue|既存(?:\s*Issue)?|#\d+)\s*(?:の\s*)?(?:AC-\d+[A-Za-z]?(?:\s*(?:[〜~～・/／]|[,、]\s*)(?:AC-)?\d+[A-Za-z]?)*)/gi,
      " ",
    );

  const refs: AcReference[] = [];
  // 明示的な AC-xx に加え、範囲（〜/~/～）・中黒（・）・スラッシュ（/／）や区切りで続く省略番号のみを抽出する。
  // 「AC-01、403/404を返す」「AC-01、3回上限」「AC-01、100ms以内」の一般数値は誤抽出しない。
  const pattern =
    /(?<![A-Za-z0-9_-])AC-(\d+[A-Za-z]?)(?![A-Za-z0-9])((?:\s*(?:(?:[〜~～・/／]|[,、]\s*)AC-\d+[A-Za-z]?(?![A-Za-z0-9])|[〜~～・/／]\s*\d+[A-Za-z]?(?![A-Za-z0-9%回件個秒分時間日月年円])|[,、]\s*\d{1,2}[A-Za-z]?(?=$|[\s）),、。・〜~～])))*)/gi;
  for (const match of cleaned.matchAll(pattern)) {
    const first = match[1];
    if (first) {
      refs.push({
        key: normalizeAcKey(first),
        displayId: formatAcDisplayId(first),
        lineNumber,
        field,
      });
    }
    const tail = match[2] ?? "";
    if (tail) {
      for (const extra of tail.matchAll(/(?:[〜~～・/／,、])\s*(?:AC-)?(\d+[A-Za-z]?)/gi)) {
        const num = extra[1];
        if (num) {
          refs.push({
            key: normalizeAcKey(num),
            displayId: formatAcDisplayId(num),
            lineNumber,
            field,
          });
        }
      }
    }
  }
  return refs;
}

/** 未決事項セクションが「未決ゼロ（なし）」であるかを判定する。 */
function checkOpenQuestions(
  openSections: readonly ParsedSection[],
  diagnostics: ReadinessDiagnostic[],
): void {
  const lines = nonEmptyContentLines(openSections);
  if (openSections.length === 0 || lines.length === 0) {
    diagnostics.push({
      code: "open-questions-missing",
      severity: "invalid",
      field: "未決事項",
      message: "未決事項欄が空または欠落しています。",
      hint: "振る舞いに影響する未決をすべて解消したうえで、未決事項欄に「なし」と明記してください。",
    });
    return;
  }

  const clearLinePattern =
    /^(?:[-*+]\s+)?(?:なし|無し|特になし|特にありません|ありません|0件|ゼロ|すべて解消済み|全て解消済み|解消済み|none|(?:未決(?:事項)?|確認事項|懸案|検討事項|検討中の(?:もの|事項|項目)|要確認(?:事項|のもの)?)(?:は|も)?(?:特になし|なし|無し|ない|ありません|0件|ゼロ|すべて解消済み|全て解消済み|解消済み|解消した|解消しました|残っていない|残っていません))(?:[。.\s]|（[^）]*）|\([^)]*\))*$/i;

  const resolvedNotePattern =
    /(?:未決(?:事項)?|要確認(?:事項|のもの)?|検討中(?:のもの|の事項|の項目)?|検討事項|残件)(?:は|も)?(?:すべて|全て)?(?:解消済み|解消した|解消しました|特になし|なし|無し|ない|ありません|0件|ゼロ|残っていない|残っていません)/g;

  const hasUnresolvedNoteInParentheses = (text: string): boolean => {
    for (const match of text.matchAll(/(?:（([^）]*)）|\(([^)]*)\))/g)) {
      const inner = (match[1] ?? match[2] ?? "").replace(resolvedNotePattern, " ");
      if (PENDING_PATTERN.test(inner) || /(?:残件あり|未定)/i.test(inner)) {
        return true;
      }
    }
    return false;
  };

  const unresolvedLines: NumberedLine[] = [];
  let sawClearLine = false;
  for (const line of lines) {
    const trimmed = stripInlineDecoration(line.text);
    if (!trimmed) {
      continue;
    }
    // 「なし」「未決はない」等の解消表明を許容しつつ、括弧内に未解消の残件・要確認・未決・未定がある場合は弾く。
    if (clearLinePattern.test(trimmed) && !hasUnresolvedNoteInParentheses(trimmed)) {
      sawClearLine = true;
    } else {
      unresolvedLines.push(line);
    }
  }

  if (!sawClearLine || unresolvedLines.length > 0) {
    const first = unresolvedLines[0] ?? lines[0];
    diagnostics.push({
      code: "open-questions-remaining",
      severity: "invalid",
      field: "未決事項",
      location: first?.lineNumber,
      message: "未決事項が残っているため ready に進めません。",
      hint: "残っている未決事項を対話で解消し、決定内容を本文へ反映したうえで未決事項欄を「なし」にしてください。",
    });
  }
}

interface ParsedInvEntry {
  invId: CanonicalInvId;
  lineNumber: number;
  statusText: string;
}

/** セクション群から明示された正本 INV ID を出現順に重複なしで抽出する。 */
function extractMentionedCanonicalInvs(targetSections: readonly ParsedSection[]): CanonicalInvId[] {
  const found = new Set<CanonicalInvId>();
  const globalInvPattern = /\bINV-(E[1-6]|T1|A1|C1|S1|D1|X1)\b/gi;
  for (const line of nonEmptyContentLines(targetSections)) {
    for (const m of line.text.matchAll(globalInvPattern)) {
      if (m[1]) {
        found.add(`INV-${m[1].toUpperCase()}` as CanonicalInvId);
      }
    }
  }
  return [...found];
}

/** INV セクションを解析し、個別判定・欠落・判定待ち・理由欠落・発動先 AC 欠落を検査する。 */
function checkInvAssessment(
  invSections: readonly ParsedSection[],
  requireAllCanonical: boolean,
  requiredBugInvs: readonly CanonicalInvId[],
  definedAcKeys: ReadonlySet<string>,
  diagnostics: ReadinessDiagnostic[],
): void {
  const fieldName = requireAllCanonical ? "INV 発動判定" : "関連 INV 発動判定";
  const lines = nonEmptyContentLines(invSections);

  if (invSections.length === 0 || lines.length === 0) {
    diagnostics.push({
      code: requireAllCanonical ? "inv-section-missing" : "bug-related-inv-missing",
      severity: "invalid",
      field: fieldName,
      message: requireAllCanonical
        ? "INV 発動判定欄が欠落または空です。"
        : "バグ型の関連 INV 発動判定欄が欠落または空です。",
      hint: requireAllCanonical
        ? "work_item.yml の正本 12 項目（INV-E1〜E6, T1, A1, C1, S1, D1, X1）を 1 項目ずつ判定してください。"
        : "INV-T1 および違反対象 INV について発動先 AC または対象外理由を記載してください。",
    });
    return;
  }

  const invPattern = /\bINV-(E[1-6]|T1|A1|C1|S1|D1|X1)\b/i;
  const entriesByInv = new Map<CanonicalInvId, ParsedInvEntry[]>();
  const pendingReportedLines = new Set<number>();

  for (const line of lines) {
    const trimmed = line.text.trim();
    if (!trimmed || isTableSeparatorLine(trimmed)) {
      continue;
    }

    let matchedInv: CanonicalInvId | null = null;
    let statusText = "";

    // 表形式（| INV-E1 | 発動 | AC-01 | 等）
    if (isMarkdownTableRow(trimmed)) {
      const cells = splitTableCells(trimmed);
      const firstCell = stripInlineDecoration(cells[0] ?? "");
      const m = invPattern.exec(firstCell);
      if (m?.[1]) {
        matchedInv = `INV-${m[1].toUpperCase()}` as CanonicalInvId;
        statusText = cells.slice(1).join(" ").trim();
      } else if (/^INV$/i.test(firstCell)) {
        // 表のヘッダー行はスキップ
        continue;
      }
    } else {
      // 箇条書き（チェックボックス付き含む）・通常行
      const stripped = stripInlineDecoration(
        trimmed.replace(/^(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?/, ""),
      );
      const leadMatch = /^INV-(E[1-6]|T1|A1|C1|S1|D1|X1)\b/i.exec(stripped);
      if (leadMatch?.[1]) {
        matchedInv = `INV-${leadMatch[1].toUpperCase()}` as CanonicalInvId;
        statusText = stripped
          .slice(leadMatch[0].length)
          .replace(/^\s*(?:（[^）]*）|\([^)]*\))/, "")
          .replace(/^[\s:：\-—]+/, "")
          .trim();
      }
    }

    // 特定 INV に紐付かない「その他: 精査で判定する」のような判定待ち行も検出する。
    if (!matchedInv) {
      if (PENDING_PATTERN.test(trimmed)) {
        pendingReportedLines.add(line.lineNumber);
        diagnostics.push({
          code: "inv-pending",
          severity: "invalid",
          field: fieldName,
          location: line.lineNumber,
          message: "INV 発動判定に未判定・精査待ちの記述が残っています。",
          hint: "まとめ記述や精査待ちを解消し、各 INV を個別に発動（AC 番号）または対象外（理由）で確定してください。",
        });
      }
      continue;
    }

    const list = entriesByInv.get(matchedInv) ?? [];
    list.push({ invId: matchedInv, lineNumber: line.lineNumber, statusText });
    entriesByInv.set(matchedInv, list);
  }

  // 個別エントリごとの検証
  for (const [invId, entries] of entriesByInv) {
    if (entries.length > 1) {
      diagnostics.push({
        code: "inv-duplicate",
        severity: "invalid",
        field: fieldName,
        location: invId,
        message: `${invId} の判定が重複しています（${entries.map((e) => `${e.lineNumber}行`).join(", ")}）。`,
        hint: `${invId} の判定を 1 件に統合してください。`,
      });
    }

    for (const entry of entries) {
      const text = entry.statusText;

      // テンプレートのプレースホルダ未編集チェック
      if (
        /(?:対象外|非該当).*\/.*発動/.test(text) ||
        /発動.*\/.*(?:対象外|非該当)/.test(text) ||
        /AC-xx/i.test(text)
      ) {
        diagnostics.push({
          code: "inv-template-placeholder",
          severity: "invalid",
          field: fieldName,
          location: invId,
          message: `${invId} にテンプレートの未記入プレースホルダが残っています。`,
          hint: `${invId} について「発動（AC-xx）」または「対象外（理由）」のいずれかに確定してください。`,
        });
        continue;
      }

      if (INV_ENTRY_PENDING_PATTERN.test(text)) {
        if (!pendingReportedLines.has(entry.lineNumber)) {
          pendingReportedLines.add(entry.lineNumber);
          diagnostics.push({
            code: "inv-pending",
            severity: "invalid",
            field: fieldName,
            location: invId,
            message: `${invId} が未判定・精査待ちのままです。`,
            hint: `${invId} を発動（対応 AC 番号）または対象外（理由）へ確定してください。`,
          });
        }
        continue;
      }

      // 否定表現（対象外・非該当・適用外・発動しない・適用しない・該当せず・免除等）を先に判定する。
      const notApplicableMatch =
        /^(?:対象外|非該当|適用外|適用しない|適用せず|適用なし|該当なし|該当しない|該当せず|発動なし|発動しない|発動せず|不発動|不要|免除)/.exec(
          text,
        );
      if (notApplicableMatch) {
        const rest = text
          .slice(notApplicableMatch[0].length)
          .replace(/^[\s:：・\-—|（(]*/u, "")
          .replace(/^(?:理由\s*[:：]?\s*)/u, "")
          .replace(/[）)\s。.・\-—|]+$/gu, "")
          .trim();
        if (isPlaceholderText(rest) || /^(?:要確認|検討中)$/.test(rest)) {
          diagnostics.push({
            code: "inv-not-applicable-reason-missing",
            severity: "invalid",
            field: fieldName,
            location: invId,
            message: `${invId} が「対象外」ですが理由が記載されていません。`,
            hint: `${invId} を対象外とする根拠を括弧内などに明記してください（例: 対象外（業務証跡の保存なし））。`,
          });
        }
        continue;
      }

      // 発動・適用・該当の判定（否定形は上記分岐で吸収済みだが念のため否定先読みでも防御する）
      if (/^(?:発動|適用|該当)(?!しない|せず|なし|外)/.test(text)) {
        const refs = extractLocalAcReferences(text, entry.lineNumber, fieldName);
        if (refs.length === 0) {
          diagnostics.push({
            code: "inv-trigger-ac-missing",
            severity: "invalid",
            field: fieldName,
            location: invId,
            message: `${invId} が「発動」ですが対応する AC 番号が記載されていません。`,
            hint: `${invId} に対応する本 Issue の AC 番号を記載してください（例: 発動（AC-01, AC-02））。`,
          });
        } else {
          for (const ref of refs) {
            if (!definedAcKeys.has(ref.key)) {
              diagnostics.push({
                code: "ac-ref-not-found",
                severity: "invalid",
                field: fieldName,
                location: ref.displayId,
                message: `${invId} が参照している ${ref.displayId} は受入条件（AC）に定義されていません。`,
                hint: `定義済みの AC ID へ修正するか、${ref.displayId} を受入条件へ追加してください。`,
              });
            }
          }
        }
        continue;
      }

      // 発動・対象外・未判定のいずれとも判別できない曖昧な記述は unknown として人へ返す。
      diagnostics.push({
        code: "inv-status-ambiguous",
        severity: "unknown",
        field: fieldName,
        location: invId,
        message: `${invId} の記述（「${text || "空"}」）から発動／対象外を機械判別できません。`,
        hint: "担当者が内容を確認し、「発動（AC-xx）」または「対象外（理由）」の形式に整えてください。",
      });
    }
  }

  // 作業タスクは正本 12 項目すべて、バグ型は INV-T1 と違反対象 INV の個別判定を必須とする。
  if (requireAllCanonical) {
    for (const canonicalInv of CANONICAL_INV_IDS) {
      if (!entriesByInv.has(canonicalInv)) {
        diagnostics.push({
          code: "inv-missing",
          severity: "invalid",
          field: fieldName,
          location: canonicalInv,
          message: `${canonicalInv} の個別判定が見当たりません。`,
          hint: `${canonicalInv} について「発動（対応 AC）」または「対象外（理由）」を 1 行で明記してください。`,
        });
      }
    }
  } else if (entriesByInv.size === 0 && pendingReportedLines.size === 0) {
    diagnostics.push({
      code: "bug-related-inv-missing",
      severity: "invalid",
      field: fieldName,
      message: "関連 INV の個別判定が 1 件も見当たりません。",
      hint: "INV-T1 および違反対象 INV の判定を記載してください。",
    });
  } else {
    const requiredSet = new Set<CanonicalInvId>(["INV-T1", ...requiredBugInvs]);
    for (const reqInv of requiredSet) {
      if (!entriesByInv.has(reqInv)) {
        diagnostics.push({
          code: "inv-missing",
          severity: "invalid",
          field: fieldName,
          location: reqInv,
          message:
            reqInv === "INV-T1"
              ? "バグ型の関連 INV 発動判定に INV-T1（反証テスト）の個別判定が見当たりません。"
              : `違反している既存の約束に挙げられた ${reqInv} の個別判定が見当たりません。`,
          hint: `${reqInv} について「発動（対応 AC）」または「対象外（理由）」を 1 行で明記してください。`,
        });
      }
    }
  }
}

/** 本文中のローカル AC 参照が定義済み AC 集合に含まれるかを照合する。 */
function checkLocalAcReferences(
  sections: readonly ParsedSection[],
  acDefinitionBodyTexts: readonly { lineNumber: number; text: string }[],
  definedAcKeys: ReadonlySet<string>,
  diagnostics: ReadinessDiagnostic[],
): void {
  const alreadyReported = new Set<string>();
  const reportMissingRef = (ref: AcReference): void => {
    if (definedAcKeys.has(ref.key)) {
      return;
    }
    const dedupKey = `${ref.field}:${ref.key}`;
    if (alreadyReported.has(dedupKey)) {
      return;
    }
    alreadyReported.add(dedupKey);
    diagnostics.push({
      code: "ac-ref-not-found",
      severity: "invalid",
      field: ref.field,
      location: ref.displayId,
      message: `${ref.field}（${ref.lineNumber}行目）から参照されている ${ref.displayId} は本 Issue の受入条件に定義されていません。`,
      hint: `参照先の AC ID を修正するか、親・別 Issue の AC を指す場合は「親 #番号 の ${ref.displayId}」のように明示してください。`,
    });
  };

  for (const item of acDefinitionBodyTexts) {
    for (const ref of extractLocalAcReferences(item.text, item.lineNumber, "受入条件（AC）")) {
      reportMissingRef(ref);
    }
  }

  // inv_assessment は checkInvAssessment で検査済み、references は親 AC 参照が主のため除外。
  const targetKeys = new Set<SectionKey>([
    "basic_flow",
    "exceptions",
    "usecase_combined",
    "out_of_scope",
    "open_questions",
    "technical_scope",
  ]);
  for (const section of sections) {
    if (section.key === "other" || !targetKeys.has(section.key)) {
      continue;
    }
    for (const line of section.lines) {
      if (!line.text.trim()) {
        continue;
      }
      for (const ref of extractLocalAcReferences(line.text, line.lineNumber, section.rawTitle)) {
        reportMissingRef(ref);
      }
    }
  }
}

/**
 * 本文から changed_files_estimate と complexity_rationale の記載有無を抽出する。
 * 文中での言及（例: 「changed_files_estimate の欠落を検出する」）を誤認しないよう、
 * 行頭（箇条書き・見出し・表の先頭セル）かつ区切り記号または子箇条書きに限定する。
 */
function extractComplexityMetadata(lines: readonly NumberedLine[]): {
  hasChangedFilesEstimate: boolean;
  hasComplexityRationale: boolean;
} {
  let hasChangedFilesEstimate = false;
  let hasComplexityRationale = false;

  const isPlaceholderValue = (value: string): boolean => isPlaceholderText(value);

  const hasIndentedChildBullet = (startIndex: number): boolean => {
    let foundValidChild = false;
    for (let j = startIndex + 1; j < lines.length; j += 1) {
      const next = lines[j]?.text ?? "";
      if (!next.trim()) {
        continue;
      }
      const childMatch = /^\s{2,}[-*+]\s+(.*)$/.exec(next);
      if (!childMatch) {
        break;
      }
      if (!isPlaceholderValue(childMatch[1] ?? "")) {
        foundValidChild = true;
      }
    }
    return foundValidChild;
  };

  const matchMetadataKey = (
    rawLine: string,
    index: number,
    key: "changed_files_estimate" | "complexity_rationale",
  ): boolean => {
    const trimmed = rawLine.trim();
    if (!trimmed || isTableSeparatorLine(trimmed)) {
      return false;
    }

    // Markdown 表形式: | changed_files_estimate | 値 |
    if (isMarkdownTableRow(trimmed)) {
      const cells = splitTableCells(trimmed);
      const firstCell = stripInlineDecoration(cells[0] ?? "");
      if (firstCell.toLowerCase() === key) {
        const value = stripInlineDecoration(cells.slice(1).join(" "));
        return !isPlaceholderValue(value);
      }
      return false;
    }

    // 行頭（任意の箇条書き・番号・チェックボックス・見出し記号を除去）にキーがある行のみ対象。
    const withoutPrefix = stripInlineDecoration(
      trimmed.replace(/^(?:[-*+]|\d+[.)]|#{1,6})\s+(?:\[[ xX]\]\s+)?/, ""),
    );
    const keyRegex = new RegExp(`^${key}(?:\\s*([:：　])\\s*(.*)|\\s*)$`, "i");
    const m = keyRegex.exec(withoutPrefix);
    if (!m) {
      return false;
    }
    const separator = m[1];
    const inlineValue = (m[2] ?? "").trim();
    if (separator) {
      if (!isPlaceholderValue(inlineValue)) {
        return true;
      }
      return inlineValue.length === 0 && hasIndentedChildBullet(index);
    }
    return hasIndentedChildBullet(index);
  };

  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i];
    if (!line) {
      continue;
    }
    if (!hasChangedFilesEstimate && matchMetadataKey(line.text, i, "changed_files_estimate")) {
      hasChangedFilesEstimate = true;
    }
    if (!hasComplexityRationale && matchMetadataKey(line.text, i, "complexity_rationale")) {
      hasComplexityRationale = true;
    }
  }

  return { hasChangedFilesEstimate, hasComplexityRationale };
}

/** 行全体が分割判定の記述のみで構成されているか判定する（調査パック本文の誤認防止用）。 */
function isSplitDecisionOnlyLine(rawLine: string): boolean {
  const stripped = stripInlineDecoration(
    rawLine.trim().replace(/^(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?/, ""),
  );
  if (!stripped) {
    return false;
  }
  const clauses = stripped
    .split(/[。！？!?]+/)
    .map((c) => c.trim())
    .filter((c) => c.length > 0);
  if (clauses.length === 0) {
    return false;
  }
  const splitClausePattern =
    /^(?:分割(?:判定|チェック|要否|について|は|を|の必要|不要|必要|し(?:ない|ません|なくて(?:も)?(?:よい|いい))|すべき|が必要)?|要分割|サブ\s*Issue\s*へ分割)/;
  return clauses.every((clause) => splitClausePattern.test(clause));
}

/** コメントテキスト群から事前調査パックの存在を判定する（否定・未実施・作成予定・省略・本文なし見出しは除外）。 */
function hasResearchPackInTexts(texts: readonly string[]): boolean {
  const negatedOrPlannedResearchPattern =
    /(?:事前調査パック|調査パック|pre-impl-research)[^\n。！？!?]{0,20}(?:は|が|を|も|:|：)?\s*(?:未実施|未作成|未完了|未着手|未添付|未記載|未記入|未提出|作成予定|実施予定|省略(?:する|します|した|済み)?|スキップ(?:する|します|した)?|なし|無し|ありません|不要|実施前|作成前|(?:行って|実施して|作成して|作って|確認して|調査して|添付して)(?:い)?(?:ない|ません)|(?:行わ|実施し|作成し|作ら|作り|添付し)(?:ない|ません)|存在し(?:ない|ません)|見つから(?:ない|ません)|見つかりません|まだ|これから|予定|未決|未確定|検討中|TBD|TODO|XXX+|(?:あとで|後で)(?:書く|書きます|作成|実施|記入|記載|添付)|(?:を|は)?(?:作る|作ります|作成する|作成します|実施する|実施します|行う|行います|が必要|すべき|したい)(?!済み|した|しました|完了)|か(?:どうか|未決|不明)|でよいか|必要か|\?|？)/i;
  const futurePrefixResearchPattern =
    /(?:次に|これから|今後|あとで|後で|まずは?)\s*(?:事前調査パック|調査パック|pre-impl-research)/i;
  const unexecutedHeadingBodyPattern =
    /^(?:未実施|未作成|未完了|未着手|未添付|未記載|未記入|未提出|作成予定|実施予定|省略(?:する|します|した|済み)?|スキップ(?:する|します|した)?|(?:作成して|作って|実施して|行って|添付して)(?:い)?(?:ない|ません)|(?:あとで|後で)(?:書く|書きます|作成|実施|記入|記載|添付)|なし|無し|ありません|予定|TBD|TODO|XXX+|\.{2,}|…+|_?No response_?)[。.\s]*$/i;

  for (const text of texts) {
    const maskedLines = maskNonContentLines(text).map((l) => l.text);
    let inResearchHeading = false;
    let researchHeadingLevel = 0;
    let headingExplicitlyUnexecuted = false;
    let headingHasSubstantiveBody = false;

    for (let i = 0; i < maskedLines.length; i += 1) {
      const line = maskedLines[i] ?? "";
      const trimmed = line.trim();
      if (!trimmed) {
        continue;
      }

      const headingMatch = /^\s{0,3}(#{1,6})\s+(.+?)\s*$/.exec(line);
      if (headingMatch) {
        const level = (headingMatch[1] ?? "#").length;
        const title = headingMatch[2] ?? "";
        if (/(?:事前調査パック|調査パック|pre-impl-research)/i.test(title)) {
          if (inResearchHeading && headingHasSubstantiveBody && !headingExplicitlyUnexecuted) {
            return true;
          }
          if (
            !negatedOrPlannedResearchPattern.test(trimmed) &&
            !futurePrefixResearchPattern.test(trimmed)
          ) {
            inResearchHeading = true;
            researchHeadingLevel = level;
            headingExplicitlyUnexecuted = false;
            headingHasSubstantiveBody = false;
          } else {
            inResearchHeading = false;
          }
          continue;
        }
        if (inResearchHeading && level <= researchHeadingLevel) {
          if (headingHasSubstantiveBody && !headingExplicitlyUnexecuted) {
            return true;
          }
          inResearchHeading = false;
        }
        continue;
      }

      if (inResearchHeading) {
        const withoutBullet = stripInlineDecoration(
          trimmed.replace(/^(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?/, ""),
        );
        if (
          unexecutedHeadingBodyPattern.test(withoutBullet) ||
          negatedOrPlannedResearchPattern.test(trimmed) ||
          futurePrefixResearchPattern.test(trimmed)
        ) {
          headingExplicitlyUnexecuted = true;
        } else if (!isPlaceholderText(withoutBullet) && !isSplitDecisionOnlyLine(trimmed)) {
          headingHasSubstantiveBody = true;
        }
      }

      const clauses = trimmed.split(/[。！？!?]+/);
      for (const clause of clauses) {
        if (!/(?:事前調査パック|調査パック|pre-impl-research)/i.test(clause)) {
          continue;
        }
        if (
          negatedOrPlannedResearchPattern.test(clause) ||
          futurePrefixResearchPattern.test(clause)
        ) {
          continue;
        }
        return true;
      }
    }

    if (inResearchHeading && headingHasSubstantiveBody && !headingExplicitlyUnexecuted) {
      return true;
    }

    const substantiveLines = maskedLines.filter((l) => {
      const t = l.trim();
      return (
        t.length > 0 &&
        !/(?:未実施|未作成|未調査|未確認|未添付|省略|(?:作成して|実施して|確認して|調査して)(?:い)?(?:ない|ません)|まだ|予定|あとで書く|後で書く|\bTBD\b|\bTODO\b|\bXXX+\b)/i.test(
          t,
        )
      );
    });
    const substantiveText = substantiveLines.join("\n");
    const coreMarkers = [
      /関連ファイル/.test(substantiveText),
      /類似実装/.test(substantiveText),
      /呼び出し元/.test(substantiveText),
      /(?:AC\s*とのギャップ|ギャップ)/.test(substantiveText),
      /検証経路/.test(substantiveText),
    ].filter(Boolean).length;
    if (coreMarkers >= 2) {
      return true;
    }
  }
  return false;
}

/** テキスト群から分割判定（不要／必要／不明）を安全側優先（split-required > unknown > no-split）で読み取る。 */
function inferSplitDecisionFromTexts(
  texts: readonly string[],
): "no-split" | "split-required" | "unknown" | null {
  let sawNoSplit = false;
  let sawUnknown = false;

  const negatedNoSplitPattern =
    /(?:分割不要|分割(?:判定|チェック|要否|は)?[^\n。！？!?]{0,12}不要|分割(?:は|を)?し(?:ない|ません)|分割しなく(?:て|ても)(?:よい|いい))[^\n。！？!?]{0,10}(?:では(?:ない|ありません)|で(?:ない|ありません)|じゃ(?:ない|ありません)|と(?:は)?(?:言え|いえ)(?:ない|ません)|とは限(?:らない|りません)|と(?:は)?断定でき(?:ない|ません)|にはでき(?:ない|ません)|と(?:は)?(?:言い切れ|言いきれ)(?:ない|ません)|か(?:どうか|未決|不明)|でよいか|なのか|\?|？)/;
  const uncertainSplitPattern =
    /(?:分割(?:判定|チェック|要否|について|は)?[^\n。！？!?]{0,20}(?:判定不能|未決|未確定|不明|検討中|要確認|保留|でよいか|か未決|かどうか|\bTBD\b|\bTODO\b)|(?:分割必要|要分割|分割が必要|分割すべき)[^\n。！？!?]{0,10}(?:か(?:どうか|未決|不明|検討|確認中)|でよいか|\?|？))/i;
  const affirmativeSplitRequiredPattern =
    /(?:分割必要(?!なし|ない|ありません|ではない|ではありません|でない|とは言えない|とは言えません|といえない|といえません)|要分割(?!なし|ではない|ではありません|でない)|分割が必要(?!か|かどうか|ない|ありません|ではない|ではありません)|分割すべき|サブ\s*Issue\s*へ分割(?:する|が必要|すべき)(?!か|かどうか))/;
  const affirmativeNoSplitPattern =
    /(?:分割不要|分割は不要|分割の必要(?:は)?(?:な[いくし]|ありません)|分割必要(?:なし|ありません|では(?:ない|ありません)|でない)|要分割(?:なし|では(?:ない|ありません)|でない)|分割(?:は|を)?し(?:ない|ません)|分割しなく(?:て|ても)(?:よい|いい)|分割(?:判定|チェック|要否)[^\n。！？!?]{0,20}(?:不要|なし|ありません|1\s*成果))/;

  for (const text of texts) {
    const masked = maskNonContentLines(text)
      .map((l) => l.text)
      .join("\n");
    const clauses = masked.split(/[\n。！？!?]+/);
    for (const rawClause of clauses) {
      const clause = rawClause.trim();
      if (!clause) {
        continue;
      }
      if (negatedNoSplitPattern.test(clause) || uncertainSplitPattern.test(clause)) {
        sawUnknown = true;
        continue;
      }
      if (affirmativeSplitRequiredPattern.test(clause)) {
        return "split-required";
      }
      if (affirmativeNoSplitPattern.test(clause)) {
        sawNoSplit = true;
      }
    }
  }
  if (sawUnknown) {
    return "unknown";
  }
  if (sawNoSplit) {
    return "no-split";
  }
  return null;
}

/** ラベル配列から trim・小文字化で正規化した complexity:* ラベル一覧を取り出す。 */
function extractNormalizedComplexityLabels(labels: readonly unknown[]): string[] {
  const result: string[] = [];
  for (const label of labels) {
    if (typeof label !== "string") {
      continue;
    }
    const normalized = label.trim().toLowerCase();
    if (normalized.startsWith("complexity:")) {
      result.push(normalized);
    }
  }
  return result;
}

/** 入力の splitDecision フィールドを正規化する。 */
function normalizeSplitDecisionInput(
  raw: ReadinessInput["splitDecision"],
): "no-split" | "split-required" | "unknown" | null {
  if (raw === undefined || raw === null) {
    return null;
  }
  if (typeof raw === "string") {
    if (raw === "no-split" || raw === "split-required" || raw === "unknown") {
      return raw;
    }
    return "unknown";
  }
  if (typeof raw === "object") {
    const decision = raw.decision;
    if (decision === "no-split" || decision === "split-required" || decision === "unknown") {
      return decision;
    }
    if (decision === undefined || decision === null) {
      return null;
    }
    return "unknown";
  }
  return "unknown";
}

/** 実装単位 Issue の難易度ラベル・見積もり・根拠および high の調査・分割判定を検査する。 */
function checkImplementationComplexity(
  input: ReadinessInput,
  bodyLines: readonly NumberedLine[] | null,
  sections: readonly ParsedSection[],
  isLegacyBody: boolean,
  diagnostics: ReadinessDiagnostic[],
): string[] {
  const complexityLabels: string[] = [];

  if (input.labels === undefined || input.labels === null) {
    diagnostics.push({
      code: "labels-not-fetched",
      severity: "unknown",
      field: "labels",
      message: "ラベル一覧が未取得のため難易度ラベルを確認できません。",
      hint: "Issue のラベル一覧を取得し、labels 配列として渡してください（0 件の場合は []）。",
    });
  } else if (!Array.isArray(input.labels)) {
    diagnostics.push({
      code: "labels-invalid",
      severity: "invalid",
      field: "labels",
      message: "labels の形式が配列ではありません。",
      hint: "ラベル名の文字列配列を渡してください。",
    });
  } else {
    for (const normalized of extractNormalizedComplexityLabels(input.labels)) {
      complexityLabels.push(normalized);
      if (!VALID_COMPLEXITY_LABELS.has(normalized)) {
        diagnostics.push({
          code: "complexity-label-invalid",
          severity: "invalid",
          field: "labels",
          location: normalized,
          message: `未知の難易度ラベルです: ${normalized}`,
          hint: "complexity:trivial / low / mid / high のいずれかを 1 件指定してください。",
        });
      }
    }
    if (complexityLabels.length === 0) {
      diagnostics.push({
        code: "complexity-label-missing",
        severity: "invalid",
        field: "labels",
        message: "実装単位 Issue に難易度ラベル（complexity:*）が付与されていません。",
        hint: "github-issue-workflow の基準に従い complexity:trivial / low / mid / high を 1 件付与してください。",
      });
    } else if (complexityLabels.length > 1) {
      diagnostics.push({
        code: "complexity-label-multiple",
        severity: "invalid",
        field: "labels",
        location: complexityLabels.join(", "),
        message: `難易度ラベルが複数付与されています（${complexityLabels.join(", ")}）。`,
        hint: "旧 complexity:* ラベルを外し、選択した 1 件だけを残してください。",
      });
    }
  }

  // 旧書式本文では本文側メタデータの欠落を invalid と断定せず、人の照合へ委ねる。
  if (bodyLines !== null && !isLegacyBody) {
    const meta = extractComplexityMetadata(bodyLines);
    if (!meta.hasChangedFilesEstimate) {
      diagnostics.push({
        code: "changed-files-estimate-missing",
        severity: "invalid",
        field: "技術方針・変更範囲・成果物",
        location: "changed_files_estimate",
        message:
          "実装単位 Issue に変更ファイル見積もり（changed_files_estimate）が記載されていません。",
        hint: "想定変更ファイルのリポジトリ相対パスを changed_files_estimate に記載してください。",
      });
    }
    if (!meta.hasComplexityRationale) {
      diagnostics.push({
        code: "complexity-rationale-missing",
        severity: "invalid",
        field: "技術方針・変更範囲・成果物",
        location: "complexity_rationale",
        message: "実装単位 Issue に難易度根拠（complexity_rationale）が記載されていません。",
        hint: "選択した complexity:* ラベルの根拠を 1〜3 行で complexity_rationale に記載してください。",
      });
    }
  }

  // complexity:high の場合は事前調査コメントと分割判定を確認する（ready / split:checked 自体の存在は要求しない）。
  if (complexityLabels.length === 1 && complexityLabels[0] === "complexity:high") {
    const commentsFetched = Array.isArray(input.comments) && input.commentsComplete !== false;
    const commentTexts: string[] = Array.isArray(input.comments)
      ? input.comments
          .map((c) => (typeof c === "string" ? c : c && typeof c.body === "string" ? c.body : ""))
          .filter((t) => t.length > 0)
      : [];

    // complexity:high の事前調査パックは Issue コメント記録のみを対象とする（本文一般記述では代替しない）。
    const hasResearch = hasResearchPackInTexts(commentTexts);

    if (!hasResearch) {
      if (!commentsFetched) {
        diagnostics.push({
          code: "high-research-pack-unverifiable",
          severity: "unknown",
          field: "comments",
          message:
            "complexity:high の事前調査コメントを確認できません（コメント一覧が未取得または不完全です）。",
          hint: "Issue の全コメントを取得して comments 配列（commentsComplete: true）で渡してください。",
        });
      } else {
        diagnostics.push({
          code: "high-research-pack-missing",
          severity: "invalid",
          field: "comments",
          message:
            "complexity:high の実装単位 Issue に事前調査パックのコメント記録が見当たりません。",
          hint: "refining 中に事前調査を実施し、調査パックを Issue コメントへ記録してください。",
        });
      }
    }

    // 分割判定は splitDecision・コメント記録・本文の専用「分割判定」節を突き合わせ、
    // 矛盾時は安全側（split-required > unknown > no-split）へ倒す。
    const splitSectionText = nonEmptyContentLines(getSectionsByKey(sections, "split_decision"))
      .map((l) => l.text)
      .join("\n");
    const explicitSplit = normalizeSplitDecisionInput(input.splitDecision);
    const commentSplit = inferSplitDecisionFromTexts(commentTexts);
    const sectionSplit = splitSectionText ? inferSplitDecisionFromTexts([splitSectionText]) : null;
    const splitCandidates = [explicitSplit, commentSplit, sectionSplit].filter(
      (v): v is "no-split" | "split-required" | "unknown" => v !== null,
    );
    const inferredSplit: "no-split" | "split-required" | "unknown" | null =
      splitCandidates.includes("split-required")
        ? "split-required"
        : splitCandidates.includes("unknown")
          ? "unknown"
          : splitCandidates.includes("no-split")
            ? "no-split"
            : null;

    if (inferredSplit === "split-required") {
      diagnostics.push({
        code: "split-required",
        severity: "invalid",
        field: "splitDecision",
        message: "分割が必要と判定されているため、分割完了前に ready にできません。",
        hint: "github-issue-workflow の分割基準に従ってサブ Issue へ分割してから再検査してください。",
      });
    } else if (inferredSplit === "unknown") {
      diagnostics.push({
        code: "split-decision-unknown",
        severity: "unknown",
        field: "splitDecision",
        message: "分割要否の判定が未確定（unknown）のため自動で ready に進めません。",
        hint: "根拠を補って分割不要または分割必要を確定してください。",
      });
    } else if (inferredSplit === null) {
      if (!commentsFetched) {
        diagnostics.push({
          code: "high-split-decision-unverifiable",
          severity: "unknown",
          field: "splitDecision",
          message:
            "complexity:high の分割判定を確認できません（splitDecision および全コメントが未取得です）。",
          hint: "splitDecision または全コメント（commentsComplete: true）を渡してください。",
        });
      } else {
        diagnostics.push({
          code: "high-split-decision-missing",
          severity: "invalid",
          field: "splitDecision",
          message: "complexity:high の実装単位 Issue に分割判定の記録が見当たりません。",
          hint: "分割不要の根拠をコメントまたは splitDecision に記録するか、必要ならサブ Issue へ分割してください。",
        });
      }
    }
  }

  return complexityLabels;
}

/**
 * ready 遷移前の構造不整合・入力不足を読み取り専用で検査する。
 * ネットワークアクセス・ファイル書き込み・入力改変を行わない純粋関数。
 */
export function checkReadiness(rawInput: unknown): ReadinessResult {
  const diagnostics: ReadinessDiagnostic[] = [];

  if (!rawInput || typeof rawInput !== "object" || Array.isArray(rawInput)) {
    diagnostics.push({
      code: "input-invalid",
      severity: "invalid",
      field: "input",
      message: "入力が JSON オブジェクトではありません。",
      hint: "issueType, scope, body, labels 等を含む JSON オブジェクトを渡してください。",
    });
    return buildResult(null, null, [], [], diagnostics);
  }

  const input = rawInput as ReadinessInput;

  // 1. Issue 型の検証
  let issueType: IssueType | null = null;
  if (input.issueType === undefined || input.issueType === null || input.issueType === "") {
    diagnostics.push({
      code: "issue-type-unknown",
      severity: "unknown",
      field: "issueType",
      message: "Issue の型（issueType）が指定されていないため型別の終了条件を特定できません。",
      hint: "work_item / bug / maintenance / feature_request のいずれかを指定してください。",
    });
  } else if (
    typeof input.issueType === "string" &&
    VALID_ISSUE_TYPES.has(input.issueType as IssueType)
  ) {
    issueType = input.issueType as IssueType;
  } else {
    diagnostics.push({
      code: "issue-type-invalid",
      severity: "invalid",
      field: "issueType",
      location: String(input.issueType),
      message: `未対応の issueType です: ${String(input.issueType)}`,
      hint: "work_item / bug / maintenance / feature_request のいずれかを指定してください。",
    });
  }

  // 2. 区分（parent / implementation）の検証
  let scope: IssueScope | null = null;
  if (issueType === "feature_request") {
    scope = null;
  } else if (input.scope === undefined || input.scope === null || input.scope === "") {
    scope = issueType ? "implementation" : null;
  } else if (typeof input.scope === "string" && VALID_SCOPES.has(input.scope as IssueScope)) {
    scope = input.scope as IssueScope;
  } else {
    diagnostics.push({
      code: "scope-invalid",
      severity: "invalid",
      field: "scope",
      location: String(input.scope),
      message: `未対応の scope です: ${String(input.scope)}`,
      hint: "implementation または parent を指定してください。",
    });
  }

  // 3. 本文の取得状況と解析
  let bodyLines: NumberedLine[] | null = null;
  let bodyText: string | null = null;
  let sections: ParsedSection[] = [];
  let isLegacyBody = false;

  if (input.body === undefined || input.body === null) {
    diagnostics.push({
      code: "body-not-fetched",
      severity: "unknown",
      field: "body",
      message: "Issue 本文が未取得のため本文の終了条件を確認できません。",
      hint: "GitHub 等から取得した Issue 本文を body に設定して再実行してください。",
    });
  } else if (typeof input.body !== "string") {
    diagnostics.push({
      code: "body-invalid",
      severity: "invalid",
      field: "body",
      message: "body が文字列ではありません。",
      hint: "Issue 本文の Markdown 文字列を渡してください。",
    });
  } else {
    bodyText = input.body;
    bodyLines = maskNonContentLines(input.body);
    sections = parseSections(bodyLines);
  }

  // 4. 型別の本文検査
  const definedAcIds: string[] = [];
  const definedAcKeys = new Set<string>();

  if (issueType !== null && bodyText !== null && bodyLines !== null) {
    const trimmedBody = bodyText.trim();
    if (trimmedBody.length === 0) {
      diagnostics.push({
        code: "body-empty",
        severity: "invalid",
        field: "body",
        message: "Issue 本文が空です。",
        hint: "テンプレートの必須項目を記入してください。",
      });
    } else if (issueType === "work_item") {
      const hasAnyCoreSection =
        getSectionsByKey(sections, "acceptance_criteria").length > 0 ||
        getSectionsByKey(sections, "inv_assessment").length > 0 ||
        getSectionsByKey(sections, "open_questions").length > 0 ||
        getSectionsByKey(sections, "out_of_scope").length > 0;

      if (!hasAnyCoreSection) {
        isLegacyBody = true;
        diagnostics.push({
          code: "legacy-format-manual-review",
          severity: "unknown",
          field: "body",
          message:
            "現行テンプレートの主要見出し（受入条件・INV発動判定・未決事項・範囲外）が判別できない旧書式または自由記述です。",
          hint: "推測で承認せず、人が内容と終了条件を照合するか現行テンプレート形式へ整理してください。",
        });
      } else {
        const acSections = getSectionsByKey(sections, "acceptance_criteria");
        const { definitions, definitionBodyTexts } = extractAcDefinitions(acSections);
        if (definitions.length === 0) {
          diagnostics.push({
            code: "ac-missing",
            severity: "invalid",
            field: "受入条件（AC）",
            message: "受入条件（AC-01〜）の定義が 1 件も見当たりません。",
            hint: "観測可能で反証可能な AC-01〜 を受入条件欄へ記載してください。",
          });
        } else {
          const seenKeys = new Map<string, AcDefinition>();
          for (const def of definitions) {
            if (!def.hasValidDescription) {
              diagnostics.push({
                code: "ac-description-empty",
                severity: "invalid",
                field: "受入条件（AC）",
                location: def.displayId,
                message: `${def.displayId}（${def.lineNumber}行目）の本文が空または未記入プレースホルダのままです。`,
                hint: `${def.displayId} に観測可能で反証可能な具体的な条件を記載してください。`,
              });
            }
            if (seenKeys.has(def.key)) {
              diagnostics.push({
                code: "ac-duplicate",
                severity: "invalid",
                field: "受入条件（AC）",
                location: def.displayId,
                message: `AC ID「${def.displayId}」が重複定義されています（${def.lineNumber}行目）。`,
                hint: "重複した AC ID を一意の番号へ整理してください。",
              });
            } else {
              seenKeys.set(def.key, def);
              definedAcKeys.add(def.key);
              definedAcIds.push(def.displayId);
            }
          }
        }

        checkInvAssessment(
          getSectionsByKey(sections, "inv_assessment"),
          true,
          [],
          definedAcKeys,
          diagnostics,
        );
        checkOpenQuestions(getSectionsByKey(sections, "open_questions"), diagnostics);

        const outOfScopeSections = getSectionsByKey(sections, "out_of_scope");
        if (nonEmptyContentLines(outOfScopeSections).length === 0) {
          diagnostics.push({
            code: "out-of-scope-missing",
            severity: "invalid",
            field: "範囲外",
            message: "範囲外欄が欠落または空です。",
            hint: "今回対象外とする項目（該当なければ「なし」）を範囲外欄へ明記してください。",
          });
        }

        if (definedAcKeys.size > 0) {
          checkLocalAcReferences(sections, definitionBodyTexts, definedAcKeys, diagnostics);
        }
      }
    } else if (issueType === "bug") {
      const hasAnyCoreSection =
        getSectionsByKey(sections, "bug_summary").length > 0 ||
        getSectionsByKey(sections, "violated_promise").length > 0 ||
        getSectionsByKey(sections, "acceptance_criteria").length > 0 ||
        getSectionsByKey(sections, "inv_assessment").length > 0;

      if (!hasAnyCoreSection) {
        isLegacyBody = true;
        diagnostics.push({
          code: "legacy-format-manual-review",
          severity: "unknown",
          field: "body",
          message:
            "バグ報告テンプレートの主要見出し（概要・反例／違反している既存の約束／回帰AC／関連INV）が判別できない旧書式です。",
          hint: "推測で承認せず、人が反例・違反した約束・回帰AC・関連INVを照合してください。",
        });
      } else {
        const summarySections = [
          ...getSectionsByKey(sections, "bug_summary"),
          ...getSectionsByKey(sections, "actor_purpose"),
        ];
        if (nonEmptyContentLines(summarySections).length === 0) {
          diagnostics.push({
            code: "bug-counterexample-missing",
            severity: "invalid",
            field: "概要・反例",
            message: "バグ型の概要・反例が記載されていません。",
            hint: "発生している不具合の内容と反例を記載してください。",
          });
        }

        if (nonEmptyContentLines(getSectionsByKey(sections, "violated_promise")).length === 0) {
          diagnostics.push({
            code: "bug-violated-promise-missing",
            severity: "invalid",
            field: "違反している既存の約束",
            message: "違反している既存の約束（ユースケース／AC／INV）が記載されていません。",
            hint: "違反している既存の仕様・AC・INV 番号を特定して記載してください。",
          });
        }

        const acSections = getSectionsByKey(sections, "acceptance_criteria");
        const { definitions, definitionBodyTexts } = extractAcDefinitions(acSections);
        if (definitions.length === 0) {
          diagnostics.push({
            code: "bug-regression-ac-missing",
            severity: "invalid",
            field: "回帰 AC",
            message: "回帰 AC（AC-01〜）が 1 件も見当たりません。",
            hint: "反例と同種の脇の入口を検証する回帰 AC を記載してください。",
          });
        } else {
          const seenKeys = new Set<string>();
          for (const def of definitions) {
            if (!def.hasValidDescription) {
              diagnostics.push({
                code: "ac-description-empty",
                severity: "invalid",
                field: "回帰 AC",
                location: def.displayId,
                message: `${def.displayId}（${def.lineNumber}行目）の本文が空または未記入プレースホルダのままです。`,
                hint: `${def.displayId} に反例および同種の脇の入口を検証する具体的な条件を記載してください。`,
              });
            }
            if (seenKeys.has(def.key)) {
              diagnostics.push({
                code: "ac-duplicate",
                severity: "invalid",
                field: "回帰 AC",
                location: def.displayId,
                message: `回帰 AC ID「${def.displayId}」が重複定義されています。`,
                hint: "重複した AC ID を一意の番号へ整理してください。",
              });
            } else {
              seenKeys.add(def.key);
              definedAcKeys.add(def.key);
              definedAcIds.push(def.displayId);
            }
          }
        }

        const violatedInvs = extractMentionedCanonicalInvs(
          getSectionsByKey(sections, "violated_promise"),
        );
        checkInvAssessment(
          getSectionsByKey(sections, "inv_assessment"),
          false,
          violatedInvs,
          definedAcKeys,
          diagnostics,
        );
        checkOpenQuestions(getSectionsByKey(sections, "open_questions"), diagnostics);

        if (nonEmptyContentLines(getSectionsByKey(sections, "out_of_scope")).length === 0) {
          diagnostics.push({
            code: "out-of-scope-missing",
            severity: "invalid",
            field: "範囲外",
            message: "範囲外欄が欠落または空です。",
            hint: "今回修正しない周辺領域（該当なければ「なし」）を明記してください。",
          });
        }

        if (definedAcKeys.size > 0) {
          checkLocalAcReferences(sections, definitionBodyTexts, definedAcKeys, diagnostics);
        }
      }
    } else if (issueType === "maintenance") {
      const hasAnyCoreSection =
        getSectionsByKey(sections, "scope_change").length > 0 ||
        getSectionsByKey(sections, "acceptance_criteria").length > 0 ||
        getSectionsByKey(sections, "inv_t1_exemption").length > 0;

      if (!hasAnyCoreSection) {
        isLegacyBody = true;
        diagnostics.push({
          code: "legacy-format-manual-review",
          severity: "unknown",
          field: "body",
          message:
            "保全タスクテンプレートの主要見出し（変えるもの／変えないもの・保全条件・INV-T1免除理由）が判別できない旧書式です。",
          hint: "推測で承認せず、人が変更範囲・保全条件・免除根拠を照合してください。",
        });
      } else {
        const scopeLines = nonEmptyContentLines(getSectionsByKey(sections, "scope_change"));
        const scopeText = scopeLines.map((l) => l.text).join("\n");
        const outOfScopeText = nonEmptyContentLines(getSectionsByKey(sections, "out_of_scope"))
          .map((l) => l.text)
          .join("\n");
        const hasChangePart = /(?:変えるもの|変更対象|変更範囲|変更する)/.test(scopeText);
        const hasPreservePart =
          /(?:変えないもの|維持する|維持範囲|変えない|範囲外)/.test(scopeText) ||
          outOfScopeText.trim().length > 0;
        if (scopeLines.length === 0 || !hasChangePart || !hasPreservePart) {
          diagnostics.push({
            code: "maintenance-scope-missing",
            severity: "invalid",
            field: "変えるもの／変えないもの",
            message: "保全型の「変えるもの」と「変えないもの（維持範囲）」の対比が不足しています。",
            hint: "変更する対象と、振る舞いを変えない維持範囲の両方を明記してください。",
          });
        }

        const acSections = getSectionsByKey(sections, "acceptance_criteria");
        const { definitions, definitionBodyTexts } = extractAcDefinitions(acSections);
        if (definitions.length === 0) {
          diagnostics.push({
            code: "maintenance-preservation-ac-missing",
            severity: "invalid",
            field: "保全条件・受入条件（AC）",
            message: "保全条件・AC（AC-01〜）が 1 件も見当たりません。",
            hint: "既存テスト・契約が壊れないことを確認する保全条件を AC-01〜 で記載してください。",
          });
        } else {
          const seenKeys = new Set<string>();
          for (const def of definitions) {
            if (!def.hasValidDescription) {
              diagnostics.push({
                code: "ac-description-empty",
                severity: "invalid",
                field: "保全条件・受入条件（AC）",
                location: def.displayId,
                message: `${def.displayId}（${def.lineNumber}行目）の本文が空または未記入プレースホルダのままです。`,
                hint: `${def.displayId} に既存テスト・契約が壊れない具体的な確認条件を記載してください。`,
              });
            }
            if (seenKeys.has(def.key)) {
              diagnostics.push({
                code: "ac-duplicate",
                severity: "invalid",
                field: "保全条件・受入条件（AC）",
                location: def.displayId,
                message: `保全条件 ID「${def.displayId}」が重複定義されています。`,
                hint: "重複した AC ID を一意の番号へ整理してください。",
              });
            } else {
              seenKeys.add(def.key);
              definedAcKeys.add(def.key);
              definedAcIds.push(def.displayId);
            }
          }
        }

        const exemptionLines = nonEmptyContentLines(getSectionsByKey(sections, "inv_t1_exemption"));
        const invLines = nonEmptyContentLines(getSectionsByKey(sections, "inv_assessment"));
        const hasInvT1ExemptionInInv = invLines.some(
          (l) => /\bINV-T1\b/i.test(l.text) && /(?:免除|対象外)/.test(l.text),
        );
        if (exemptionLines.length === 0 && !hasInvT1ExemptionInInv) {
          diagnostics.push({
            code: "maintenance-exemption-missing",
            severity: "invalid",
            field: "反証テスト（INV-T1）免除理由",
            message: "保全型の反証テスト（INV-T1）免除根拠が記載されていません。",
            hint: "挙動不変であり認可・証跡・状態遷移に触れない根拠を明記してください。",
          });
        }

        checkOpenQuestions(getSectionsByKey(sections, "open_questions"), diagnostics);

        if (definedAcKeys.size > 0) {
          checkLocalAcReferences(sections, definitionBodyTexts, definedAcKeys, diagnostics);
        }
      }
    } else if (issueType === "feature_request") {
      // 要望段階: 実装単位の難易度や 12 INV・未決ゼロは要求せず、要望必須欄のみ確認する。
      if (nonEmptyContentLines(getSectionsByKey(sections, "actor_purpose")).length === 0) {
        diagnostics.push({
          code: "feature-background-missing",
          severity: "invalid",
          field: "背景・業務課題",
          message: "要望の背景・業務課題が記載されていません。",
          hint: "誰がどの業務場面で何に困っているかを記載してください。",
        });
      }
      if (nonEmptyContentLines(getSectionsByKey(sections, "proposal")).length === 0) {
        diagnostics.push({
          code: "feature-proposal-missing",
          severity: "invalid",
          field: "実現したいこと",
          message: "実現したいこと（利用者・業務視点）が記載されていません。",
          hint: "利用者や運用担当者ができるようになることを記載してください。",
        });
      }
      if (nonEmptyContentLines(getSectionsByKey(sections, "acceptance_criteria")).length === 0) {
        diagnostics.push({
          code: "feature-acceptance-missing",
          severity: "invalid",
          field: "受入条件",
          message: "要望段階の受入条件が記載されていません。",
          hint: "現時点の期待結果を受入条件欄に記載してください。",
        });
      }
    }
  }

  // 4.5. 主要セクション見出しの重複検出（矛盾の芽があるため人照合へ返す）
  if (!isLegacyBody && sections.length > 0) {
    for (const { key, label } of UNIQUE_SECTION_KEYS) {
      const matched = getSectionsByKey(sections, key);
      if (matched.length > 1) {
        diagnostics.push({
          code: "duplicate-section",
          severity: "unknown",
          field: label,
          location: matched.map((s) => `${s.lineNumber}行`).join(", "),
          message: `「${label}」に該当する見出しが複数（${matched.length}件）存在するため、矛盾がないか人による確認が必要です。`,
          hint: "重複している見出しを 1 つに統合してから再検査してください。",
        });
      }
    }
  }

  // 5. 難易度ラベル・見積もり・根拠および high の調査コメント・分割判定
  let complexityLabels: string[] = [];
  if (issueType === "feature_request") {
    if (Array.isArray(input.labels)) {
      complexityLabels = extractNormalizedComplexityLabels(input.labels);
      if (complexityLabels.length > 0) {
        diagnostics.push({
          code: "feature-request-has-complexity-label",
          severity: "invalid",
          field: "labels",
          location: complexityLabels.join(", "),
          message: "要望段階の Issue に実装単位の難易度ラベルが付与されています。",
          hint: "要望段階では complexity:* を付けず、実装用 Issue へ変換してから付与してください。",
        });
      }
    }
  } else if (scope === "parent") {
    if (Array.isArray(input.labels)) {
      complexityLabels = extractNormalizedComplexityLabels(input.labels);
      if (complexityLabels.length > 0) {
        diagnostics.push({
          code: "parent-has-complexity-label",
          severity: "invalid",
          field: "labels",
          location: complexityLabels.join(", "),
          message: "親 Issue に実装単位の難易度ラベル（complexity:*）が付与されています。",
          hint: "親 Issue には complexity:* を付けず、各サブ Issue に個別に付与してください。",
        });
      }
    }
  } else if (scope === "implementation") {
    complexityLabels = checkImplementationComplexity(
      input,
      bodyLines,
      sections,
      isLegacyBody,
      diagnostics,
    );
  }

  return buildResult(issueType, scope, definedAcIds, complexityLabels, diagnostics);
}

function buildResult(
  issueType: IssueType | null,
  scope: IssueScope | null,
  definedAcIds: string[],
  complexityLabels: string[],
  diagnostics: ReadinessDiagnostic[],
): ReadinessResult {
  const invalidCount = diagnostics.filter((d) => d.severity === "invalid").length;
  const unknownCount = diagnostics.filter((d) => d.severity === "unknown").length;
  const status: ReadinessStatus =
    invalidCount > 0 ? "invalid" : unknownCount > 0 ? "unknown" : "pass";

  return {
    status,
    canProceedToHumanReview: status === "pass",
    summary: {
      issueType,
      scope,
      definedAcIds,
      complexityLabels,
      invalidCount,
      unknownCount,
    },
    diagnostics,
    advisory: ADVISORY_TEXT,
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
