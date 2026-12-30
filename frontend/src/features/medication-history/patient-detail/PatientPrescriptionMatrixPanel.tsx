"use client";

import * as stylex from "@stylexjs/stylex";
import { Alert } from "@/shared/ui/alert/Alert";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { PrescriptionMatrixCell } from "../schemas";
import { usePatientPrescriptionMatrix } from "../useMedicationHistory";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";

function cellText(cell: PrescriptionMatrixCell | null): string {
  if (cell === null) return "";
  return [cell.dosage, cell.dose_per_time, cell.frequency_per_day, cell.days]
    .filter((value) => value.trim().length > 0)
    .join(" ");
}

/** 過去処方マトリクス（閲覧専用）。列は左端が最新、行は薬剤名昇順で表示する。 */
export function PatientPrescriptionMatrixPanel({
  storeId,
  patientRef,
  userId,
  sessionRevision,
  enabled,
}: {
  storeId: string;
  patientRef: string;
  userId: string;
  sessionRevision: string;
  enabled: boolean;
}) {
  const query = usePatientPrescriptionMatrix(storeId, patientRef, enabled, userId, sessionRevision);
  const data = query.data;

  if (query.isLoading || (enabled && data === undefined)) {
    return <Spinner size="md" label="過去処方マトリクスを読み込み中…" showLabel />;
  }
  if (query.error || !data) {
    return (
      <Alert tone="error" role="alert">
        {query.errorMessage ?? "過去処方マトリクスを取得できませんでした。"}
      </Alert>
    );
  }
  if (data.columns.length === 0 || data.rows.length === 0) {
    return (
      <>
        <h2 {...stylex.props(styles.panelTitle)}>過去処方マトリクス</h2>
        <p {...stylex.props(styles.mutedText)}>確定済みの処方はありません。</p>
      </>
    );
  }

  return (
    <>
      <h2 {...stylex.props(styles.panelTitle)}>過去処方マトリクス</h2>
      {data.has_more && (
        <p {...stylex.props(styles.mutedText)}>
          直近50件を超える確定済み処方があるため、直近50件のみ表示しています（全{" "}
          {data.total_confirmed_count}件中 {data.columns.length}件を表示）。
        </p>
      )}
      <div {...stylex.props(styles.matrixScroller)}>
        <table {...stylex.props(styles.matrixTable)} aria-label="過去処方マトリクス">
          <thead>
            <tr>
              <th {...stylex.props(styles.matrixHeaderCell)} scope="col">
                薬剤名
              </th>
              {data.columns.map((column) => (
                <th key={column.event_ref} {...stylex.props(styles.matrixHeaderCell)} scope="col">
                  <span>{column.prescription_date}</span> <span>{column.store_name}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.rows.map((row) => (
              <tr key={row.medication_name}>
                <th {...stylex.props(styles.matrixRowHeader)} scope="row">
                  {row.medication_name}
                </th>
                {row.cells.map((cell, index) => (
                  <td
                    key={data.columns[index]?.event_ref ?? index}
                    {...stylex.props(styles.matrixCell)}
                  >
                    {cellText(cell)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
