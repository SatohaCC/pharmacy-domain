"use client";

import * as stylex from "@stylexjs/stylex";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { tokens } from "../../shared/styles/tokens.stylex";
import type { PatientSearchItem, PatientSearchResult, PatientSearchSexFilter } from "./schemas";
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
    width: 180,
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
});

const SEX_FILTER_ITEMS: readonly { value: PatientSearchSexFilter; label: string }[] = [
  { value: "all", label: "指定なし" },
  { value: "male", label: "男性" },
  { value: "female", label: "女性" },
  { value: "unknown", label: "未設定" },
];

/** 患者氏名検索の入力文字数判定に用いる正規化（NFKC・全空白除去）。 */
export function normalizePatientNameQuery(raw: string): string {
  return raw.normalize("NFKC").replace(/\s+/gu, "");
}

export function formatDateTimeJst(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat("ja-JP", {
    timeZone: "Asia/Tokyo",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(date);
}

export interface PatientSearchPanelProps {
  stores: readonly { id: string; label: string }[];
  query: string;
  birthDate: string;
  sex: PatientSearchSexFilter;
  scopeStoreId: string;
  validationError: string | null;
  data: PatientSearchResult | undefined;
  hasSearched: boolean;
  isLoading: boolean;
  errorMessage: string | null;
  selectedPatientId: string | null;
  disabled: boolean;
  onQueryChange: (value: string) => void;
  onBirthDateChange: (value: string) => void;
  onSexChange: (value: PatientSearchSexFilter) => void;
  onScopeStoreIdChange: (value: string) => void;
  onSubmitSearch: () => void;
  onSelectPatient: (item: PatientSearchItem) => void;
}

/** 内部患者IDを使わずに患者氏名（漢字・カナ）と補助条件で患者候補を検索・選択するパネル。 */
export function PatientSearchPanel({
  stores,
  query,
  birthDate,
  sex,
  scopeStoreId,
  validationError,
  data,
  hasSearched,
  isLoading,
  errorMessage,
  selectedPatientId,
  disabled,
  onQueryChange,
  onBirthDateChange,
  onSexChange,
  onScopeStoreIdChange,
  onSubmitSearch,
  onSelectPatient,
}: PatientSearchPanelProps) {
  const storeItems = [
    { value: "all", label: "閲覧可能な全店舗" },
    ...stores.map((candidate) => ({ value: candidate.id, label: candidate.label })),
  ];

  return (
    <section {...stylex.props(styles.section)} aria-label="患者氏名検索">
      <h2 {...stylex.props(styles.heading)}>患者氏名検索</h2>
      <form
        aria-label="患者氏名検索"
        {...stylex.props(styles.form)}
        onSubmit={(event) => {
          event.preventDefault();
          if (disabled) return;
          onSubmitSearch();
        }}
      >
        <div {...stylex.props(styles.nameField)}>
          <TextField
            label="患者氏名（漢字・カナ）"
            value={query}
            maxLength={200}
            disabled={disabled}
            onValueChange={onQueryChange}
          />
        </div>
        <div {...stylex.props(styles.dateField)}>
          <TextField
            label="生年月日（任意）"
            type="date"
            value={birthDate}
            disabled={disabled}
            onValueChange={onBirthDateChange}
          />
        </div>
        <div {...stylex.props(styles.selectField)}>
          <Select
            label="性別（任意）"
            items={SEX_FILTER_ITEMS}
            value={sex}
            disabled={disabled}
            onValueChange={(value) => {
              if (
                value === "all" ||
                value === "male" ||
                value === "female" ||
                value === "unknown"
              ) {
                onSexChange(value);
              }
            }}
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
          患者を検索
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
      {isLoading ? <Spinner size="md" label="患者を検索中…" showLabel /> : null}
      {!isLoading && !errorMessage && data?.has_more ? (
        <Alert tone="info">
          一致件数が{data.total_count}件あります（先頭50件を表示中）。
          生年月日・性別・検索対象店舗で絞り込んでください。
        </Alert>
      ) : null}
      {!isLoading && !errorMessage && hasSearched && data && data.items.length === 0 ? (
        <p>一致する患者が見つかりませんでした。</p>
      ) : null}
      {!isLoading && !errorMessage && data && data.items.length > 0 ? (
        <div {...stylex.props(styles.tableWrap)}>
          <table {...stylex.props(styles.table)}>
            <thead>
              <tr>
                <th {...stylex.props(styles.th)}>氏名（漢字・カナ）</th>
                <th {...stylex.props(styles.th)}>生年月日</th>
                <th {...stylex.props(styles.th)}>年齢</th>
                <th {...stylex.props(styles.th)}>性別</th>
                <th {...stylex.props(styles.th)}>最終来局日（直近受付）</th>
                <th {...stylex.props(styles.th)}>操作</th>
              </tr>
            </thead>
            <tbody>
              {data.items.map((item, index) => (
                <tr key={item.patient_id}>
                  <td {...stylex.props(styles.td)}>
                    <div {...stylex.props(styles.nameBlock)}>
                      <span>{item.patient.full_name || "氏名未登録"}</span>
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
                  <td {...stylex.props(styles.td)}>
                    <div {...stylex.props(styles.nameBlock)}>
                      <span>{item.patient.last_visit_date ?? "—"}</span>
                      {item.latest_event_at || item.latest_store_name ? (
                        <span {...stylex.props(styles.subText)}>
                          {[
                            item.latest_event_at ? formatDateTimeJst(item.latest_event_at) : null,
                            item.latest_store_name || null,
                          ]
                            .filter(Boolean)
                            .join("・")}
                        </span>
                      ) : null}
                    </div>
                  </td>
                  <td {...stylex.props(styles.td)}>
                    <Button
                      type="button"
                      disabled={disabled}
                      aria-pressed={item.patient_id === selectedPatientId}
                      data-testid={`patient-search-select-${index}`}
                      onClick={() => onSelectPatient(item)}
                    >
                      選択
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </section>
  );
}
