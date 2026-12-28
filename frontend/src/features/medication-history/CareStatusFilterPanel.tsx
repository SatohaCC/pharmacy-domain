"use client";

import * as stylex from "@stylexjs/stylex";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { formatDateTimeJst } from "./PatientSearchPanel";
import type { CareStatusFilter, CareStatusFilterItem, CareStatusFilterResult } from "./schemas";
import { searchPanelStyles as styles } from "./searchPanel.styles";
import { formatPatientSex } from "./TodaysPatientsPanel";

const statusLabels = {
  unconfirmed_today: "本日未確定",
  ongoing_precaution: "継続的留意点あり",
  follow_up_today: "本日フォロー予定",
  primary_pharmacist_consent: "かかりつけ同意中",
  specific_management_target: "特定管理指導対象",
} satisfies Record<CareStatusFilter, string>;

const statuses = Object.keys(statusLabels) as CareStatusFilter[];
const headings = [
  "氏名（漢字・カナ）",
  "生年月日",
  "年齢",
  "性別",
  "最終来局日",
  "該当区分",
  "操作",
];

interface CareStatusFilterPanelProps {
  stores: readonly { id: string; label: string }[];
  selectedStatuses: readonly CareStatusFilter[];
  scopeStoreId: string;
  validationError: string | null;
  data: CareStatusFilterResult | null;
  isLoading: boolean;
  errorMessage: string | null;
  selectedPatientId: string | null;
  disabled: boolean;
  onStatusesChange: (statuses: CareStatusFilter[]) => void;
  onScopeStoreIdChange: (storeId: string) => void;
  onPageChange: (page: number) => void;
  onSubmit: () => void;
  onSelectPatient: (item: CareStatusFilterItem) => void;
}

/** 業務条件・患者区分の指定と抽出結果を表示する。 */
export function CareStatusFilterPanel({
  stores,
  selectedStatuses,
  scopeStoreId,
  validationError,
  data,
  isLoading,
  errorMessage,
  selectedPatientId,
  disabled,
  onStatusesChange,
  onScopeStoreIdChange,
  onPageChange,
  onSubmit,
  onSelectPatient,
}: CareStatusFilterPanelProps) {
  const storeItems = [
    { value: "all", label: "閲覧可能な全店舗" },
    ...stores.map(({ id, label }) => ({ value: id, label })),
  ];
  const error = validationError ?? errorMessage;

  return (
    <section {...stylex.props(styles.section)}>
      <form
        aria-label="業務条件・患者区分抽出"
        {...stylex.props(styles.form)}
        onSubmit={(event) => {
          event.preventDefault();
          if (!disabled) onSubmit();
        }}
      >
        {statuses.map((status) => (
          <Checkbox
            key={status}
            label={statusLabels[status]}
            checked={selectedStatuses.includes(status)}
            disabled={disabled}
            onCheckedChange={(checked) =>
              onStatusesChange(
                checked
                  ? [...selectedStatuses, status]
                  : selectedStatuses.filter((value) => value !== status),
              )
            }
          />
        ))}
        <div {...stylex.props(styles.selectField)}>
          <Select
            label="検索対象店舗"
            items={storeItems}
            value={scopeStoreId || "all"}
            disabled={disabled}
            onValueChange={(value) => onScopeStoreIdChange(value && value !== "all" ? value : "")}
          />
        </div>
        <Button type="submit" disabled={disabled}>
          条件で抽出
        </Button>
      </form>

      {error ? (
        <Alert tone="error" role="alert">
          {error}
        </Alert>
      ) : null}
      {isLoading ? <Spinner size="md" label="患者を抽出中…" showLabel /> : null}
      {!isLoading && !errorMessage && data ? (
        <>
          {data.items.length === 0 ? (
            <p>条件に一致する患者が見つかりませんでした。</p>
          ) : (
            <>
              <p>{data.total_count}件</p>
              <div {...stylex.props(styles.tableWrap)}>
                <table {...stylex.props(styles.table)}>
                  <thead>
                    <tr>
                      {headings.map((heading) => (
                        <th key={heading} scope="col" {...stylex.props(styles.th)}>
                          {heading}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.items.map((item) => {
                      const patient = item.patient;
                      const patientLabel = patient.full_name || "氏名未登録";
                      return (
                        <tr key={item.patient_id}>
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
                          <td {...stylex.props(styles.td)}>
                            <div {...stylex.props(styles.nameBlock)}>
                              <span>{patient.last_visit_date ?? "—"}</span>
                              {item.latest_event_at ? (
                                <span {...stylex.props(styles.subText)}>
                                  {formatDateTimeJst(item.latest_event_at)} {item.latest_store_name}
                                </span>
                              ) : null}
                            </div>
                          </td>
                          <td {...stylex.props(styles.td)}>
                            <div {...stylex.props(styles.badges)}>
                              {item.matched_statuses.map((status) => (
                                <Badge key={status} tone="neutral">
                                  {statusLabels[status]}
                                </Badge>
                              ))}
                            </div>
                          </td>
                          <td {...stylex.props(styles.td)}>
                            <Button
                              type="button"
                              disabled={disabled}
                              aria-pressed={selectedPatientId === item.patient_id}
                              aria-label={`${patientLabel}の薬歴を開く`}
                              onClick={() => onSelectPatient(item)}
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
