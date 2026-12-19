"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { ApiError } from "@/shared/lib/api/apiClient";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import {
  calculateStoreFte,
  confirmWorkRecord,
  confirmWorkRecords,
  correctWorkRecord,
  fetchStaffWorkRecords,
  registerWorkRecord,
  type StaffFteResult,
  type WorkRecord,
} from "./api";
import { storeAttendanceStyles as s } from "./StoreAttendanceAndFtePanel.styles";

const WORK_KIND_OPTIONS: readonly SelectOption[] = [
  { value: "planned", label: "勤務予定（シフト）" },
  { value: "actual", label: "勤務実績" },
];

const ROUNDING_OPTIONS: readonly SelectOption[] = [
  { value: "down", label: "切り捨て" },
  { value: "half_up", label: "四捨五入" },
  { value: "up", label: "切り上げ" },
];

const FTE_QUALIFICATION_OPTIONS = [
  "薬剤師",
  "保険薬剤師",
  "登録販売者",
  "管理栄養士",
  "栄養士",
] as const;

function toTokyoIso(raw: string): string {
  const trimmed = raw.trim();
  if (!trimmed) return "";
  if (/[+-]\d{2}:\d{2}|Z$/i.test(trimmed)) return trimmed;
  return trimmed.length === 16 ? `${trimmed}:00+09:00` : `${trimmed}+09:00`;
}

function toDatetimeLocalValue(iso: string): string {
  if (!iso) return "";
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return iso.slice(0, 16);
  }
  const parts = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Tokyo",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
  }).formatToParts(parsed);
  const pick = (type: Intl.DateTimeFormatPartTypes) =>
    parts.find((p) => p.type === type)?.value ?? "";
  return `${pick("year")}-${pick("month")}-${pick("day")}T${pick("hour")}:${pick("minute")}`;
}

function formatHoursFromSeconds(secondsStr: string): string {
  const seconds = Number(secondsStr);
  if (!Number.isFinite(seconds)) return secondsStr;
  return `${(seconds / 3600).toFixed(2)}時間`;
}

function formatErrorMessage(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message) return error.message;
  return fallback;
}

export interface StoreAttendanceAndFtePanelProps {
  storeId: string;
  storeName: string;
  readOnly: boolean;
  staffOptions: ReadonlyArray<{ staffId: string; displayName: string }>;
}

/** 店舗管理詳細内のシフト・勤務実績入力/確認および店舗別常勤換算（FTE）集計パネル。 */
export function StoreAttendanceAndFtePanel({
  storeId,
  storeName,
  readOnly,
  staffOptions,
}: StoreAttendanceAndFtePanelProps) {
  const today = useMemo(() => formatBusinessDateInTokyo(), []);
  const monthStart = useMemo(() => `${today.slice(0, 7)}-01T00:00`, [today]);

  // スタッフ選択・勤務予定/実績一覧
  const [selectedStaffId, setSelectedStaffId] = useState<string>(staffOptions[0]?.staffId ?? "");
  const [records, setRecords] = useState<WorkRecord[]>([]);
  const [isLoadingRecords, setIsLoadingRecords] = useState(false);
  const [recordsError, setRecordsError] = useState<string | null>(null);

  // 操作状態・エラー（409 重複エラーを区別して表示）
  const [isMutating, setIsMutating] = useState(false);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<{ message: string; isConflict: boolean } | null>(
    null,
  );

  // 新規登録フォーム
  const [newKind, setNewKind] = useState<"planned" | "actual">("actual");
  const [newStart, setNewStart] = useState(`${today}T09:00`);
  const [newEnd, setNewEnd] = useState(`${today}T18:00`);
  const [newBreakStart, setNewBreakStart] = useState("");
  const [newBreakEnd, setNewBreakEnd] = useState("");
  const [newConfirmed, setNewConfirmed] = useState(false);

  // 訂正フォーム
  const [editingWorkId, setEditingWorkId] = useState<string | null>(null);
  const [editKind, setEditKind] = useState<"planned" | "actual">("actual");
  const [editStart, setEditStart] = useState("");
  const [editEnd, setEditEnd] = useState("");
  const [editBreaks, setEditBreaks] = useState<WorkRecord["data"]["breaks"]>([]);
  const [editConfirmed, setEditConfirmed] = useState(false);
  const [editReason, setEditReason] = useState("");

  // FTE 集計フォーム・結果
  const [ftePurpose, setFtePurpose] = useState("人員配置基準");
  const [fteRuleVersion, setFteRuleVersion] = useState("令和6年度");
  const [ftePeriodStart, setFtePeriodStart] = useState(monthStart);
  const [ftePeriodEnd, setFtePeriodEnd] = useState(`${today}T23:59`);
  const [fteDenominatorHours, setFteDenominatorHours] = useState("160");
  const [fteDecimalPlaces, setFteDecimalPlaces] = useState("2");
  const [fteRounding, setFteRounding] = useState<"down" | "half_up" | "up">("down");
  const [fteQualifications, setFteQualifications] = useState<string[]>([]);
  const [isCalculatingFte, setIsCalculatingFte] = useState(false);
  const [fteError, setFteError] = useState<string | null>(null);
  const [fteResult, setFteResult] = useState<StaffFteResult | null>(null);

  useEffect(() => {
    if (staffOptions.length === 0) {
      setSelectedStaffId("");
      return;
    }
    const firstOption = staffOptions[0];
    if (firstOption && !staffOptions.some((opt) => opt.staffId === selectedStaffId)) {
      setSelectedStaffId(firstOption.staffId);
    }
  }, [selectedStaffId, staffOptions]);

  const loadRecords = useCallback(
    async (staffId: string, signal?: AbortSignal) => {
      if (!staffId) {
        setRecords([]);
        return;
      }
      setIsLoadingRecords(true);
      setRecordsError(null);
      try {
        const items = await fetchStaffWorkRecords(staffId, signal);
        if (!signal?.aborted) {
          setRecords(items.filter((item) => item.data.store_id === storeId));
        }
      } catch (error) {
        if (signal?.aborted) return;
        setRecordsError(formatErrorMessage(error, "勤務予定・実績の取得に失敗しました。"));
      } finally {
        if (!signal?.aborted) {
          setIsLoadingRecords(false);
        }
      }
    },
    [storeId],
  );

  useEffect(() => {
    if (!selectedStaffId) {
      setRecords([]);
      return;
    }
    const controller = new AbortController();
    void loadRecords(selectedStaffId, controller.signal);
    return () => controller.abort();
  }, [loadRecords, selectedStaffId]);

  const unconfirmedActualIds = useMemo(
    () =>
      records
        .filter((rec) => rec.data.kind === "actual" && !rec.data.confirmed)
        .map((rec) => rec.id),
    [records],
  );

  const staffSelectItems: SelectOption[] = staffOptions.map((opt) => ({
    value: opt.staffId,
    label: opt.displayName,
  }));

  const handleRegister = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedStaffId || readOnly) return;
    setActionMessage(null);
    setActionError(null);

    const startIso = toTokyoIso(newStart);
    const endIso = toTokyoIso(newEnd);
    if (!startIso || !endIso) {
      setActionError({ message: "開始日時と終了日時を入力してください。", isConflict: false });
      return;
    }
    const hasBreakStart = Boolean(newBreakStart.trim());
    const hasBreakEnd = Boolean(newBreakEnd.trim());
    if (hasBreakStart !== hasBreakEnd) {
      setActionError({
        message: "休憩を入力する場合は休憩開始・終了の両方を指定してください。",
        isConflict: false,
      });
      return;
    }

    setIsMutating(true);
    try {
      await registerWorkRecord(selectedStaffId, {
        store_id: storeId,
        kind: newKind,
        span: { start: startIso, end: endIso },
        breaks:
          hasBreakStart && hasBreakEnd
            ? [{ start: toTokyoIso(newBreakStart), end: toTokyoIso(newBreakEnd) }]
            : [],
        confirmed: newKind === "actual" ? newConfirmed : false,
      });
      setActionMessage(
        newKind === "planned" ? "勤務予定を登録しました。" : "勤務実績を登録しました。",
      );
      setNewBreakStart("");
      setNewBreakEnd("");
      await loadRecords(selectedStaffId);
    } catch (error) {
      setActionError({
        message: formatErrorMessage(error, "勤務予定・実績の登録に失敗しました。"),
        isConflict: error instanceof ApiError && error.status === 409,
      });
    } finally {
      setIsMutating(false);
    }
  };

  const handleConfirmSingle = async (workId: string) => {
    if (!selectedStaffId || readOnly) return;
    setActionMessage(null);
    setActionError(null);
    setIsMutating(true);
    try {
      await confirmWorkRecord(selectedStaffId, workId);
      setActionMessage("勤務実績を確認済みにしました。");
      await loadRecords(selectedStaffId);
    } catch (error) {
      setActionError({
        message: formatErrorMessage(error, "勤務実績の確認に失敗しました。"),
        isConflict: false,
      });
    } finally {
      setIsMutating(false);
    }
  };

  const handleConfirmBatch = async () => {
    if (!selectedStaffId || readOnly || unconfirmedActualIds.length === 0) return;
    setActionMessage(null);
    setActionError(null);
    setIsMutating(true);
    try {
      await confirmWorkRecords(selectedStaffId, unconfirmedActualIds);
      setActionMessage(`${unconfirmedActualIds.length}件の勤務実績を一括確認しました。`);
      await loadRecords(selectedStaffId);
    } catch (error) {
      setActionError({
        message: formatErrorMessage(error, "勤務実績の一括確認に失敗しました。"),
        isConflict: false,
      });
    } finally {
      setIsMutating(false);
    }
  };

  const openEdit = (rec: WorkRecord) => {
    setEditingWorkId(rec.id);
    setEditKind(rec.data.kind);
    setEditStart(toDatetimeLocalValue(rec.data.span.start));
    setEditEnd(toDatetimeLocalValue(rec.data.span.end));
    setEditBreaks(rec.data.breaks);
    setEditConfirmed(rec.data.confirmed);
    setEditReason(rec.correction_reason ?? "");
  };

  const handleCorrectSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedStaffId || !editingWorkId || readOnly) return;
    if (!editReason.trim()) {
      setActionError({ message: "訂正理由を入力してください。", isConflict: false });
      return;
    }
    setActionMessage(null);
    setActionError(null);
    setIsMutating(true);
    try {
      await correctWorkRecord(selectedStaffId, editingWorkId, {
        store_id: storeId,
        kind: editKind,
        span: { start: toTokyoIso(editStart), end: toTokyoIso(editEnd) },
        breaks: editBreaks,
        confirmed: editKind === "actual" ? editConfirmed : false,
        correction_reason: editReason.trim(),
      });
      setEditingWorkId(null);
      setActionMessage("勤務予定・実績を訂正しました。");
      await loadRecords(selectedStaffId);
    } catch (error) {
      setActionError({
        message: formatErrorMessage(error, "勤務予定・実績の訂正に失敗しました。"),
        isConflict: error instanceof ApiError && error.status === 409,
      });
    } finally {
      setIsMutating(false);
    }
  };

  const handleCalculateFte = async (e: FormEvent) => {
    e.preventDefault();
    setFteError(null);
    setIsCalculatingFte(true);
    try {
      const res = await calculateStoreFte(storeId, {
        purpose: ftePurpose.trim() || "人員配置基準",
        rule_version: fteRuleVersion.trim() || "令和6年度",
        period: {
          start: toTokyoIso(ftePeriodStart),
          end: toTokyoIso(ftePeriodEnd),
        },
        denominator_hours: fteDenominatorHours.trim() || "160",
        decimal_places:
          fteDecimalPlaces.trim() === "" ? 2 : Math.max(0, Math.min(6, Number(fteDecimalPlaces))),
        rounding: fteRounding,
        qualification_kinds: fteQualifications,
      });
      setFteResult(res);
    } catch (error) {
      setFteError(formatErrorMessage(error, "常勤換算（FTE）の集計に失敗しました。"));
    } finally {
      setIsCalculatingFte(false);
    }
  };

  return (
    <div {...stylex.props(s.root)}>
      {readOnly && (
        <Alert tone="info">
          法人一般者（閲覧専用）のため、勤務予定・実績の登録・確認・訂正は行えません。一覧の閲覧と常勤換算（FTE）集計のみ利用できます。
        </Alert>
      )}

      {/* セクションA: 店舗別シフト・勤務実績管理 */}
      <section aria-labelledby="store-attendance-heading" {...stylex.props(s.sectionCard)}>
        <div {...stylex.props(s.sectionHeader)}>
          <h3 id="store-attendance-heading" {...stylex.props(s.sectionHeading)}>
            {storeName} シフト・勤務実績
          </h3>
          {!readOnly && unconfirmedActualIds.length > 0 && (
            <Button
              type="button"
              variant="filled"
              size="sm"
              disabled={isMutating}
              onClick={() => void handleConfirmBatch()}
            >
              未確認実績を一括確認（{unconfirmedActualIds.length}件）
            </Button>
          )}
        </div>

        {staffOptions.length === 0 ? (
          <p {...stylex.props(s.mutedText)}>
            この店舗に所属または権限が割り当てられたスタッフがいません。
          </p>
        ) : (
          <>
            <div {...stylex.props(s.formRow)}>
              <Select
                label="対象スタッフ"
                items={staffSelectItems}
                value={selectedStaffId}
                onValueChange={(val) => {
                  if (typeof val === "string") {
                    setSelectedStaffId(val);
                    setEditingWorkId(null);
                    setActionError(null);
                    setActionMessage(null);
                  }
                }}
                style={formFieldWidths.name}
              />
            </div>

            {actionError && (
              <Alert
                tone="error"
                title={actionError.isConflict ? "勤務予定・実績が重複しています" : undefined}
                role="alert"
              >
                {actionError.message}
              </Alert>
            )}
            {actionMessage && <Alert tone="success">{actionMessage}</Alert>}

            {!readOnly && selectedStaffId && (
              <form onSubmit={handleRegister} {...stylex.props(s.sectionCard)}>
                <h4 {...stylex.props(s.subHeading)}>勤務予定・実績を登録</h4>
                <div {...stylex.props(s.formRow)}>
                  <Select
                    label="区分"
                    items={WORK_KIND_OPTIONS}
                    value={newKind}
                    onValueChange={(val) => {
                      if (val === "planned" || val === "actual") {
                        setNewKind(val);
                      }
                    }}
                    style={formFieldWidths.compactSelect}
                  />
                  <TextField
                    label="開始日時"
                    type="datetime-local"
                    value={newStart}
                    onValueChange={setNewStart}
                    style={formFieldWidths.dateTime}
                    required
                  />
                  <TextField
                    label="終了日時"
                    type="datetime-local"
                    value={newEnd}
                    onValueChange={setNewEnd}
                    style={formFieldWidths.dateTime}
                    required
                  />
                  <TextField
                    label="休憩開始（任意）"
                    type="datetime-local"
                    value={newBreakStart}
                    onValueChange={setNewBreakStart}
                    style={formFieldWidths.dateTime}
                  />
                  <TextField
                    label="休憩終了（任意）"
                    type="datetime-local"
                    value={newBreakEnd}
                    onValueChange={setNewBreakEnd}
                    style={formFieldWidths.dateTime}
                  />
                </div>
                {newKind === "actual" && (
                  <Checkbox
                    label="確認済みとして登録"
                    checked={newConfirmed}
                    onCheckedChange={(checked) => setNewConfirmed(Boolean(checked))}
                  />
                )}
                <div>
                  <Button type="submit" disabled={isMutating}>
                    {newKind === "planned" ? "勤務予定を登録" : "勤務実績を登録"}
                  </Button>
                </div>
              </form>
            )}

            {!readOnly && editingWorkId && (
              <form onSubmit={handleCorrectSubmit} {...stylex.props(s.sectionCard)}>
                <h4 {...stylex.props(s.subHeading)}>勤務予定・実績の訂正</h4>
                <div {...stylex.props(s.formRow)}>
                  <Select
                    label="訂正後の区分"
                    items={WORK_KIND_OPTIONS}
                    value={editKind}
                    onValueChange={(val) => {
                      if (val === "planned" || val === "actual") {
                        setEditKind(val);
                      }
                    }}
                    style={formFieldWidths.compactSelect}
                  />
                  <TextField
                    label="訂正後の開始日時"
                    type="datetime-local"
                    value={editStart}
                    onValueChange={setEditStart}
                    style={formFieldWidths.dateTime}
                    required
                  />
                  <TextField
                    label="訂正後の終了日時"
                    type="datetime-local"
                    value={editEnd}
                    onValueChange={setEditEnd}
                    style={formFieldWidths.dateTime}
                    required
                  />
                  <TextField
                    label="訂正理由"
                    value={editReason}
                    onValueChange={setEditReason}
                    style={formFieldWidths.longText}
                    required
                  />
                </div>
                {editKind === "actual" && (
                  <Checkbox
                    label="訂正後の確認状態（確認済み）"
                    checked={editConfirmed}
                    onCheckedChange={(checked) => setEditConfirmed(Boolean(checked))}
                  />
                )}
                <div {...stylex.props(s.formRow)}>
                  <Button type="submit" disabled={isMutating}>
                    訂正を保存
                  </Button>
                  <Button
                    type="button"
                    variant="outlined"
                    disabled={isMutating}
                    onClick={() => setEditingWorkId(null)}
                  >
                    キャンセル
                  </Button>
                </div>
              </form>
            )}

            {isLoadingRecords ? (
              <Spinner label="勤務予定・実績を読み込み中…" showLabel />
            ) : recordsError ? (
              <Alert tone="error" role="alert">
                {recordsError}
              </Alert>
            ) : records.length === 0 ? (
              <p {...stylex.props(s.mutedText)}>
                対象スタッフのこの店舗における勤務予定・実績はありません。
              </p>
            ) : (
              <div {...stylex.props(s.tableWrapper)}>
                <table {...stylex.props(s.table)}>
                  <thead>
                    <tr>
                      <th {...stylex.props(s.th)}>区分</th>
                      <th {...stylex.props(s.th)}>勤務時間帯</th>
                      <th {...stylex.props(s.th)}>確認状態</th>
                      <th {...stylex.props(s.th)}>訂正理由</th>
                      {!readOnly && <th {...stylex.props(s.th)}>操作</th>}
                    </tr>
                  </thead>
                  <tbody>
                    {records.map((rec) => (
                      <tr key={rec.id}>
                        <td {...stylex.props(s.td)}>
                          <Badge tone="neutral">
                            {rec.data.kind === "planned" ? "予定" : "実績"}
                          </Badge>
                        </td>
                        <td {...stylex.props(s.td)}>
                          {rec.data.span.start} ～ {rec.data.span.end}
                        </td>
                        <td {...stylex.props(s.td)}>
                          {rec.data.kind === "planned" ? (
                            <Badge tone="neutral">予定</Badge>
                          ) : rec.data.confirmed ? (
                            <Badge tone="success">確認済み</Badge>
                          ) : (
                            <Badge tone="danger">未確認</Badge>
                          )}
                        </td>
                        <td {...stylex.props(s.td)}>{rec.correction_reason ?? "—"}</td>
                        {!readOnly && (
                          <td {...stylex.props(s.td)}>
                            <div {...stylex.props(s.formRow)}>
                              {rec.data.kind === "actual" && !rec.data.confirmed && (
                                <Button
                                  type="button"
                                  variant="filled"
                                  size="sm"
                                  disabled={isMutating}
                                  onClick={() => void handleConfirmSingle(rec.id)}
                                >
                                  確認済みにする
                                </Button>
                              )}
                              <Button
                                type="button"
                                variant="outlined"
                                size="sm"
                                disabled={isMutating}
                                onClick={() => openEdit(rec)}
                              >
                                訂正
                              </Button>
                            </div>
                          </td>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </section>

      {/* セクションB: 店舗別常勤換算（FTE）集計 */}
      <section aria-labelledby="store-fte-heading" {...stylex.props(s.sectionCard)}>
        <h3 id="store-fte-heading" {...stylex.props(s.sectionHeading)}>
          {storeName} 常勤換算（FTE）集計
        </h3>

        <form onSubmit={handleCalculateFte} {...stylex.props(s.sectionCard)}>
          <div {...stylex.props(s.formRow)}>
            <TextField
              label="集計目的"
              value={ftePurpose}
              onValueChange={setFtePurpose}
              style={formFieldWidths.referenceCode}
              required
            />
            <TextField
              label="制度版"
              value={fteRuleVersion}
              onValueChange={setFteRuleVersion}
              style={formFieldWidths.compactSelect}
              required
            />
            <TextField
              label="集計開始日時"
              type="datetime-local"
              value={ftePeriodStart}
              onValueChange={setFtePeriodStart}
              style={formFieldWidths.dateTime}
              required
            />
            <TextField
              label="集計終了日時"
              type="datetime-local"
              value={ftePeriodEnd}
              onValueChange={setFtePeriodEnd}
              style={formFieldWidths.dateTime}
              required
            />
          </div>
          <div {...stylex.props(s.formRow)}>
            <TextField
              label="分母時間（時間）"
              type="number"
              value={fteDenominatorHours}
              onValueChange={setFteDenominatorHours}
              style={formFieldWidths.twoDigitsNumber}
              required
            />
            <TextField
              label="小数点以下桁数"
              type="number"
              value={fteDecimalPlaces}
              onValueChange={setFteDecimalPlaces}
              style={formFieldWidths.twoDigitsNumber}
              required
            />
            <Select
              label="丸め方式"
              items={ROUNDING_OPTIONS}
              value={fteRounding}
              onValueChange={(val) => {
                if (val === "down" || val === "half_up" || val === "up") {
                  setFteRounding(val);
                }
              }}
              style={formFieldWidths.compactSelect}
            />
          </div>
          <div>
            <p {...stylex.props(s.mutedText)}>対象資格フィルタ（未選択時は全資格を対象）</p>
            <div {...stylex.props(s.checkboxRow)}>
              {FTE_QUALIFICATION_OPTIONS.map((qual) => (
                <Checkbox
                  key={qual}
                  label={qual}
                  checked={fteQualifications.includes(qual)}
                  onCheckedChange={(checked) => {
                    setFteQualifications((prev) =>
                      checked
                        ? prev.includes(qual)
                          ? prev
                          : [...prev, qual]
                        : prev.filter((item) => item !== qual),
                    );
                  }}
                />
              ))}
            </div>
          </div>
          <div>
            <Button type="submit" disabled={isCalculatingFte}>
              {isCalculatingFte ? "集計中…" : "常勤換算を集計"}
            </Button>
          </div>
        </form>

        {fteError && (
          <Alert tone="error" role="alert">
            {fteError}
          </Alert>
        )}

        {fteResult && (
          <>
            <div {...stylex.props(s.summaryBox)}>
              <strong>常勤換算数（FTE）: {fteResult.full_time_equivalents}</strong>
              <span>合計実労働時間: {formatHoursFromSeconds(fteResult.net_work_seconds)}</span>
              <span>対象根拠件数: {fteResult.contributions.length}件</span>
            </div>

            {fteResult.contributions.length === 0 ? (
              <p {...stylex.props(s.mutedText)}>
                指定条件・対象資格に該当する確認済みの勤務実績はありません。
              </p>
            ) : (
              <div {...stylex.props(s.tableWrapper)}>
                <table {...stylex.props(s.table)}>
                  <thead>
                    <tr>
                      <th {...stylex.props(s.th)}>スタッフ名</th>
                      <th {...stylex.props(s.th)}>対象資格</th>
                      <th {...stylex.props(s.th)}>実労働時間</th>
                      <th {...stylex.props(s.th)}>実績ID / 記録日時</th>
                    </tr>
                  </thead>
                  <tbody>
                    {fteResult.contributions.map((contrib) => (
                      <tr key={contrib.work_id}>
                        <td {...stylex.props(s.td)}>{contrib.staff_name}</td>
                        <td {...stylex.props(s.td)}>
                          <div {...stylex.props(s.badgeRow)}>
                            {contrib.qualification_kinds.length > 0 ? (
                              contrib.qualification_kinds.map((kind) => (
                                <Badge key={kind} tone="neutral">
                                  {kind}
                                </Badge>
                              ))
                            ) : (
                              <span>—</span>
                            )}
                          </div>
                        </td>
                        <td {...stylex.props(s.td)}>
                          {formatHoursFromSeconds(contrib.net_work_seconds)}
                        </td>
                        <td {...stylex.props(s.td)}>
                          {contrib.work_id}（{contrib.recorded_at}）
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </section>
    </div>
  );
}
