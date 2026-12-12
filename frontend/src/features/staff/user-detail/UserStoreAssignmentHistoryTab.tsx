"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useState } from "react";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "../../../shared/ui/alert/Alert";
import { Button } from "../../../shared/ui/button/Button";
import { Select, type SelectOption } from "../../../shared/ui/select/Select";
import { TextField } from "../../../shared/ui/text-field/TextField";
import {
  cancelStaffRelation,
  changeStaffRelation,
  correctStaffRelation,
  endStaffRelation,
  fetchStaffRelationRevisions,
  registerStaffRelation,
  type StaffAppointmentHistory,
  type StaffAssignmentRelationInput,
  type StaffRelationHistory,
  vendorAssignmentHistoryActions,
} from "../api";
import {
  type AssignmentAppointmentEntry,
  type AssignmentHistoryEntry,
  exclusiveToLastDay,
  formatValidityPeriod,
  lastDayToExclusive,
} from "./assignmentHistory";
import { userDetailStyles as s } from "./UserDetailTwoPane.styles";
import { UserStoreAssignmentHistorySection } from "./UserStoreAssignmentHistorySection";

type AssignmentCategory = "regular" | "support" | "intern" | "other";

const ASSIGNMENT_CATEGORY_OPTIONS: readonly SelectOption[] = [
  { value: "regular", label: "通常配属" },
  { value: "support", label: "応援" },
  { value: "intern", label: "実習・研修" },
  { value: "other", label: "その他" },
];

function isAssignmentCategory(value: string): value is AssignmentCategory {
  return value === "regular" || value === "support" || value === "intern" || value === "other";
}

/** 配属履歴 API の応答を表示モデルへ変換する。 */
function toAssignmentHistoryEntry(history: StaffRelationHistory): AssignmentHistoryEntry {
  return {
    id: history.id,
    storeId: history.store_id,
    storeName: history.store_name,
    category: history.category,
    validFrom: history.valid_from,
    validTo: history.valid_to,
    effectiveValidTo: history.effective_valid_to,
    cancelled: history.cancelled,
    revisionCount: history.revision_count,
  };
}

/** 就任履歴 API の応答を表示モデルへ変換する。 */
function toAssignmentAppointmentEntry(
  history: StaffAppointmentHistory,
): AssignmentAppointmentEntry {
  return {
    id: history.id,
    storeId: history.store_id,
    storeName: history.store_name,
    validFrom: history.valid_from,
    validTo: history.valid_to,
  };
}

type HistoryAction =
  | { mode: "register" }
  | { mode: "correct" | "end" | "change" | "cancel"; entry: AssignmentHistoryEntry };

export interface UserStoreAssignmentHistoryTabProps {
  staffId: string;
  vendorCorporationId?: string;
  assignmentHistory: readonly StaffRelationHistory[];
  appointmentHistory: readonly StaffAppointmentHistory[];
  appointmentHistoryStatus?: "loading" | "error";
  availableStoreOptions: readonly SelectOption[];
  storeNameById: ReadonlyMap<string, string>;
  canEdit: boolean;
  isMutating: boolean;
  today: string;
  runMutation: (fn: () => Promise<void>, successText: string) => Promise<void>;
}

/**
 * ユーザー詳細の「配属履歴」タブ。
 * 年表の表示と、登録・訂正・終了・異動・取消の操作フォームを担う。
 * 画面の最終在籍日と API の排他的な valid_to はここで相互変換する。
 */
export function UserStoreAssignmentHistoryTab({
  staffId,
  vendorCorporationId,
  assignmentHistory,
  appointmentHistory,
  appointmentHistoryStatus,
  availableStoreOptions,
  storeNameById,
  canEdit,
  isMutating,
  today,
  runMutation,
}: UserStoreAssignmentHistoryTabProps) {
  const actions = vendorCorporationId
    ? vendorAssignmentHistoryActions(vendorCorporationId, staffId)
    : {
        register: (body: StaffAssignmentRelationInput) => registerStaffRelation(staffId, body),
        correct: (id: string, body: StaffAssignmentRelationInput) =>
          correctStaffRelation(staffId, id, body),
        end: (id: string, endDate: string) => endStaffRelation(staffId, id, endDate),
        change: (id: string, body: StaffAssignmentRelationInput) =>
          changeStaffRelation(staffId, id, body),
        cancel: (id: string) => cancelStaffRelation(staffId, id),
        fetchRevisions: (id: string) => fetchStaffRelationRevisions(staffId, id),
      };
  const [action, setAction] = useState<HistoryAction | null>(null);
  const [storeId, setStoreId] = useState("");
  const [category, setCategory] = useState<AssignmentCategory>("regular");
  const [validFrom, setValidFrom] = useState(today);
  const [lastDay, setLastDay] = useState("");
  const [formError, setFormError] = useState<string | null>(null);

  const openRegister = () => {
    setAction({ mode: "register" });
    setStoreId(availableStoreOptions[0]?.value ?? "");
    setCategory("regular");
    setValidFrom(today);
    setLastDay("");
    setFormError(null);
  };

  const openEntryAction = (
    entry: AssignmentHistoryEntry,
    mode: "correct" | "end" | "change" | "cancel",
  ) => {
    setAction({ mode, entry });
    setStoreId(entry.storeId ?? availableStoreOptions[0]?.value ?? "");
    setCategory(isAssignmentCategory(entry.category) ? entry.category : "other");
    setValidFrom(mode === "change" ? today : entry.validFrom);
    setLastDay(mode === "change" ? "" : (exclusiveToLastDay(entry.validTo) ?? ""));
    setFormError(null);
  };

  /** 最終在籍日（任意入力）を排他的な終了日へ変換する。不正な日付はエラーを返す。 */
  const resolveExclusiveEnd = (raw: string, required: boolean) => {
    const trimmed = raw.trim();
    if (!trimmed) {
      return required
        ? { ok: false as const, message: "最終在籍日を入力してください。" }
        : { ok: true as const, value: null };
    }
    const exclusive = lastDayToExclusive(trimmed);
    if (exclusive === null) {
      return { ok: false as const, message: "最終在籍日の形式が正しくありません。" };
    }
    return { ok: true as const, value: exclusive };
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!action) return;
    setFormError(null);

    if (action.mode === "cancel") {
      await runMutation(async () => {
        await actions.cancel(action.entry.id);
        setAction(null);
      }, "店舗配属を取り消しました。");
      return;
    }

    if (action.mode === "end") {
      const resolved = resolveExclusiveEnd(lastDay, true);
      if (!resolved.ok) {
        setFormError(resolved.message);
        return;
      }
      if (lastDay.trim() < action.entry.validFrom) {
        setFormError("最終在籍日は配属開始日以降にしてください。");
        return;
      }
      await runMutation(async () => {
        await actions.end(action.entry.id, resolved.value ?? "");
        setAction(null);
      }, "店舗配属を終了しました。");
      return;
    }

    if (!storeId) {
      setFormError("配属先店舗を選択してください。");
      return;
    }
    const resolved = resolveExclusiveEnd(lastDay, false);
    if (!resolved.ok) {
      setFormError(resolved.message);
      return;
    }
    if (resolved.value !== null && validFrom && lastDay.trim() < validFrom) {
      setFormError("最終在籍日は配属開始日以降にしてください。");
      return;
    }
    const payload: StaffAssignmentRelationInput = {
      kind: "assignment",
      store_id: storeId,
      category,
      valid_from: validFrom,
      valid_to: resolved.value,
    };
    if (action.mode === "register") {
      await runMutation(async () => {
        await actions.register(payload);
        setAction(null);
      }, "店舗配属を登録しました。");
    } else if (action.mode === "correct") {
      await runMutation(async () => {
        await actions.correct(action.entry.id, payload);
        setAction(null);
      }, "店舗配属を訂正しました。");
    } else {
      await runMutation(async () => {
        await actions.change(action.entry.id, payload);
        setAction(null);
      }, "店舗配属を異動・切り替えました。");
    }
  };

  const entries = assignmentHistory.map(toAssignmentHistoryEntry);
  const appointments = appointmentHistory.map(toAssignmentAppointmentEntry);

  return (
    <div {...stylex.props(s.pane)}>
      <h3 {...stylex.props(s.paneHeading)}>配属履歴</h3>
      <Alert tone="info">
        店舗配属の登録・異動だけでは店舗アクセスや業務操作権限は付与されません。権限と管理薬剤師の就任は個別に管理します。
      </Alert>
      <UserStoreAssignmentHistorySection
        key={`assignments-${staffId}`}
        entries={entries}
        appointments={appointments}
        appointmentHistoryStatus={appointmentHistoryStatus}
        today={today}
        canEdit={canEdit}
        isMutating={isMutating}
        onRegister={canEdit ? openRegister : undefined}
        onCorrect={canEdit ? (entry) => openEntryAction(entry, "correct") : undefined}
        onEnd={canEdit ? (entry) => openEntryAction(entry, "end") : undefined}
        onChange={canEdit ? (entry) => openEntryAction(entry, "change") : undefined}
        onCancel={canEdit ? (entry) => openEntryAction(entry, "cancel") : undefined}
        onLoadRevisions={async (entry) => {
          const revisions = await actions.fetchRevisions(entry.id);
          return revisions.map((revision) => ({
            id: revision.id,
            recordedAt: revision.recorded_at,
            recordedBy: revision.recorded_by,
            storeName: revision.store_id
              ? (storeNameById.get(revision.store_id) ??
                (revision.store_id === entry.storeId ? entry.storeName : null))
              : null,
            category: revision.category,
            validFrom: revision.valid_from,
            validTo: revision.valid_to,
            cancelled: revision.cancelled ?? false,
          }));
        }}
      />

      {canEdit && action && (
        <form onSubmit={handleSubmit} {...stylex.props(s.sectionCard)}>
          <h4 {...stylex.props(s.sectionHeading)}>
            {action.mode === "register" && "配属の登録"}
            {action.mode === "correct" && "店舗配属の訂正"}
            {action.mode === "end" && "店舗配属の終了"}
            {action.mode === "change" && "店舗配属の異動・切替"}
            {action.mode === "cancel" && "店舗配属の取消"}
          </h4>
          {formError && <Alert tone="error">{formError}</Alert>}
          {action.mode === "cancel" ? (
            <>
              <Alert tone="warning">
                {`${action.entry.storeName ?? action.entry.storeId ?? "店舗名不明"}への配属（${formatValidityPeriod(action.entry.validFrom, action.entry.validTo)}）を誤登録として取り消します。権限と管理薬剤師の就任には影響しません。`}
              </Alert>
              <div {...stylex.props(s.formRow)}>
                <Button type="submit" disabled={isMutating}>
                  取消を確定する
                </Button>
                <Button
                  type="button"
                  variant="outlined"
                  disabled={isMutating}
                  onClick={() => setAction(null)}
                >
                  キャンセル
                </Button>
              </div>
            </>
          ) : action.mode === "end" ? (
            <>
              <TextField
                label="配属の最終在籍日"
                type="date"
                value={lastDay}
                onValueChange={setLastDay}
                style={formFieldWidths.date}
                required
              />
              <div {...stylex.props(s.formRow)}>
                <Button type="submit" disabled={isMutating}>
                  配属終了を確定
                </Button>
                <Button
                  type="button"
                  variant="outlined"
                  disabled={isMutating}
                  onClick={() => setAction(null)}
                >
                  キャンセル
                </Button>
              </div>
            </>
          ) : (
            <>
              <div {...stylex.props(s.formRow)}>
                <Select
                  label={action.mode === "change" ? "異動先店舗" : "配属先店舗"}
                  items={[...availableStoreOptions]}
                  value={storeId}
                  onValueChange={(val) => {
                    if (typeof val === "string") setStoreId(val);
                  }}
                />
                <Select
                  label={action.mode === "register" ? "配属区分" : "変更後の配属区分"}
                  items={[...ASSIGNMENT_CATEGORY_OPTIONS]}
                  value={category}
                  onValueChange={(val) => {
                    if (typeof val === "string" && isAssignmentCategory(val)) {
                      setCategory(val);
                    }
                  }}
                />
                <TextField
                  label={action.mode === "register" ? "配属開始日" : "変更後の配属開始日"}
                  type="date"
                  value={validFrom}
                  onValueChange={setValidFrom}
                  style={formFieldWidths.date}
                  required
                />
                <TextField
                  label={
                    action.mode === "change" ? "変更後の最終在籍日（任意）" : "最終在籍日（任意）"
                  }
                  type="date"
                  value={lastDay}
                  onValueChange={setLastDay}
                  style={formFieldWidths.date}
                />
              </div>
              <div {...stylex.props(s.formRow)}>
                <Button type="submit" disabled={isMutating}>
                  {action.mode === "register" && "登録を保存"}
                  {action.mode === "correct" && "配属訂正を保存"}
                  {action.mode === "change" && "異動・切替を保存"}
                </Button>
                <Button
                  type="button"
                  variant="outlined"
                  disabled={isMutating}
                  onClick={() => setAction(null)}
                >
                  キャンセル
                </Button>
              </div>
            </>
          )}
        </form>
      )}
    </div>
  );
}
