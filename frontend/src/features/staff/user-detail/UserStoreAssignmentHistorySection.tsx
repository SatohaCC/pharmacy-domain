"use client";

import * as stylex from "@stylexjs/stylex";
import { useCallback, useEffect, useMemo, useState } from "react";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "../../../shared/ui/alert/Alert";
import { Badge } from "../../../shared/ui/badge/Badge";
import { Button } from "../../../shared/ui/button/Button";
import { Checkbox } from "../../../shared/ui/checkbox/Checkbox";
import { Select, type SelectOption } from "../../../shared/ui/select/Select";
import {
  ASSIGNMENT_STATUS_LABELS,
  type AssignmentAppointmentEntry,
  type AssignmentHistoryEntry,
  type AssignmentRevisionEntry,
  type AssignmentSortOrder,
  type AssignmentStatus,
  type AssignmentStatusFilter,
  countAssignmentsByStatus,
  effectiveEndExclusive,
  filterAssignments,
  formatAssignmentCategory,
  formatAssignmentDuration,
  formatValidityPeriod,
  getAssignmentStatus,
  sortAssignments,
} from "./assignmentHistory";
import { assignmentHistoryStyles as s } from "./UserStoreAssignmentHistorySection.styles";

export interface UserStoreAssignmentHistorySectionProps {
  /** 配属履歴（法人APIの応答を呼び出し側で表示モデルへ変換したもの）。 */
  entries: readonly AssignmentHistoryEntry[];
  /** 管理薬剤師就任歴（読み取り専用。配属件数には数えない）。 */
  appointments?: readonly AssignmentAppointmentEntry[];
  appointmentHistoryStatus?: "loading" | "error";
  /** 状態判定の基準日（YYYY-MM-DD）。 */
  today: string;
  /** 法人管理者など、配属を変更できる利用者だけ true。 */
  canEdit: boolean;
  isMutating?: boolean;
  onRegister?: () => void;
  onCorrect?: (entry: AssignmentHistoryEntry) => void;
  onEnd?: (entry: AssignmentHistoryEntry) => void;
  onChange?: (entry: AssignmentHistoryEntry) => void;
  onCancel?: (entry: AssignmentHistoryEntry) => void;
  /** 改訂展開時に各版を読み込む。未指定なら改訂ボタンは表示しない。 */
  onLoadRevisions?: (entry: AssignmentHistoryEntry) => Promise<readonly AssignmentRevisionEntry[]>;
}

const STATUS_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: "all", label: "すべて" },
  { value: "active", label: "配属中" },
  { value: "scheduled", label: "予定" },
  { value: "ended", label: "終了" },
  { value: "cancelled", label: "取消済み" },
];

const SORT_ORDER_OPTIONS: readonly SelectOption[] = [
  { value: "desc", label: "新しい順" },
  { value: "asc", label: "古い順" },
];

function isStatusFilter(value: string): value is AssignmentStatusFilter {
  return (
    value === "all" ||
    value === "active" ||
    value === "scheduled" ||
    value === "ended" ||
    value === "cancelled"
  );
}

function storeDisplayName(storeName: string | null, storeId: string | null): string {
  return storeName ?? storeId ?? "店舗名不明";
}

function statusBadgeTone(status: AssignmentStatus): "success" | "danger" | "neutral" {
  if (status === "active") return "success";
  if (status === "cancelled") return "danger";
  return "neutral";
}

type RevisionState =
  | { kind: "loading" }
  | { kind: "loaded"; revisionCount: number; revisions: readonly AssignmentRevisionEntry[] }
  | { kind: "error" };

const EMPTY_APPOINTMENTS: readonly AssignmentAppointmentEntry[] = [];

/**
 * 配属履歴タブの年表セクション（表示専用）。
 * データ取得と変更操作は Props のコールバックから呼び出し側が担うため、
 * 法人画面とベンダー画面で同じ表示を使える。
 * 対象スタッフが切り替わる場合は、呼び出し側が key で再生成して
 * 絞り込み・展開・改訂キャッシュを持ち越さないこと。
 */
export function UserStoreAssignmentHistorySection({
  entries,
  appointments = EMPTY_APPOINTMENTS,
  appointmentHistoryStatus,
  today,
  canEdit,
  isMutating = false,
  onRegister,
  onCorrect,
  onEnd,
  onChange,
  onCancel,
  onLoadRevisions,
}: UserStoreAssignmentHistorySectionProps) {
  const [statusFilter, setStatusFilter] = useState<AssignmentStatusFilter>("all");
  const [includeCancelled, setIncludeCancelled] = useState(false);
  const [sortOrder, setSortOrder] = useState<AssignmentSortOrder>("desc");
  const [revisionsById, setRevisionsById] = useState<Record<string, RevisionState>>({});
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const counts = useMemo(() => countAssignmentsByStatus(entries, today), [entries, today]);
  const visibleEntries = useMemo(
    () =>
      sortAssignments(filterAssignments(entries, statusFilter, includeCancelled, today), sortOrder),
    [entries, statusFilter, includeCancelled, today, sortOrder],
  );

  const showOperations = canEdit && Boolean(onCorrect || onEnd || onChange || onCancel);

  const loadRevisions = useCallback(
    (entry: AssignmentHistoryEntry) => {
      if (!onLoadRevisions) return;
      setRevisionsById((prev) => ({ ...prev, [entry.id]: { kind: "loading" } }));
      void onLoadRevisions(entry)
        .then((revisions) => {
          setRevisionsById((prev) => ({
            ...prev,
            [entry.id]: { kind: "loaded", revisionCount: entry.revisionCount, revisions },
          }));
        })
        .catch(() => {
          setRevisionsById((prev) => ({ ...prev, [entry.id]: { kind: "error" } }));
        });
    },
    [onLoadRevisions],
  );

  // 展開中に改訂数が変わった場合も含め、表示に必要な改訂が未取得・陳腐なときだけ取得する。
  // エラー時は自動で再試行せず、折りたたんで再展開したときに再取得する。
  useEffect(() => {
    if (!expandedId || !onLoadRevisions) return;
    const entry = entries.find((item) => item.id === expandedId);
    if (!entry) return;
    const cached = revisionsById[entry.id];
    if (cached?.kind === "loading" || cached?.kind === "error") return;
    if (cached?.kind === "loaded" && cached.revisionCount === entry.revisionCount) return;
    loadRevisions(entry);
  }, [expandedId, entries, onLoadRevisions, revisionsById, loadRevisions]);

  const toggleRevisions = (entry: AssignmentHistoryEntry) => {
    const expanding = expandedId !== entry.id;
    setExpandedId((prev) => (prev === entry.id ? null : entry.id));
    // エラー後に再展開したときはキャッシュを破棄し、上の Effect で再取得させる。
    if (expanding && revisionsById[entry.id]?.kind === "error") {
      setRevisionsById((prev) => {
        const next = { ...prev };
        delete next[entry.id];
        return next;
      });
    }
  };

  const handleStatusFilterChange = (value: string | null) => {
    if (value === null || !isStatusFilter(value)) return;
    setStatusFilter(value);
    if (value === "cancelled") setIncludeCancelled(true);
  };

  return (
    <div {...stylex.props(s.sectionCard)}>
      <div {...stylex.props(s.headerRow)}>
        <h4 {...stylex.props(s.sectionHeading)}>配属履歴</h4>
        {canEdit && onRegister && (
          <Button type="button" size="sm" disabled={isMutating} onClick={onRegister}>
            配属を登録
          </Button>
        )}
      </div>
      <p {...stylex.props(s.countsText)}>
        配属中 {counts.active}件 / 予定 {counts.scheduled}件 / 終了 {counts.ended}件 / 取消済み{" "}
        {counts.cancelled}件
      </p>

      <div {...stylex.props(s.formRow)}>
        <Select
          label="状態で絞り込み"
          items={STATUS_FILTER_OPTIONS}
          value={statusFilter}
          onValueChange={handleStatusFilterChange}
          style={formFieldWidths.compactSelect}
        />
        <Select
          label="並び順"
          items={SORT_ORDER_OPTIONS}
          value={sortOrder}
          onValueChange={(value) => {
            if (value === "desc" || value === "asc") setSortOrder(value);
          }}
          style={formFieldWidths.compactSelect}
        />
        <Checkbox
          label="取消済みも表示"
          checked={includeCancelled}
          onCheckedChange={(checked) => {
            const next = checked === true;
            setIncludeCancelled(next);
            if (!next && statusFilter === "cancelled") setStatusFilter("all");
          }}
        />
      </div>

      {visibleEntries.length === 0 ? (
        <p {...stylex.props(s.mutedText)}>表示する配属履歴はありません。</p>
      ) : (
        <div {...stylex.props(s.tableWrap)}>
          <table {...stylex.props(s.table)}>
            <thead>
              <tr>
                <th {...stylex.props(s.th)}>店舗名</th>
                <th {...stylex.props(s.th)}>区分</th>
                <th {...stylex.props(s.th)}>状態</th>
                <th {...stylex.props(s.th)}>配属期間</th>
                <th {...stylex.props(s.th)}>在籍期間</th>
                <th {...stylex.props(s.th)}>改訂</th>
                {showOperations && <th {...stylex.props(s.th)}>操作</th>}
              </tr>
            </thead>
            <tbody>
              {visibleEntries.map((entry) => {
                const status = getAssignmentStatus(entry, today);
                const duration = formatAssignmentDuration(entry);
                const revisionState = revisionsById[entry.id];
                // 改訂数が変わった取得済みキャッシュは陳腐なため読み込み中として扱う。
                const isStaleRevision =
                  revisionState?.kind === "loaded" &&
                  revisionState.revisionCount !== entry.revisionCount;
                const isExpanded = expandedId === entry.id;
                const revisionsPanelId = `assignment-revisions-${entry.id}`;
                return (
                  <tr key={entry.id}>
                    <td {...stylex.props(s.td)}>
                      {storeDisplayName(entry.storeName, entry.storeId)}
                    </td>
                    <td {...stylex.props(s.td)}>{formatAssignmentCategory(entry.category)}</td>
                    <td {...stylex.props(s.td)}>
                      <Badge tone={statusBadgeTone(status)}>
                        {ASSIGNMENT_STATUS_LABELS[status]}
                      </Badge>
                    </td>
                    <td {...stylex.props(s.td)}>
                      {formatValidityPeriod(entry.validFrom, effectiveEndExclusive(entry))}
                    </td>
                    <td {...stylex.props(s.td)}>{duration ?? "—"}</td>
                    <td {...stylex.props(s.td)}>
                      {onLoadRevisions ? (
                        <>
                          <Button
                            type="button"
                            variant="outlined"
                            size="sm"
                            aria-expanded={isExpanded}
                            aria-controls={revisionsPanelId}
                            onClick={() => toggleRevisions(entry)}
                          >
                            改訂 {entry.revisionCount}件
                          </Button>
                          {isExpanded && (
                            <div id={revisionsPanelId}>
                              {(revisionState?.kind === "loading" || isStaleRevision) && (
                                <p {...stylex.props(s.mutedText)}>改訂を読み込み中…</p>
                              )}
                              {revisionState?.kind === "error" && (
                                <Alert tone="error">改訂履歴を取得できませんでした。</Alert>
                              )}
                              {revisionState?.kind === "loaded" && !isStaleRevision && (
                                <ul {...stylex.props(s.revisionList)}>
                                  {revisionState.revisions.map((revision) => (
                                    <li key={`${revision.id}-${revision.recordedAt}`}>
                                      {revision.recordedAt} / {revision.recordedBy ?? "記録者不明"}{" "}
                                      / {storeDisplayName(revision.storeName, null)} /{" "}
                                      {formatAssignmentCategory(revision.category)} /{" "}
                                      {formatValidityPeriod(revision.validFrom, revision.validTo)}
                                      {revision.cancelled ? " / 取消" : ""}
                                    </li>
                                  ))}
                                </ul>
                              )}
                            </div>
                          )}
                        </>
                      ) : (
                        entry.revisionCount
                      )}
                    </td>
                    {showOperations && (
                      <td {...stylex.props(s.td)}>
                        {!entry.cancelled && (
                          <div {...stylex.props(s.formRow)}>
                            {onCorrect && (
                              <Button
                                type="button"
                                variant="outlined"
                                size="sm"
                                disabled={isMutating}
                                onClick={() => onCorrect(entry)}
                              >
                                配属を訂正
                              </Button>
                            )}
                            {onEnd && (
                              <Button
                                type="button"
                                variant="outlined"
                                size="sm"
                                disabled={isMutating}
                                onClick={() => onEnd(entry)}
                              >
                                配属を終了
                              </Button>
                            )}
                            {onChange && (
                              <Button
                                type="button"
                                variant="outlined"
                                size="sm"
                                disabled={isMutating}
                                onClick={() => onChange(entry)}
                              >
                                異動・切替
                              </Button>
                            )}
                            {onCancel && (
                              <Button
                                type="button"
                                variant="outlined"
                                size="sm"
                                disabled={isMutating}
                                onClick={() => onCancel(entry)}
                              >
                                配属を取り消す
                              </Button>
                            )}
                          </div>
                        )}
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <h5 {...stylex.props(s.subHeading)}>管理薬剤師就任歴</h5>
      {appointmentHistoryStatus === "loading" ? (
        <p role="status">管理薬剤師の就任歴を読み込み中…</p>
      ) : appointmentHistoryStatus === "error" ? (
        <Alert tone="error">管理薬剤師の就任歴を取得できませんでした。</Alert>
      ) : appointments.length === 0 ? (
        <p {...stylex.props(s.mutedText)}>管理薬剤師の就任歴はありません。</p>
      ) : (
        <div {...stylex.props(s.tableWrap)}>
          <table {...stylex.props(s.table)}>
            <thead>
              <tr>
                <th {...stylex.props(s.th)}>店舗名</th>
                <th {...stylex.props(s.th)}>就任期間</th>
              </tr>
            </thead>
            <tbody>
              {appointments.map((appointment) => (
                <tr key={appointment.id}>
                  <td {...stylex.props(s.td)}>
                    {storeDisplayName(appointment.storeName, appointment.storeId)}
                  </td>
                  <td {...stylex.props(s.td)}>
                    {formatValidityPeriod(appointment.validFrom, appointment.validTo)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
