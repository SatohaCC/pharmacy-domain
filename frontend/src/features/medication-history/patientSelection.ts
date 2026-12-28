const SELECTION_KEY = "pharmacy.medicationHistory.selectedPatient";

/** ページ遷移に必要な選択をタブ内で受け渡す。 */
export function savePatientSelection(userId: string, storeId: string, patientId: string) {
  sessionStorage.setItem(SELECTION_KEY, JSON.stringify({ userId, storeId, patientId }));
}

/** 患者選択を一度だけ読み取り、別の職員や店舗での再利用を防ぐ。 */
export function consumePatientSelection(userId: string, storeId: string): string | null {
  try {
    const raw = sessionStorage.getItem(SELECTION_KEY);
    if (!raw) return null;
    sessionStorage.removeItem(SELECTION_KEY);
    const selection = JSON.parse(raw) as Record<string, unknown> | null;
    if (
      selection?.userId === userId &&
      selection.storeId === storeId &&
      typeof selection.patientId === "string" &&
      selection.patientId.length > 0 &&
      selection.patientId.length <= 128
    ) {
      return selection.patientId;
    }
  } catch {
    // タブ内ストレージが利用できない場合も、薬歴業務の通常入口は使える。
  }
  return null;
}
