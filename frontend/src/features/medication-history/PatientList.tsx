"use client";

import * as stylex from "@stylexjs/stylex";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { patientListStyles as styles } from "./PatientList.styles";
import { PatientListFilterBar, type PatientListFilters } from "./PatientListFilterBar";
import { PatientListStatusBadges } from "./PatientListStatusBadges";
import {
  formatPatientListEventDateTime,
  formatPreviousPatientListEventDateTime,
} from "./patientListFormatting";
import type { PatientIdentity } from "./schemas";

export interface PatientListItem {
  patient_id: string;
  patient: Pick<PatientIdentity, "full_name" | "full_name_kana" | "birth_date" | "public_ref">;
  last_event_at: string | null;
  previous_event_at: string | null;
  own_store_record_count: number;
  has_unfinalized_entry: boolean;
  has_allergy_info: boolean;
  has_remaining_medication_note: boolean;
  has_ongoing_precaution?: boolean;
}

export interface PatientListData {
  items: readonly PatientListItem[];
  total_count: number;
  page: number;
  page_size: number;
  has_next: boolean;
  max_limit_reached: boolean;
}

export interface PatientListProps {
  filters: PatientListFilters;
  data: PatientListData | undefined;
  isLoading: boolean;
  errorMessage: string | null;
  now?: Date;
  onFiltersChange: (filters: PatientListFilters) => void;
  onRegister: () => void;
  onSelectPatient: (item: PatientListItem) => void;
  onPageChange: (page: number) => void;
}

const HEADERS = [
  "氏名",
  "フリガナ",
  "生年月日",
  "最終イベント日時",
  "前回イベント日時",
  "過去歴",
  "状態",
];
const COUNT_FORMATTER = new Intl.NumberFormat("ja-JP");

/** 渡された患者一覧を表示し、検索条件や利用者の選択を呼び出し元に伝える。 */
export function PatientList({
  filters,
  data,
  isLoading,
  errorMessage,
  now,
  onFiltersChange,
  onRegister,
  onSelectPatient,
  onPageChange,
}: PatientListProps) {
  const referenceTime = now ?? new Date();

  return (
    <section {...stylex.props(styles.section)} aria-label="患者一覧">
      <PatientListFilterBar
        filters={filters}
        onFiltersChange={onFiltersChange}
        onRegister={onRegister}
      />
      {errorMessage && (
        <Alert tone="error" role="alert">
          {errorMessage}
        </Alert>
      )}
      {!errorMessage && isLoading && <Spinner label="読み込み中…" showLabel />}
      {!errorMessage && !isLoading && data && (
        <>
          {data.max_limit_reached ? (
            <Alert tone="info">先頭1,000件まで表示しています。検索条件で絞り込んでください。</Alert>
          ) : (
            data.has_next && (
              <Alert tone="info">1ページ最大50件です。続きは次のページで表示します。</Alert>
            )
          )}
          {data.items.length === 0 ? (
            <p>患者が見つかりません。</p>
          ) : (
            <div {...stylex.props(styles.tableWrap)}>
              <table {...stylex.props(styles.table)} aria-label="患者検索結果">
                <thead>
                  <tr>
                    {HEADERS.map((header) => (
                      <th
                        key={header}
                        scope="col"
                        {...stylex.props(styles.cell, styles.columnHeader)}
                      >
                        {header}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((item) => (
                    <tr
                      key={item.patient_id}
                      {...stylex.props(styles.row)}
                      onClick={() => onSelectPatient(item)}
                    >
                      <td {...stylex.props(styles.cell)}>
                        <Button variant="text" style={styles.name}>
                          {item.patient.full_name || "氏名未登録"}
                        </Button>
                      </td>
                      <td {...stylex.props(styles.cell)}>{item.patient.full_name_kana || "—"}</td>
                      <td {...stylex.props(styles.cell)}>{item.patient.birth_date ?? "—"}</td>
                      <td {...stylex.props(styles.cell)}>
                        {formatPatientListEventDateTime(item.last_event_at, referenceTime)}
                      </td>
                      <td {...stylex.props(styles.cell)}>
                        {formatPreviousPatientListEventDateTime(
                          item.previous_event_at,
                          referenceTime,
                        )}
                      </td>
                      <td {...stylex.props(styles.cell)}>{item.own_store_record_count}件</td>
                      <td {...stylex.props(styles.cell)}>
                        <PatientListStatusBadges {...item} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {(data.items.length > 0 || data.page > 1) && (
            <nav {...stylex.props(styles.pagination)} aria-label="患者一覧のページ送り">
              {data.items.length > 0 && (
                <span>
                  {COUNT_FORMATTER.format(data.total_count)}件中{" "}
                  {COUNT_FORMATTER.format((data.page - 1) * data.page_size + 1)}〜
                  {COUNT_FORMATTER.format((data.page - 1) * data.page_size + data.items.length)}件
                </span>
              )}
              <Button
                variant="outlined"
                disabled={data.page <= 1}
                onClick={() => onPageChange(data.page - 1)}
              >
                前へ
              </Button>
              <Button
                variant="outlined"
                disabled={!data.has_next}
                onClick={() => onPageChange(data.page + 1)}
              >
                次へ
              </Button>
            </nav>
          )}
        </>
      )}
    </section>
  );
}
