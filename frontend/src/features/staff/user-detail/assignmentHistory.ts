// 配属履歴タブで使う表示用モデルと、API の排他的な終了日（valid_to）を画面の
// 「最終在籍日」（末日を含む）に変換する純粋ロジック。
// API 応答型への変換は呼び出し側で行い、このモジュールは契約に依存しない。

/** 配属履歴の1行分の表示モデル。 */
export interface AssignmentHistoryEntry {
  id: string;
  storeId: string | null;
  storeName: string | null;
  category: string;
  /** 配属開始日（YYYY-MM-DD、含む）。 */
  validFrom: string;
  /** 配属終了日（YYYY-MM-DD、排他的）。無期限は null。 */
  validTo: string | null;
  /** 店舗譲渡などで切り詰められた実効終了日（排他的）。無い場合は validTo を使う。 */
  effectiveValidTo: string | null;
  cancelled: boolean;
  revisionCount: number;
}

/** 管理薬剤師就任歴の1行分の表示モデル（読み取り専用）。 */
export interface AssignmentAppointmentEntry {
  id: string;
  storeId: string;
  storeName: string | null;
  validFrom: string;
  /** 就任終了日（YYYY-MM-DD、排他的）。無期限は null。 */
  validTo: string | null;
}

/** 配属の改訂履歴の1版分の表示モデル。 */
export interface AssignmentRevisionEntry {
  id: string;
  recordedAt: string;
  recordedBy: string | null;
  storeName: string | null;
  category: string;
  validFrom: string;
  /** 配属終了日（YYYY-MM-DD、排他的）。無期限は null。 */
  validTo: string | null;
  cancelled: boolean;
}

export type AssignmentStatus = "active" | "scheduled" | "ended" | "cancelled";

export type AssignmentStatusFilter = "all" | AssignmentStatus;

export type AssignmentSortOrder = "desc" | "asc";

const DATE_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/;

function parseDateParts(value: string): { year: number; month: number; day: number } | null {
  const match = DATE_PATTERN.exec(value);
  if (!match) return null;
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) return null;
  return { year, month, day };
}

function formatDateParts(year: number, month: number, day: number): string {
  const y = String(year).padStart(4, "0");
  const m = String(month).padStart(2, "0");
  const d = String(day).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

/** YYYY-MM-DD 文字列へ日数を加える。不正な日付文字列は null を返す。 */
export function addDaysToDateString(value: string, days: number): string | null {
  const parts = parseDateParts(value);
  if (!parts) return null;
  const date = new Date(Date.UTC(parts.year, parts.month - 1, parts.day));
  // 実在しない日付（2月30日や00〜99年の解釈ずれ）は Date.UTC が繰り上げてしまうため往復で検証する。
  if (
    date.getUTCFullYear() !== parts.year ||
    date.getUTCMonth() + 1 !== parts.month ||
    date.getUTCDate() !== parts.day
  ) {
    return null;
  }
  date.setUTCDate(date.getUTCDate() + days);
  return formatDateParts(date.getUTCFullYear(), date.getUTCMonth() + 1, date.getUTCDate());
}

/** API の排他的な終了日（valid_to）から画面表示用の最終在籍日を求める。 */
export function exclusiveToLastDay(exclusiveEnd: string | null): string | null {
  if (exclusiveEnd === null) return null;
  return addDaysToDateString(exclusiveEnd, -1);
}

/** 画面の最終在籍日から API へ送る排他的な終了日（valid_to）を求める。 */
export function lastDayToExclusive(lastDay: string | null): string | null {
  if (lastDay === null) return null;
  return addDaysToDateString(lastDay, 1);
}

/** 状態判定と期間表示に使う実効終了日（排他的）。譲渡で切り詰められた日を優先する。 */
export function effectiveEndExclusive(entry: AssignmentHistoryEntry): string | null {
  return entry.effectiveValidTo ?? entry.validTo;
}

/**
 * 開始日と排他的な終了日から表示用の期間文字列を求める。
 * 終了日なしは「無期限」、不正な終了日は「不明」、
 * 実効終了が開始日以前で期間を持たない場合は「—」とする。
 */
export function formatValidityPeriod(validFrom: string, exclusiveEnd: string | null): string {
  if (exclusiveEnd === null) return `${validFrom} ～ 無期限`;
  const lastDay = exclusiveToLastDay(exclusiveEnd);
  if (lastDay === null) return `${validFrom} ～ 不明`;
  if (lastDay < validFrom) return "—";
  return `${validFrom} ～ ${lastDay}`;
}

/** 基準日時点の配属状態を求める。取消済みは期間より優先して判定する。 */
export function getAssignmentStatus(
  entry: AssignmentHistoryEntry,
  today: string,
): AssignmentStatus {
  if (entry.cancelled) return "cancelled";
  if (today < entry.validFrom) return "scheduled";
  const end = effectiveEndExclusive(entry);
  if (end !== null && today >= end) return "ended";
  return "active";
}

export const ASSIGNMENT_STATUS_LABELS: Record<AssignmentStatus, string> = {
  active: "配属中",
  scheduled: "予定",
  ended: "終了",
  cancelled: "取消済み",
};

/**
 * 配属区分の表示名。未知の区分はそのまま表示する。
 * 表示名は既存の店舗配属管理セクション（UserStoreAssignmentManageSection）とそろえている。
 */
export function formatAssignmentCategory(category: string): string {
  switch (category) {
    case "regular":
      return "通常配属";
    case "support":
      return "応援";
    case "intern":
      return "実習";
    case "other":
      return "その他";
    default:
      return category;
  }
}

/**
 * 在籍期間の表示文字列を求める。
 * 開始月から最終在籍月までの暦月数を数え、12か月以上は「N年Mヶ月」とする。
 * 終了日が無い場合と、実効終了が開始日以前で在籍期間を持たない場合は null。
 */
export function formatAssignmentDuration(entry: AssignmentHistoryEntry): string | null {
  const end = effectiveEndExclusive(entry);
  if (end === null) return null;
  const lastDay = exclusiveToLastDay(end);
  if (lastDay === null || lastDay < entry.validFrom) return null;
  const start = parseDateParts(entry.validFrom);
  const last = parseDateParts(lastDay);
  if (!start || !last) return null;
  const months = (last.year - start.year) * 12 + (last.month - start.month) + 1;
  const years = Math.floor(months / 12);
  const restMonths = months % 12;
  return years > 0 ? `${years}年${restMonths}ヶ月` : `${restMonths}ヶ月`;
}

/** 状態別の件数を数える。取消済みは他の状態に数えない。 */
export function countAssignmentsByStatus(
  entries: readonly AssignmentHistoryEntry[],
  today: string,
): Record<AssignmentStatus, number> {
  const counts: Record<AssignmentStatus, number> = {
    active: 0,
    scheduled: 0,
    ended: 0,
    cancelled: 0,
  };
  for (const entry of entries) {
    counts[getAssignmentStatus(entry, today)] += 1;
  }
  return counts;
}

/** 状態フィルタと取消済み表示の切り替えを適用する。 */
export function filterAssignments(
  entries: readonly AssignmentHistoryEntry[],
  filter: AssignmentStatusFilter,
  includeCancelled: boolean,
  today: string,
): AssignmentHistoryEntry[] {
  return entries.filter((entry) => {
    if (entry.cancelled && !includeCancelled) return false;
    if (filter === "all") return true;
    return getAssignmentStatus(entry, today) === filter;
  });
}

/** 開始日の新しい順（desc）または古い順（asc）に並べる。入力は変更しない。 */
export function sortAssignments(
  entries: readonly AssignmentHistoryEntry[],
  order: AssignmentSortOrder,
): AssignmentHistoryEntry[] {
  const direction = order === "desc" ? -1 : 1;
  return [...entries].sort((a, b) => {
    if (a.validFrom !== b.validFrom) return a.validFrom < b.validFrom ? -direction : direction;
    if (a.id !== b.id) return a.id < b.id ? -direction : direction;
    return 0;
  });
}
