"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { MedicationUsageCategory, MedicationUsageHistoryItem } from "../schemas";
import { usePatientMedicationUsageHistory } from "../useMedicationHistory";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";

const CATEGORY_LABELS: Record<MedicationUsageCategory, string> = {
  dispensed: "調剤薬",
  concomitant: "併用薬",
  otc: "OTC",
};

function dosageText(item: MedicationUsageHistoryItem): string {
  return [item.dosage ?? "", item.dose_per_time ?? "", item.frequency_per_day ?? ""]
    .filter((value) => value.trim().length > 0)
    .join(" ");
}

/** 使用薬剤履歴（閲覧専用）。調剤薬・確定時スナップショット併用薬・薬歴併用薬/OTC欄を項目単位で表示する。 */
export function PatientMedicationUsageHistoryPanel({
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
  const [page, setPage] = useState(1);
  const query = usePatientMedicationUsageHistory(
    storeId,
    patientRef,
    page,
    enabled,
    userId,
    sessionRevision,
  );
  const data = query.data;

  if (query.isLoading || (enabled && data === undefined)) {
    return <Spinner size="md" label="使用薬剤履歴を読み込み中…" showLabel />;
  }
  if (query.error || !data) {
    return (
      <>
        <Alert tone="error" role="alert" action={<Button onClick={query.refetch}>再試行</Button>}>
          {query.errorMessage ?? "使用薬剤履歴を取得できませんでした。"}
        </Alert>
        {page > 1 && (
          <div {...stylex.props(styles.actions)}>
            <Button variant="text" onClick={() => setPage((current) => Math.max(1, current - 1))}>
              前のページへ
            </Button>
          </div>
        )}
      </>
    );
  }
  if (data.total_count === 0) {
    return (
      <>
        <h2 {...stylex.props(styles.panelTitle)}>使用薬剤履歴</h2>
        <p {...stylex.props(styles.mutedText)}>使用薬剤履歴はありません。</p>
        {page > 1 && (
          <div {...stylex.props(styles.actions)}>
            <Button variant="text" onClick={() => setPage((current) => Math.max(1, current - 1))}>
              前のページへ
            </Button>
          </div>
        )}
      </>
    );
  }

  // 同一受付・同一内容の項目が重複しても行キーが衝突しないよう出現回数を付ける。
  const keyCounts = new Map<string, number>();
  const rows = data.items.map((item) => {
    const base = [
      item.event_ref,
      item.source,
      item.category,
      item.medication_name,
      item.note_field_name,
      item.dosage,
      item.dose_per_time,
      item.frequency_per_day,
      item.days,
      item.store_id,
    ].join(":");
    const occurrence = (keyCounts.get(base) ?? 0) + 1;
    keyCounts.set(base, occurrence);
    return { item, key: `${base}:${occurrence}` };
  });

  const summaries = data.summaries ?? [];

  return (
    <>
      <h2 {...stylex.props(styles.panelTitle)}>使用薬剤履歴</h2>
      {summaries.length > 0 && (
        <section aria-labelledby="usage-summary-heading">
          <h3 id="usage-summary-heading" {...stylex.props(styles.panelTitle)}>
            薬品別サマリー
          </h3>
          <div {...stylex.props(styles.matrixScroller)}>
            <table {...stylex.props(styles.dataTable)} aria-label="薬品別サマリー">
              <thead>
                <tr>
                  <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                    区分
                  </th>
                  <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                    薬剤名
                  </th>
                  <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                    処方回数
                  </th>
                  <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                    初回処方日
                  </th>
                  <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                    最終処方日
                  </th>
                </tr>
              </thead>
              <tbody>
                {summaries.map((summary) => (
                  <tr key={`${summary.category}:${summary.medication_name}`}>
                    <td {...stylex.props(styles.dataTableCell)}>
                      {CATEGORY_LABELS[summary.category]}
                    </td>
                    <td {...stylex.props(styles.dataTableCell)}>
                      <span {...stylex.props(styles.plainText)}>{summary.medication_name}</span>
                    </td>
                    <td {...stylex.props(styles.dataTableCell)}>{summary.prescription_count}回</td>
                    <td {...stylex.props(styles.dataTableCell)}>{summary.first_prescribed_date}</td>
                    <td {...stylex.props(styles.dataTableCell)}>{summary.last_prescribed_date}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <p {...stylex.props(styles.mutedText)}>
        全{data.total_count}件中 {data.items.length}件を表示しています。
      </p>
      <div {...stylex.props(styles.matrixScroller)}>
        <table {...stylex.props(styles.dataTable)} aria-label="使用薬剤履歴">
          <thead>
            <tr>
              <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                記録日
              </th>
              <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                区分
              </th>
              <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                薬剤名
              </th>
              <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                用法・用量
              </th>
              <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                服用期間
              </th>
              <th {...stylex.props(styles.dataTableHeaderCell)} scope="col">
                記録元店舗名
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map(({ item, key }) => (
              <tr key={key}>
                <td {...stylex.props(styles.dataTableCell)}>{item.recorded_date}</td>
                <td {...stylex.props(styles.dataTableCell)}>{CATEGORY_LABELS[item.category]}</td>
                <td {...stylex.props(styles.dataTableCell)}>
                  <span {...stylex.props(styles.plainText)}>{item.medication_name}</span>
                </td>
                <td {...stylex.props(styles.dataTableCell)}>{dosageText(item)}</td>
                <td {...stylex.props(styles.dataTableCell)}>{item.days}</td>
                <td {...stylex.props(styles.dataTableCell)}>{item.store_name}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {page > 1 && (
        <div {...stylex.props(styles.actions)}>
          <Button variant="text" onClick={() => setPage((current) => Math.max(1, current - 1))}>
            前のページへ
          </Button>
        </div>
      )}
      {data.has_next && (
        <div {...stylex.props(styles.actions)}>
          <Button variant="text" onClick={() => setPage((current) => current + 1)}>
            次のページへ
          </Button>
        </div>
      )}
    </>
  );
}
