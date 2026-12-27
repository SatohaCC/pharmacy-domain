"use client";

import * as stylex from "@stylexjs/stylex";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { tokens } from "../../shared/styles/tokens.stylex";
import type {
  DailyCareEventItem,
  DailyCareEvents,
  DailyProgressFilter,
  DailyProgressStatus,
  PatientSex,
} from "./schemas";

const styles = stylex.create({
  section: {
    marginTop: 16,
    marginBottom: 24,
    display: "grid",
    gap: 12,
  },
  header: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "center",
    justifyContent: "space-between",
    gap: 12,
  },
  heading: {
    margin: 0,
    fontSize: 18,
    color: tokens.onSurface,
  },
  controls: {
    display: "flex",
    flexWrap: "wrap",
    alignItems: "flex-end",
    gap: 12,
  },
  dateField: {
    width: 180,
  },
  progressField: {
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
  kana: {
    fontSize: 12,
    color: tokens.onSurfaceVariant,
  },
  pagination: {
    display: "flex",
    alignItems: "center",
    gap: 12,
  },
});

const PROGRESS_FILTER_ITEMS: readonly { value: DailyProgressFilter; label: string }[] = [
  { value: "all", label: "すべて" },
  { value: "unstarted", label: "未記載" },
  { value: "draft", label: "下書き中" },
  { value: "confirmed", label: "確定済" },
  { value: "reopen_pending", label: "差分確認待ち" },
];

export function formatPatientSex(sex: PatientSex): string {
  if (sex === "male") return "男性";
  if (sex === "female") return "女性";
  return "未設定";
}

function formatProgressLabel(status: DailyProgressStatus): string {
  if (status === "unstarted") return "未記載";
  if (status === "draft") return "下書き中";
  if (status === "confirmed") return "確定済";
  return "差分確認待ち";
}

function progressBadgeTone(status: DailyProgressStatus): "neutral" | "success" | "danger" {
  if (status === "confirmed") return "success";
  if (status === "reopen_pending") return "danger";
  return "neutral";
}

function formatTimeJst(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat("ja-JP", {
    timeZone: "Asia/Tokyo",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).format(date);
}

export function getTodayJstDateString(): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Tokyo",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}

export interface TodaysPatientsPanelProps {
  todayJst: string;
  targetDate: string;
  progress: DailyProgressFilter;
  page: number;
  data: DailyCareEvents | undefined;
  isLoading: boolean;
  errorMessage: string | null;
  selectedEventId: string | null;
  disabled: boolean;
  onTargetDateChange: (nextDate: string) => void;
  onProgressChange: (nextProgress: DailyProgressFilter) => void;
  onPageChange: (nextPage: number) => void;
  onSelectItem: (item: DailyCareEventItem) => void;
}

/** 選択店舗の対象日（既定 JST 当日）のイベント一覧を 1 行 1 イベントで表示するパネル。 */
export function TodaysPatientsPanel({
  todayJst,
  targetDate,
  progress,
  page,
  data,
  isLoading,
  errorMessage,
  selectedEventId,
  disabled,
  onTargetDateChange,
  onProgressChange,
  onPageChange,
  onSelectItem,
}: TodaysPatientsPanelProps) {
  const totalCount = data?.total_count ?? 0;
  const items = data?.items ?? [];

  return (
    <section {...stylex.props(styles.section)} aria-label="本日の患者一覧">
      <div {...stylex.props(styles.header)}>
        <h2 {...stylex.props(styles.heading)}>本日の患者一覧</h2>
        {!isLoading && !errorMessage && data ? <span>{totalCount}件</span> : null}
      </div>

      <div {...stylex.props(styles.controls)}>
        <TextField
          label="対象日"
          type="date"
          value={targetDate}
          disabled={disabled}
          style={styles.dateField}
          onValueChange={(value) => {
            onTargetDateChange(value);
          }}
        />
        {targetDate !== todayJst ? (
          <Button
            type="button"
            variant="outlined"
            size="sm"
            disabled={disabled}
            onClick={() => onTargetDateChange(getTodayJstDateString())}
          >
            本日へ戻す
          </Button>
        ) : null}
        <Select
          label="記載進捗"
          items={PROGRESS_FILTER_ITEMS}
          value={progress}
          disabled={disabled}
          style={styles.progressField}
          onValueChange={(value) => {
            if (
              value === "all" ||
              value === "unstarted" ||
              value === "draft" ||
              value === "confirmed" ||
              value === "reopen_pending"
            ) {
              onProgressChange(value);
            }
          }}
        />
      </div>

      {data?.is_future_date ? (
        <Alert tone="info">
          未来日の予定イベントのみ表示しています。未来日時の実績・確定登録はできません。
        </Alert>
      ) : null}

      {errorMessage ? (
        <Alert tone="error" role="alert">
          {errorMessage}
        </Alert>
      ) : isLoading ? (
        <Spinner size="md" label="本日の患者一覧を読み込み中…" showLabel />
      ) : items.length > 0 ? (
        <div {...stylex.props(styles.tableWrap)}>
          <table {...stylex.props(styles.table)}>
            <thead>
              <tr>
                <th {...stylex.props(styles.th)}>氏名（漢字・カナ）</th>
                <th {...stylex.props(styles.th)}>生年月日</th>
                <th {...stylex.props(styles.th)}>年齢</th>
                <th {...stylex.props(styles.th)}>性別</th>
                <th {...stylex.props(styles.th)}>最終来局日</th>
                <th {...stylex.props(styles.th)}>基準時刻</th>
                <th {...stylex.props(styles.th)}>イベント種別</th>
                <th {...stylex.props(styles.th)}>記載進捗</th>
                <th {...stylex.props(styles.th)}>前回留意点</th>
                <th {...stylex.props(styles.th)}>操作</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.event_id}>
                  <td {...stylex.props(styles.td)}>
                    <div {...stylex.props(styles.nameBlock)}>
                      <span>{item.patient.full_name || "氏名未登録"}</span>
                      <span {...stylex.props(styles.kana)}>{item.patient.full_name_kana}</span>
                    </div>
                  </td>
                  <td {...stylex.props(styles.td)}>{item.patient.birth_date ?? "—"}</td>
                  <td {...stylex.props(styles.td)}>
                    {item.patient.age !== null ? `${item.patient.age}歳` : "—"}
                  </td>
                  <td {...stylex.props(styles.td)}>{formatPatientSex(item.patient.sex)}</td>
                  <td {...stylex.props(styles.td)}>{item.patient.last_visit_date ?? "—"}</td>
                  <td {...stylex.props(styles.td)}>
                    {formatTimeJst(item.reference_at)}（
                    {item.reference_time_kind === "scheduled" ? "予定" : "受付"}）
                  </td>
                  <td {...stylex.props(styles.td)}>{item.event_type_name}</td>
                  <td {...stylex.props(styles.td)}>
                    <Badge tone={progressBadgeTone(item.progress_status)}>
                      {formatProgressLabel(item.progress_status)}
                    </Badge>
                  </td>
                  <td {...stylex.props(styles.td)}>
                    {item.has_previous_precaution ? "あり" : "なし"}
                  </td>
                  <td {...stylex.props(styles.td)}>
                    <Button
                      type="button"
                      size="sm"
                      variant={item.event_id === selectedEventId ? "filled" : "outlined"}
                      aria-pressed={item.event_id === selectedEventId}
                      disabled={disabled}
                      onClick={() => onSelectItem(item)}
                    >
                      薬歴を開く
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      {data && (page > 1 || data.has_next) ? (
        <div {...stylex.props(styles.pagination)}>
          <Button
            type="button"
            variant="outlined"
            size="sm"
            disabled={disabled || page <= 1}
            onClick={() => onPageChange(page - 1)}
          >
            前へ
          </Button>
          <span>{page}ページ目</span>
          <Button
            type="button"
            variant="outlined"
            size="sm"
            disabled={disabled || !data.has_next}
            onClick={() => onPageChange(page + 1)}
          >
            次へ
          </Button>
        </div>
      ) : null}
    </section>
  );
}
