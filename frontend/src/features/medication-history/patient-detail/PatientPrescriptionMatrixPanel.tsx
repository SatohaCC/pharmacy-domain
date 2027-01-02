"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { PrescriptionMatrixCell } from "../schemas";
import { usePatientPrescriptionMatrix } from "../useMedicationHistory";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";
import { resolvePrescriptionCellDisplay } from "./prescriptionMatrixLogic";

function cellDisplay(cell: PrescriptionMatrixCell | null) {
  if (cell === null) return resolvePrescriptionCellDisplay(null);
  return resolvePrescriptionCellDisplay({ ...cell, previous: cell.previous ?? null });
}

/**
 * 過去処方マトリクス（閲覧専用）。
 * 最大3列で左が古く右端が最新（固定）。「前へ」で左2列を過去へ遡り「次へ」で戻す。
 * 行は用法ごとにグループ化し、直前回から値が変わったセルは変更バッジで示す。
 */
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
  // 店舗・患者の切替時は親の key により再マウントされ、遡行位置は初期位置へ戻る。
  const [offset, setOffset] = useState(0);

  const query = usePatientPrescriptionMatrix(
    storeId,
    patientRef,
    enabled,
    userId,
    sessionRevision,
    offset,
  );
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
  // 空状態でも遡行可否（has_older / has_newer）に応じてナビゲーションを使えるようにする。
  // APIは範囲外のoffsetをクランプするため、要求値ではなくレスポンスのdata.offsetを基準に遷移先を決める。
  const navigation = (
    <div {...stylex.props(styles.actions)}>
      <Button variant="text" disabled={!data.has_older} onClick={() => setOffset(data.offset + 1)}>
        前へ
      </Button>
      <Button
        variant="text"
        disabled={!data.has_newer}
        onClick={() => setOffset(Math.max(0, data.offset - 1))}
      >
        次へ
      </Button>
    </div>
  );
  const rowCount = data.groups.reduce((total, group) => total + group.rows.length, 0);
  if (data.columns.length === 0 || rowCount === 0) {
    return (
      <>
        <h2 {...stylex.props(styles.panelTitle)}>過去処方マトリクス</h2>
        {navigation}
        <p {...stylex.props(styles.mutedText)}>確定済みの処方はありません。</p>
      </>
    );
  }

  // 縞模様はグループ見出し行を除くデータ行の通し番号（0始まりの奇数行）で決める。
  const groupRowStarts: number[] = [];
  let nextRowIndex = 0;
  for (const group of data.groups) {
    groupRowStarts.push(nextRowIndex);
    nextRowIndex += group.rows.length;
  }

  return (
    <>
      <h2 {...stylex.props(styles.panelTitle)}>過去処方マトリクス</h2>
      {navigation}
      <div {...stylex.props(styles.matrixScroller)}>
        <table {...stylex.props(styles.matrixTable)} aria-label="過去処方マトリクス">
          <thead>
            <tr>
              <th
                {...stylex.props(styles.matrixHeaderCell, styles.matrixDrugHeaderCell)}
                scope="col"
              >
                薬剤名
              </th>
              {data.columns.map((column) => (
                <th
                  key={column.event_ref}
                  data-latest={column.is_latest ? "true" : undefined}
                  {...stylex.props(
                    styles.matrixHeaderCell,
                    column.is_latest && styles.matrixHeaderCellLatest,
                  )}
                  scope="col"
                >
                  <span data-matrix-header-line="true" {...stylex.props(styles.matrixHeaderLine)}>
                    {column.prescription_date}
                  </span>
                  <span data-matrix-header-line="true" {...stylex.props(styles.matrixHeaderLine)}>
                    {column.store_name}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {data.groups.flatMap((group, groupIndex) => [
              <tr key={`group-${group.usage_label}`} data-matrix-group-header="true">
                <th
                  colSpan={data.columns.length + 1}
                  {...stylex.props(styles.matrixGroupHeaderCell)}
                  scope="rowgroup"
                >
                  {group.usage_label}
                </th>
              </tr>,
              ...group.rows.map((row, rowIndex) => {
                const striped = ((groupRowStarts[groupIndex] ?? 0) + rowIndex) % 2 === 1;
                return (
                  <tr
                    key={`${group.usage_label}:${row.medication_name}`}
                    data-striped={striped ? "true" : "false"}
                    {...stylex.props(striped && styles.matrixRowStriped)}
                  >
                    <th {...stylex.props(styles.matrixRowHeader)} scope="row">
                      {row.medication_name}
                    </th>
                    {row.cells.map((cell, index) => {
                      const column = data.columns[index];
                      const display = cellDisplay(cell);
                      return (
                        <td
                          key={column?.event_ref ?? index}
                          data-latest={column?.is_latest ? "true" : undefined}
                          {...stylex.props(
                            styles.matrixCell,
                            column?.is_latest && styles.matrixCellLatest,
                          )}
                        >
                          {display.kind === "changed" ? (
                            <span
                              data-change-badge="true"
                              {...stylex.props(styles.matrixChangeBadge)}
                            >
                              <s>{display.previousText}</s> ➔ {display.currentText}
                            </span>
                          ) : (
                            display.text
                          )}
                        </td>
                      );
                    })}
                  </tr>
                );
              }),
            ])}
          </tbody>
        </table>
      </div>
    </>
  );
}
