/** 用法が空の調剤薬を分類する既定グループ名。 */
export const UNSPECIFIED_USAGE_LABEL = "用法未設定";

/** 過去処方マトリクスのセル比較用値（用量・1回量・回数・日数）。 */
export interface PrescriptionMatrixCellValue {
  dosage: string;
  dose_per_time: string;
  frequency_per_day: string;
  days: string;
}

/** 過去処方マトリクスの1セル（直前回比較用の値を含む）。 */
export interface PrescriptionMatrixCellLike extends PrescriptionMatrixCellValue {
  previous: PrescriptionMatrixCellValue | null;
}

/** 過去処方マトリクスのセル表示判定結果。 */
export type PrescriptionCellDisplay =
  | { kind: "empty"; text: "-" }
  | { kind: "unchanged"; text: string }
  | { kind: "changed"; previousText: string; currentText: string };

/** セルの用量・1回量・回数・日数を空白区切りで結合した表示文字列を返す（契約骨格）。 */
export function formatPrescriptionCellValue(_cell: PrescriptionMatrixCellValue | null): string {
  return "";
}

/** セルの直前回値と比較して空・通常・変更バッジの表示種別を判定する（契約骨格）。 */
export function resolvePrescriptionCellDisplay(
  _cell: PrescriptionMatrixCellLike | null,
): PrescriptionCellDisplay {
  return { kind: "unchanged", text: "" };
}
