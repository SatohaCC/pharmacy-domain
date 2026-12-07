"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError } from "../../../shared/lib/api/apiClient";
import { Alert } from "../../../shared/ui/alert/Alert";
import { Badge } from "../../../shared/ui/badge/Badge";
import { Button } from "../../../shared/ui/button/Button";
import { Checkbox } from "../../../shared/ui/checkbox/Checkbox";
import { Select, type SelectOption } from "../../../shared/ui/select/Select";
import { TextField } from "../../../shared/ui/text-field/TextField";
import {
  correctAppointment,
  fetchAppointmentAssessment,
  type ManagingPharmacistAssessment,
  registerAppointment,
  type StaffAppointment,
} from "../api";
import { userDetailStyles as s } from "./UserDetailTwoPane.styles";

type DeclarationStatus = "unreported" | "declared" | "confirmed";
type NotificationStatus = "notified" | "not_notified";

const DECLARATION_OPTIONS: readonly SelectOption[] = [
  { value: "", label: "未設定" },
  { value: "unreported", label: "未申告" },
  { value: "declared", label: "他法人兼務申告あり" },
  { value: "confirmed", label: "管理者確認済み" },
];

const NOTIFICATION_STATUS_OPTIONS: readonly SelectOption[] = [
  { value: "notified", label: "施設基準の届出あり" },
  { value: "not_notified", label: "届出なし" },
];

function isDeclarationStatus(value: string): value is DeclarationStatus {
  return value === "unreported" || value === "declared" || value === "confirmed";
}

function formatDeclarationLabel(declaration: DeclarationStatus | null): string {
  switch (declaration) {
    case "unreported":
      return "未申告";
    case "declared":
      return "他法人兼務申告あり";
    case "confirmed":
      return "管理者確認済み";
    default:
      return "未記録";
  }
}

function formatMissingReason(code: ManagingPharmacistAssessment["missing"][number]): string {
  switch (code) {
    case "appointment":
      return "管理薬剤師の有効な就任記録がありません";
    case "pharmacy_experience":
      return "保険薬局での勤務経験年数が要件を満たしていません";
    case "weekly_hours":
      return "週所定労働時間が要件を満たしていません";
    case "continuous_tenure":
      return "当該店舗での継続在籍期間が要件を満たしていません";
  }
}

export interface UserManagingPharmacistSectionProps {
  staffId: string;
  storeId: string;
  storeName: string;
  canEdit: boolean;
  isMutating: boolean;
  today: string;
  hasPharmacistQualification: boolean;
  appointments: readonly StaffAppointment[];
  onOpenQualificationsTab: () => void;
  onWarnings: (messages: string[]) => void;
  runMutation: (fn: () => Promise<void>, successText: string) => Promise<void>;
}

/** 選択中店舗の管理薬剤師任命・訂正・終了・他法人兼務申告確認・要件評価セクション。 */
export function UserManagingPharmacistSection({
  staffId,
  storeId,
  storeName,
  canEdit,
  isMutating,
  today,
  hasPharmacistQualification,
  appointments,
  onOpenQualificationsTab,
  onWarnings,
  runMutation,
}: UserManagingPharmacistSectionProps) {
  // 新規任命フォーム
  const [validFrom, setValidFrom] = useState(today);
  const [validTo, setValidTo] = useState("");
  const [tenureFrom, setTenureFrom] = useState(today);
  const [weeklyHours, setWeeklyHours] = useState("40");
  const [declaration, setDeclaration] = useState<"" | DeclarationStatus>("");
  const [grantStoreAdmin, setGrantStoreAdmin] = useState(true);

  // 既存任命の訂正・終了・兼務申告確認フォーム
  const [editingApptId, setEditingApptId] = useState<string | null>(null);
  const [editValidFrom, setEditValidFrom] = useState(today);
  const [editValidTo, setEditValidTo] = useState("");
  const [editTenureFrom, setEditTenureFrom] = useState(today);
  const [editTenureTo, setEditTenureTo] = useState("");
  const [editWeeklyHours, setEditWeeklyHours] = useState("40");
  const [editDeclaration, setEditDeclaration] = useState<"" | DeclarationStatus>("");

  // 要件評価 (/assessment)
  const [notificationStatus, setNotificationStatus] = useState<NotificationStatus>("notified");
  const [assessment, setAssessment] = useState<ManagingPharmacistAssessment | null>(null);
  const [isAssessing, setIsAssessing] = useState(false);
  const [assessmentError, setAssessmentError] = useState<string | null>(null);

  const runAssessment = useCallback(
    async (nextNotificationStatus: NotificationStatus, signal?: AbortSignal) => {
      setAssessmentError(null);
      setIsAssessing(true);
      try {
        const res = await fetchAppointmentAssessment(
          staffId,
          {
            store_id: storeId,
            as_of: today,
            notification_status: nextNotificationStatus,
          },
          signal,
        );
        if (!signal?.aborted) {
          setAssessment(res);
        }
      } catch (error) {
        if (signal?.aborted) return;
        const msg =
          error instanceof ApiError
            ? error.message
            : error instanceof Error && error.message
              ? error.message
              : "要件評価の取得に失敗しました。";
        setAssessmentError(msg);
      } finally {
        if (!signal?.aborted) {
          setIsAssessing(false);
        }
      }
    },
    [staffId, storeId, today],
  );

  useEffect(() => {
    if (appointments.length === 0) return;
    const controller = new AbortController();
    void runAssessment(notificationStatus, controller.signal);
    return () => controller.abort();
  }, [appointments.length, notificationStatus, runAssessment]);

  const openEditAppointment = (appt: StaffAppointment) => {
    setEditingApptId(appt.id);
    setEditValidFrom(appt.data.valid_from);
    setEditValidTo(appt.data.valid_to ?? "");
    setEditTenureFrom(appt.data.tenure_from);
    setEditTenureTo(appt.data.tenure_to ?? "");
    setEditWeeklyHours(appt.data.weekly_hours);
    setEditDeclaration(appt.data.declaration ?? "");
  };

  const handleAppoint = async (e: FormEvent) => {
    e.preventDefault();
    onWarnings([]);
    await runMutation(async () => {
      const result = await registerAppointment(staffId, {
        store_id: storeId,
        valid_from: validFrom,
        valid_to: validTo.trim() || null,
        tenure_from: tenureFrom,
        weekly_hours: weeklyHours.trim() || "40",
        ...(declaration ? { declaration } : {}),
        grant_store_admin: grantStoreAdmin,
      });
      if (result.requirement_warning_messages && result.requirement_warning_messages.length > 0) {
        onWarnings(result.requirement_warning_messages);
      }
    }, `${storeName}の管理薬剤師として任命しました。`);
  };

  const handleCorrectAppointment = async (e: FormEvent) => {
    e.preventDefault();
    if (!editingApptId) return;
    onWarnings([]);
    await runMutation(async () => {
      const result = await correctAppointment(staffId, editingApptId, {
        store_id: storeId,
        valid_from: editValidFrom,
        valid_to: editValidTo.trim() || null,
        tenure_from: editTenureFrom,
        tenure_to: editTenureTo.trim() || null,
        weekly_hours: editWeeklyHours.trim() || "40",
        declaration: editDeclaration || null,
      });
      if (result.requirement_warning_messages && result.requirement_warning_messages.length > 0) {
        onWarnings(result.requirement_warning_messages);
      }
      setEditingApptId(null);
      void runAssessment(notificationStatus);
    }, `${storeName}の管理薬剤師情報を更新しました。`);
  };

  return (
    <div {...stylex.props(s.sectionCard)}>
      <h4 {...stylex.props(s.sectionHeading)}>管理薬剤師・要件評価</h4>

      {/* 既存の管理薬剤師就任一覧 */}
      {appointments.length > 0 && (
        <table {...stylex.props(s.table)}>
          <thead>
            <tr>
              <th {...stylex.props(s.th)}>就任期間</th>
              <th {...stylex.props(s.th)}>週所定時間</th>
              <th {...stylex.props(s.th)}>他法人兼務申告</th>
              {canEdit && <th {...stylex.props(s.th)}>操作</th>}
            </tr>
          </thead>
          <tbody>
            {appointments.map((appt) => (
              <tr key={appt.id}>
                <td {...stylex.props(s.td)}>
                  {appt.data.valid_from} ～ {appt.data.valid_to ?? "無期限"}
                </td>
                <td {...stylex.props(s.td)}>{appt.data.weekly_hours}時間</td>
                <td {...stylex.props(s.td)}>
                  <Badge
                    tone={
                      appt.data.declaration === "confirmed"
                        ? "success"
                        : appt.data.declaration === "declared"
                          ? "danger"
                          : "neutral"
                    }
                  >
                    {formatDeclarationLabel(appt.data.declaration)}
                  </Badge>
                </td>
                {canEdit && (
                  <td {...stylex.props(s.td)}>
                    <Button
                      type="button"
                      variant="outlined"
                      size="sm"
                      disabled={isMutating}
                      onClick={() => openEditAppointment(appt)}
                    >
                      訂正・退任・兼務確認
                    </Button>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {/* 既存就任の訂正・退任・兼務確認フォーム */}
      {canEdit && editingApptId && (
        <form onSubmit={handleCorrectAppointment} {...stylex.props(s.sectionCard)}>
          <h5 {...stylex.props(s.sectionHeading)}>管理薬剤師の訂正・退任・兼務確認</h5>
          <div {...stylex.props(s.formRow)}>
            <TextField
              label="訂正後の任命開始日"
              type="date"
              value={editValidFrom}
              onValueChange={setEditValidFrom}
              required
            />
            <TextField
              label="訂正後の在籍開始日"
              type="date"
              value={editTenureFrom}
              onValueChange={setEditTenureFrom}
              required
            />
            <TextField
              label="訂正後の在籍終了日（任意）"
              type="date"
              value={editTenureTo}
              onValueChange={setEditTenureTo}
            />
            <TextField
              label="訂正後の終了日（退任日・任意）"
              type="date"
              value={editValidTo}
              onValueChange={setEditValidTo}
            />
            <TextField
              label="訂正後の週所定労働時間"
              value={editWeeklyHours}
              onValueChange={setEditWeeklyHours}
              required
            />
            <Select
              label="他法人兼務申告・確認"
              items={DECLARATION_OPTIONS}
              value={editDeclaration}
              onValueChange={(val) => {
                if (val === "" || (typeof val === "string" && isDeclarationStatus(val))) {
                  setEditDeclaration(val);
                }
              }}
            />
          </div>
          <div {...stylex.props(s.formRow)}>
            <Button type="submit" disabled={isMutating}>
              就任更新を保存
            </Button>
            <Button
              type="button"
              variant="outlined"
              disabled={isMutating}
              onClick={() => setEditingApptId(null)}
            >
              キャンセル
            </Button>
          </div>
        </form>
      )}

      {/* 施設基準要件評価 */}
      <div {...stylex.props(s.sectionCard)}>
        <h5 {...stylex.props(s.sectionHeading)}>施設基準 要件評価</h5>
        <div {...stylex.props(s.formRow)}>
          <Select
            label="施設基準の届出状態"
            items={NOTIFICATION_STATUS_OPTIONS}
            value={notificationStatus}
            onValueChange={(val) => {
              if (val === "notified" || val === "not_notified") {
                setNotificationStatus(val);
                setAssessment(null);
                setAssessmentError(null);
              }
            }}
          />
          <Button
            type="button"
            variant="outlined"
            size="sm"
            disabled={isAssessing}
            onClick={() => void runAssessment(notificationStatus)}
          >
            {isAssessing ? "評価中…" : "要件を評価"}
          </Button>
        </div>
        {assessmentError && <Alert tone="error">{assessmentError}</Alert>}
        {assessment &&
          (assessment.status === "compliant" ? (
            <Alert tone="success">管理薬剤師の施設基準要件を充足しています。</Alert>
          ) : assessment.status === "not_applicable" ? (
            <Alert tone="info">届出なしのため本要件は適用対象外です。</Alert>
          ) : (
            <Alert tone="error" title="管理薬剤師の要件不足があります">
              <ul>
                {assessment.missing.map((code) => (
                  <li key={code}>{formatMissingReason(code)}</li>
                ))}
              </ul>
            </Alert>
          ))}
      </div>

      {/* 新規任命フォーム（法人管理者のみ） */}
      {canEdit && (
        <form onSubmit={handleAppoint} {...stylex.props(s.sectionCard)}>
          <h5 {...stylex.props(s.sectionHeading)}>管理薬剤師として指定</h5>
          {!hasPharmacistQualification && (
            <Alert tone="info">
              管理薬剤師の任命には薬剤師資格が必要です。{" "}
              <Button variant="text" size="sm" onClick={onOpenQualificationsTab}>
                資格・免許タブを開く
              </Button>
            </Alert>
          )}
          <div {...stylex.props(s.formRow)}>
            <TextField
              label="任命開始日"
              type="date"
              value={validFrom}
              onValueChange={setValidFrom}
              required
            />
            <TextField
              label="当該店舗在籍開始日"
              type="date"
              value={tenureFrom}
              onValueChange={setTenureFrom}
              required
            />
            <TextField
              label="終了日（任意）"
              type="date"
              value={validTo}
              onValueChange={setValidTo}
            />
            <TextField
              label="週所定労働時間"
              value={weeklyHours}
              onValueChange={setWeeklyHours}
              required
            />
            <Select
              label="他法人兼務申告（任意）"
              items={DECLARATION_OPTIONS}
              value={declaration}
              onValueChange={(val) => {
                if (val === "" || (typeof val === "string" && isDeclarationStatus(val))) {
                  setDeclaration(val);
                }
              }}
            />
          </div>
          <Checkbox
            label="店舗管理者権限も同時付与"
            checked={grantStoreAdmin}
            onCheckedChange={(checked) => setGrantStoreAdmin(Boolean(checked))}
          />
          <div>
            <Button type="submit" disabled={isMutating}>
              管理薬剤師に任命
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}
