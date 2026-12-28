"use client";

import * as stylex from "@stylexjs/stylex";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { formatDateTimeJst } from "./PatientSearchPanel";
import type { EventType, TextSearchFilters, TextSearchItem, TextSearchResult } from "./schemas";
import { searchPanelStyles as styles } from "./searchPanel.styles";
import { formatPatientSex } from "./TodaysPatientsPanel";

const fallbackEventTypeItems = [
  { value: "prescription", label: "処方箋受付" },
  { value: "in_person", label: "来局相談" },
  { value: "phone", label: "電話相談" },
  { value: "otc", label: "OTC相談" },
  { value: "follow_up", label: "フォローアップ" },
  { value: "home_visit", label: "在宅訪問" },
];

const recordStatus = {
  draft: { label: "下書き", tone: "neutral" },
  confirmed: { label: "確定済", tone: "success" },
  reopen_pending: { label: "差分確認待ち", tone: "danger" },
} as const;

const headings = [
  "氏名（漢字・カナ）",
  "生年月日",
  "年齢",
  "性別",
  "最終来局日",
  "記録状態",
  "記載種別",
  "該当項目",
  "抜粋",
  "記録日時",
  "記録元店舗",
  "操作",
];

interface TextSearchPanelProps {
  stores: readonly { id: string; label: string }[];
  eventTypes?: readonly EventType[];
  filters: TextSearchFilters;
  validationError: string | null;
  data: TextSearchResult | null;
  isLoading: boolean;
  errorMessage: string | null;
  selectedEventId: string | null;
  disabled: boolean;
  onFilterChange: (change: Partial<TextSearchFilters>) => void;
  onPageChange: (page: number) => void;
  onSubmitSearch: () => void;
  onSelectItem: (item: TextSearchItem) => void;
}

/** 薬歴本文を検索し、照合した項目と原文の抜粋を表示する。 */
export function TextSearchPanel({
  stores,
  eventTypes,
  filters,
  validationError,
  data,
  isLoading,
  errorMessage,
  selectedEventId,
  disabled,
  onFilterChange,
  onPageChange,
  onSubmitSearch,
  onSelectItem,
}: TextSearchPanelProps) {
  const storeItems = [
    { value: "all", label: "閲覧可能な全店舗" },
    ...stores.map(({ id, label }) => ({ value: id, label })),
  ];
  const eventTypeItems = [
    { value: "all", label: "すべての記載種別" },
    ...(eventTypes && eventTypes.length > 0
      ? eventTypes.map((type) => ({
          value: type.id,
          label: type.custom && !type.active ? `${type.name}（停止済み）` : type.name,
        }))
      : fallbackEventTypeItems),
  ];

  return (
    <section {...stylex.props(styles.section)}>
      <form
        aria-label="本文キーワード検索"
        {...stylex.props(styles.form)}
        onSubmit={(event) => {
          event.preventDefault();
          if (!disabled) onSubmitSearch();
        }}
      >
        <div {...stylex.props(styles.nameField)}>
          <TextField
            label="本文キーワード"
            description={
              '空白または AND で「すべて」、OR で「いずれか」を検索します。"食後 むかつき" のように囲むとフレーズで検索できます。'
            }
            value={filters.query}
            maxLength={200}
            disabled={disabled}
            onValueChange={(query) => onFilterChange({ query })}
          />
        </div>
        <div {...stylex.props(styles.dateField)}>
          <TextField
            label="開始日"
            type="date"
            value={filters.startDate}
            disabled={disabled}
            onValueChange={(startDate) => onFilterChange({ startDate })}
          />
        </div>
        <div {...stylex.props(styles.dateField)}>
          <TextField
            label="終了日"
            type="date"
            value={filters.endDate}
            disabled={disabled}
            onValueChange={(endDate) => onFilterChange({ endDate })}
          />
        </div>
        <div {...stylex.props(styles.selectField)}>
          <Select
            label="記載種別"
            items={eventTypeItems}
            value={filters.eventTypeId || "all"}
            disabled={disabled}
            onValueChange={(value) =>
              onFilterChange({ eventTypeId: value && value !== "all" ? value : "" })
            }
          />
        </div>
        <div {...stylex.props(styles.selectField)}>
          <Select
            label="検索対象店舗"
            items={storeItems}
            value={filters.scopeStoreId || "all"}
            disabled={disabled}
            onValueChange={(value) =>
              onFilterChange({ scopeStoreId: value && value !== "all" ? value : "" })
            }
          />
        </div>
        <Button type="submit" disabled={disabled}>
          本文で検索
        </Button>
      </form>

      {validationError || errorMessage ? (
        <Alert tone="error" role="alert">
          {validationError ?? errorMessage}
        </Alert>
      ) : null}
      {isLoading ? <Spinner size="md" label="本文を検索中…" showLabel /> : null}
      {!isLoading && !errorMessage && data ? (
        <>
          {data.items.length === 0 ? (
            <p>該当する薬歴が見つかりませんでした。</p>
          ) : (
            <>
              <p>{data.total_count}件</p>
              <div {...stylex.props(styles.tableWrap)}>
                <table {...stylex.props(styles.table)}>
                  <thead>
                    <tr>
                      {headings.map((heading) => (
                        <th key={heading} {...stylex.props(styles.th)}>
                          {heading}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((item) => {
                      const patient = item.patient;
                      const patientLabel = patient.full_name || "氏名未登録";
                      const status = recordStatus[item.record_status];
                      return (
                        <tr key={item.event_id}>
                          <td {...stylex.props(styles.td)}>
                            <div {...stylex.props(styles.nameBlock)}>
                              <span>{patientLabel}</span>
                              <span {...stylex.props(styles.subText)}>
                                {patient.full_name_kana || "—"}
                              </span>
                            </div>
                          </td>
                          <td {...stylex.props(styles.td)}>{patient.birth_date ?? "—"}</td>
                          <td {...stylex.props(styles.td)}>
                            {patient.age !== null ? `${patient.age}歳` : "—"}
                          </td>
                          <td {...stylex.props(styles.td)}>{formatPatientSex(patient.sex)}</td>
                          <td {...stylex.props(styles.td)}>{patient.last_visit_date ?? "—"}</td>
                          <td {...stylex.props(styles.td)}>
                            <Badge tone={status.tone}>{status.label}</Badge>
                          </td>
                          <td {...stylex.props(styles.td)}>{item.event_type_name}</td>
                          <td {...stylex.props(styles.td)}>{item.matched_item}</td>
                          <td {...stylex.props(styles.td)}>{item.excerpt}</td>
                          <td {...stylex.props(styles.td)}>
                            {formatDateTimeJst(item.recorded_at)}
                          </td>
                          <td {...stylex.props(styles.td)}>{item.store_name}</td>
                          <td {...stylex.props(styles.td)}>
                            <Button
                              type="button"
                              disabled={disabled}
                              aria-pressed={selectedEventId === item.event_id}
                              aria-label={`${patientLabel}（${item.event_type_name}）の薬歴を開く`}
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
            </>
          )}
          {data.has_next || data.page > 1 ? (
            <div {...stylex.props(styles.pagination)}>
              <Button
                type="button"
                disabled={disabled || data.page <= 1}
                onClick={() => onPageChange(data.page - 1)}
              >
                前へ
              </Button>
              <span>{data.page}ページ</span>
              <Button
                type="button"
                disabled={disabled || !data.has_next}
                onClick={() => onPageChange(data.page + 1)}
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
