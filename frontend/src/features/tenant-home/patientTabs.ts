export const MAX_PATIENT_DETAIL_TABS = 5;

/** 患者詳細タブで保持する薬歴下書き（問診・薬歴入力）の状態。 */
export interface PatientTabDraft {
  eventId: string;
  eventStoreId: string;
  version: number;
  savedEntries: Record<string, string>;
  draftEntries: Record<string, string>;
}

/** 画面セッション内のメモリ上でのみ保持する患者詳細タブ情報。 */
export interface PatientDetailTabSession {
  patientRef: string;
  storeId: string;
  label: string;
  receptionId: string | null;
  activeDetailTab: string;
  draft: PatientTabDraft | null;
  saveError: string | null;
}

export type OpenPatientTabResult =
  { ok: true; href: string; reused: boolean } | { ok: false; reason: "limit" | "invalid" };

/** 薬歴下書きに保存前と異なる未保存変更があるかを判定する。 */
export function hasDraftChanges(draft: PatientTabDraft | null): boolean {
  if (!draft) return false;
  const keys = new Set([...Object.keys(draft.savedEntries), ...Object.keys(draft.draftEntries)]);
  for (const key of keys) {
    if ((draft.draftEntries[key] ?? "") !== (draft.savedEntries[key] ?? "")) {
      return true;
    }
  }
  return false;
}

/** タブ情報から患者詳細画面の URL パス（クエリ付き）を生成する。 */
export function buildPatientDetailTabHref(tab: {
  patientRef: string;
  storeId: string;
  receptionId?: string | null;
}): string {
  const params = new URLSearchParams({ storeId: tab.storeId });
  if (tab.receptionId) {
    params.set("receptionId", tab.receptionId);
  }
  return `/tenant/patients/${encodeURIComponent(tab.patientRef)}?${params.toString()}`;
}

/** 患者識別子で既存タブを検索し、重複させずに追加または更新する。上限超過時は追加しない。 */
export function upsertPatientTab(
  tabs: readonly PatientDetailTabSession[],
  input: {
    patientRef: string;
    storeId: string;
    label: string;
    receptionId?: string | null;
  },
):
  | { ok: true; tabs: PatientDetailTabSession[]; tab: PatientDetailTabSession; reused: boolean }
  | { ok: false; reason: "limit" | "invalid" } {
  if (!input.patientRef || !input.storeId) {
    return { ok: false, reason: "invalid" };
  }
  const existingIndex = tabs.findIndex((tab) => tab.patientRef === input.patientRef);
  if (existingIndex !== -1) {
    const existing = tabs[existingIndex] as PatientDetailTabSession;
    const updated: PatientDetailTabSession = {
      ...existing,
      storeId: input.storeId,
      label: input.label || existing.label,
      receptionId: input.receptionId !== undefined ? input.receptionId : existing.receptionId,
    };
    const nextTabs = [...tabs];
    nextTabs[existingIndex] = updated;
    return { ok: true, tabs: nextTabs, tab: updated, reused: true };
  }
  if (tabs.length >= MAX_PATIENT_DETAIL_TABS) {
    return { ok: false, reason: "limit" };
  }
  const created: PatientDetailTabSession = {
    patientRef: input.patientRef,
    storeId: input.storeId,
    label: input.label || "氏名未登録",
    receptionId: input.receptionId ?? null,
    activeDetailTab: "timeline",
    draft: null,
    saveError: null,
  };
  return { ok: true, tabs: [...tabs, created], tab: created, reused: false };
}

/** 指定患者のタブを取り除いた配列を返す。 */
export function removePatientTab(
  tabs: readonly PatientDetailTabSession[],
  patientRef: string,
): PatientDetailTabSession[] {
  return tabs.filter((tab) => tab.patientRef !== patientRef);
}

/** pathname から患者詳細ルートの patientRef（デコード済み）を取り出す。 */
export function extractPatientRefFromPathname(pathname: string | null): string | null {
  if (!pathname) return null;
  const match = pathname.match(/^\/tenant\/patients\/([^/]+)$/);
  if (!match?.[1] || match[1] === "new") return null;
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return match[1];
  }
}

/** 通常の左クリック（修飾キーなし・未キャンセル）かどうかを判定する。 */
export function isPlainPrimaryClick(event: {
  button: number;
  metaKey: boolean;
  ctrlKey: boolean;
  shiftKey: boolean;
  altKey: boolean;
  defaultPrevented: boolean;
}): boolean {
  return (
    !event.defaultPrevented &&
    event.button === 0 &&
    !event.metaKey &&
    !event.ctrlKey &&
    !event.shiftKey &&
    !event.altKey
  );
}

/** href 文字列からクエリ・ハッシュを除いた pathname 部分を取り出す。 */
export function extractPathnameFromHref(href: string): string {
  const queryIndex = href.indexOf("?");
  const hashIndex = href.indexOf("#");
  let end = href.length;
  if (queryIndex !== -1 && queryIndex < end) end = queryIndex;
  if (hashIndex !== -1 && hashIndex < end) end = hashIndex;
  return href.slice(0, end);
}
