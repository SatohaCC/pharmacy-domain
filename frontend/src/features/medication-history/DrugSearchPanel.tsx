"use client";

import * as stylex from "@stylexjs/stylex";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { tokens } from "../../shared/styles/tokens.stylex";
import { formatDateTimeJst } from "./PatientSearchPanel";
import type { DrugMatchCategory, DrugSearchItem, DrugSearchResult } from "./schemas";
import { formatPatientSex } from "./TodaysPatientsPanel";

const styles = stylex.create({
  section: {
    marginTop: 16,
    marginBottom: 24,
    display: "grid",
    gap: 12,
  },
  heading: {
    margin: 0,
    fontSize: 18,
    color: tokens.onSurface,
  },
  form: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "flex-end",
    gap: 12,
  },
  nameField: {
    minWidth: 220,
    flexGrow: 1,
    maxWidth: 320,
  },
  dateField: {
    width: 170,
  },
  selectField: {
    width: 180,
  },
  tableWrap: {
    overflowX: "auto",
  },
  table: {
    width: "100%",
    borderCollapse: "collapse",
    fontSize: 14,
  },
  th: {
    textAlign: "left",
    padding: "8px 10px",
    borderBottomWidth: 1,
    borderBottomStyle: "solid",
    borderBottomColor: tokens.outlineVariant,
    color: tokens.onSurfaceVariant,
    whiteSpace: "nowrap",
  },
  td: {
    padding: "8px 10px",
    borderBottomWidth: 1,
    borderBottomStyle: "solid",
    borderBottomColor: tokens.outlineVariant,
    color: tokens.onSurface,
    verticalAlign: "middle",
  },
  nameBlock: {
    display: "grid",
    gap: 2,
  },
  subText: {
    fontSize: 12,
    color: tokens.onSurfaceVariant,
  },
  pagination: {
    display: "flex",
    alignItems: "center",
    gap: 12,
  },
});

function formatMatchCategory(category: DrugMatchCategory): string {
  if (category === "dispensed") return "処方・調剤";
  if (category === "profile_concomitant") return "頭書き併用薬";
  return "薬歴内併用薬・OTC";
}

function matchCategoryTone(category: DrugMatchCategory): "neutral" | "success" | "danger" {
  if (category === "dispensed") return "success";
  return "neutral";
}

export interface DrugSearchPanelProps {
  stores: readonly { id: string; label: string }[];
  query: string;
  startDate: string;
  endDate: string;
  scopeStoreId: string;
  page: number;
  validationError: string | null;
  data: DrugSearchResult | undefined;
  hasSearched: boolean;
  isLoading: boolean;
  errorMessage: string | null;
  selectedEventId: string | null;
  selectedPatientId: string | null;
  disabled: boolean;
  onQueryChange: (value: string) => void;
  onStartDateChange: (value: string) => void;
  onEndDateChange: (value: string) => void;
  onScopeStoreIdChange: (value: string) => void;
  onPageChange: (nextPage: number) => void;
  onSubmitSearch: () => void;
  onSelectItem: (item: DrugSearchItem) => void;
}

/** 薬品名（販売名・一般名・成分名）で処方・調剤／頭書き併用薬／薬歴内併用薬・OTC を横断検索するパネル。 */
export function DrugSearchPanel({
  stores,
  query,
  startDate,
  endDate,
  scopeStoreId,
  page,
  validationError,
  data,
  hasSearched,
  isLoading,
  errorMessage,
  selectedEventId,
  selectedPatientId,
  disabled,
  onQueryChange,
  onStartDateChange,
  onEndDateChange,
  onScopeStoreIdChange,
  onPageChange,
  onSubmitSearch,
  onSelectItem,
}: DrugSearchPanelProps) {
  const storeItems = [
    { value: "all", label: "閲覧可能な全店舗" },
    ...stores.map((candidate) => ({ value: candidate.id, label: candidate.label })),
  ];

  return (
    <section {...stylex.props(styles.section)} aria-label="薬品名検索">
      <h2 {...stylex.props(styles.heading)}>薬品名検索</h2>
      <form
        aria-label="薬品名検索"
        {...stylex.props(styles.form)}
        onSubmit={(event) => {
          event.preventDefault();
          if (disabled) return;
          onSubmitSearch();
        }}
      >
        <div {...stylex.props(styles.nameField)}>
          <TextField
            label="薬品名（販売名・一般名・成分名）"
            value={query}
            maxLength={200}
            disabled={disabled}
            onValueChange={onQueryChange}
          />
        </div>
        <div {...stylex.props(styles.dateField)}>
          <TextField
            label="開始日"
            type="date"
            value={startDate}
            disabled={disabled}
            onValueChange={onStartDateChange}
          />
        </div>
        <div {...stylex.props(styles.dateField)}>
          <TextField
            label="終了日"
            type="date"
            value={endDate}
            disabled={disabled}
            onValueChange={onEndDateChange}
          />
        </div>
        <div {...stylex.props(styles.selectField)}>
          <Select
            label="検索対象店舗"
            items={storeItems}
            value={scopeStoreId}
            disabled={disabled}
            onValueChange={(value) => {
              onScopeStoreIdChange(value ?? "all");
            }}
          />
        </div>
        <Button type="submit" disabled={disabled}>
          薬品名で検索
        </Button>
      </form>

      {validationError ? (
        <Alert tone="error" role="alert">
          {validationError}
        </Alert>
      ) : null}
      {errorMessage ? (
        <Alert tone="error" role="alert">
          {errorMessage}
        </Alert>
      ) : null}
      {isLoading ? <Spinner size="md" label="薬品名で検索中…" showLabel /> : null}
      {!isLoading && !errorMessage && hasSearched && data && data.items.length === 0 ? (
        <p>該当する患者・薬歴が見つかりませんでした。</p>
      ) : null}
      {!isLoading && !errorMessage && data && data.items.length > 0 ? (
        <>
          <p>{data.total_count}件</p>
          <div {...stylex.props(styles.tableWrap)}>
            <table {...stylex.props(styles.table)}>
              <thead>
                <tr>
                  <th {...stylex.props(styles.th)}>氏名（漢字・カナ）</th>
                  <th {...stylex.props(styles.th)}>生年月日</th>
                  <th {...stylex.props(styles.th)}>年齢</th>
                  <th {...stylex.props(styles.th)}>性別</th>
                  <th {...stylex.props(styles.th)}>最終来局日</th>
                  <th {...stylex.props(styles.th)}>該当区分</th>
                  <th {...stylex.props(styles.th)}>該当薬品名</th>
                  <th {...stylex.props(styles.th)}>記録日時</th>
                  <th {...stylex.props(styles.th)}>記録元店舗</th>
                  <th {...stylex.props(styles.th)}>操作</th>
                </tr>
              </thead>
              <tbody>
                {data.items.map((item) => {
                  const patientLabel = item.patient.full_name || "氏名未登録";
                  const categoryLabel = formatMatchCategory(item.match_category);
                  const isSelected =
                    item.event_id !== null
                      ? item.event_id === selectedEventId
                      : item.patient_id === selectedPatientId && selectedEventId === null;
                  return (
                    <tr key={`${item.patient_id}-${item.match_category}-${item.event_id ?? "p"}`}>
                      <td {...stylex.props(styles.td)}>
                        <div {...stylex.props(styles.nameBlock)}>
                          <span>{patientLabel}</span>
                          <span {...stylex.props(styles.subText)}>
                            {item.patient.full_name_kana || "—"}
                          </span>
                        </div>
                      </td>
                      <td {...stylex.props(styles.td)}>{item.patient.birth_date ?? "—"}</td>
                      <td {...stylex.props(styles.td)}>
                        {item.patient.age !== null ? `${item.patient.age}歳` : "—"}
                      </td>
                      <td {...stylex.props(styles.td)}>{formatPatientSex(item.patient.sex)}</td>
                      <td {...stylex.props(styles.td)}>{item.patient.last_visit_date ?? "—"}</td>
                      <td {...stylex.props(styles.td)}>
                        <Badge tone={matchCategoryTone(item.match_category)}>{categoryLabel}</Badge>
                      </td>
                      <td {...stylex.props(styles.td)}>{item.matched_medication_name}</td>
                      <td {...stylex.props(styles.td)}>
                        {item.recorded_at
                          ? formatDateTimeJst(item.recorded_at)
                          : (item.recorded_date ?? "—")}
                      </td>
                      <td {...stylex.props(styles.td)}>{item.store_name || "—"}</td>
                      <td {...stylex.props(styles.td)}>
                        <Button
                          type="button"
                          disabled={disabled}
                          aria-pressed={isSelected}
                          aria-label={`${patientLabel}（${categoryLabel}）の薬歴を開く`}
                          onClick={() => onSelectItem(item)}
                        >
                          薬歴を開く
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          {data.total_count > data.page_size ? (
            <div {...stylex.props(styles.pagination)}>
              <Button
                type="button"
                disabled={disabled || page <= 1}
                onClick={() => onPageChange(page - 1)}
              >
                前へ
              </Button>
              <span>{page}ページ</span>
              <Button
                type="button"
                disabled={disabled || !data.has_next}
                onClick={() => onPageChange(page + 1)}
              >
                次へ
              </Button>
            </div>
          ) : null}
        </>
      ) : null}
    </section>
  );
}
