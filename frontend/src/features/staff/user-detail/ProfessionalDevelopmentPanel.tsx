"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useMemo, useState } from "react";
import { ApiError } from "@/shared/lib/api/apiClient";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import {
  fetchMyProfessionalDevelopment,
  fetchStaffProfessionalDevelopment,
  fetchVendorStaffProfessionalDevelopment,
  type ProfessionalDevelopmentRecord,
  registerMyProfessionalDevelopment,
  registerStaffProfessionalDevelopment,
  registerVendorStaffProfessionalDevelopment,
  verifyStaffProfessionalDevelopment,
  verifyVendorStaffProfessionalDevelopment,
} from "../api";
import { userDetailStyles as s } from "./UserDetailTwoPane.styles";

type CategoryValue = ProfessionalDevelopmentRecord["category"];
type VerificationValue = ProfessionalDevelopmentRecord["verification_status"];

export interface ProfessionalDevelopmentPanelProps {
  /** 表示・操作モード。 */
  mode: "self" | "staff_manage" | "readonly";
  /** 対象スタッフ ID（self 以外のモードでは必須）。 */
  staffId?: string;
  /** ベンダー操作時の法人 ID。 */
  corporationId?: string;
}

const CATEGORY_OPTIONS: readonly SelectOption[] = [
  { value: "certification_renewal", label: "認定資格の取得・更新" },
  { value: "training", label: "研修実績" },
  { value: "community_activity", label: "地域活動実績" },
];

const CATEGORY_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: "all", label: "すべての種別" },
  ...CATEGORY_OPTIONS,
];

const VERIFICATION_FILTER_OPTIONS: readonly SelectOption[] = [
  { value: "all", label: "すべての確認状態" },
  { value: "verified", label: "確認済み" },
  { value: "unverified", label: "根拠未確認" },
  { value: "rejected", label: "差戻し" },
];

const FRAMEWORK_OPTIONS: readonly SelectOption[] = [
  { value: "かかりつけ薬剤師", label: "かかりつけ薬剤師" },
  { value: "地域支援体制加算", label: "地域支援体制加算" },
  { value: "薬局認定", label: "薬局認定" },
  { value: "実務実習受入", label: "実務実習受入" },
  { value: "その他", label: "その他" },
];

function categoryLabel(category: CategoryValue): string {
  switch (category) {
    case "certification_renewal":
      return "認定資格更新";
    case "training":
      return "研修実績";
    case "community_activity":
      return "地域活動実績";
  }
}

function verificationLabel(status: VerificationValue): string {
  switch (status) {
    case "verified":
      return "確認済み";
    case "unverified":
      return "根拠未確認";
    case "rejected":
      return "差戻し";
  }
}

function verificationTone(status: VerificationValue): "success" | "neutral" | "danger" {
  switch (status) {
    case "verified":
      return "success";
    case "unverified":
      return "neutral";
    case "rejected":
      return "danger";
  }
}

/** スタッフの資格更新・研修・地域活動実績を登録・確認するパネル。 */
export function ProfessionalDevelopmentPanel({
  mode,
  staffId = "",
  corporationId,
}: ProfessionalDevelopmentPanelProps) {
  const isSelf = mode === "self";
  const isVendor = Boolean(corporationId);
  const canEdit = mode === "self" || mode === "staff_manage";
  const canVerify = mode === "staff_manage";

  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [statusFilter, setStatusFilter] = useState<string>("all");

  const [category, setCategory] = useState<CategoryValue>("training");
  const [title, setTitle] = useState("");
  const [organizer, setOrganizer] = useState("");
  const [occurredOn, setOccurredOn] = useState(() => formatBusinessDateInTokyo());
  const [validFrom, setValidFrom] = useState(() => formatBusinessDateInTokyo());
  const [validTo, setValidTo] = useState("");
  const [framework, setFramework] = useState("かかりつけ薬剤師");
  const [evidenceRef, setEvidenceRef] = useState("");
  const [feedback, setFeedback] = useState<{ tone: "success" | "error"; text: string } | null>(
    null,
  );

  const queryKey = useMemo(
    () => ["staff", "professional-development", mode, corporationId ?? "", staffId] as const,
    [corporationId, mode, staffId],
  );

  const listQuery = useAppQuery({
    queryKey,
    queryFn: ({ signal }) => {
      if (isSelf) {
        return fetchMyProfessionalDevelopment({}, signal);
      }
      if (isVendor && corporationId) {
        return fetchVendorStaffProfessionalDevelopment(corporationId, staffId, {}, signal);
      }
      return fetchStaffProfessionalDevelopment(staffId, {}, signal);
    },
    enabled: isSelf || Boolean(staffId),
    retry: false,
  });

  const registerMutation = useAppMutation({
    mutationFn: (body: {
      category: CategoryValue;
      title: string;
      organizer: string;
      occurred_on: string;
      valid_from: string;
      valid_to: string | null;
      evaluation_framework: string;
      evidence_reference: string | null;
    }) => {
      if (isSelf) {
        return registerMyProfessionalDevelopment(body);
      }
      if (isVendor && corporationId) {
        return registerVendorStaffProfessionalDevelopment(corporationId, staffId, body);
      }
      return registerStaffProfessionalDevelopment(staffId, body);
    },
    invalidateKeys: [queryKey],
    onSuccess: () => {
      setTitle("");
      setOrganizer("");
      setValidTo("");
      setEvidenceRef("");
      setFeedback({ tone: "success", text: "資格更新・研修・地域活動実績を登録しました。" });
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "登録に失敗しました。";
      setFeedback({ tone: "error", text: msg });
    },
  });

  const verifyMutation = useAppMutation({
    mutationFn: (args: {
      recordId: string;
      verification_status: "verified" | "rejected";
      verification_note?: string | null;
    }) => {
      const payload = {
        verification_status: args.verification_status,
        verification_note: args.verification_note ?? null,
      };
      if (isVendor && corporationId) {
        return verifyVendorStaffProfessionalDevelopment(
          corporationId,
          staffId,
          args.recordId,
          payload,
        );
      }
      return verifyStaffProfessionalDevelopment(staffId, args.recordId, payload);
    },
    invalidateKeys: [queryKey],
    onSuccess: (updated) => {
      setFeedback({
        tone: "success",
        text: `「${updated.title}」を${verificationLabel(updated.verification_status)}に更新しました。`,
      });
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "確認状態の更新に失敗しました。";
      setFeedback({ tone: "error", text: msg });
    },
  });

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    setFeedback(null);
    registerMutation.mutate({
      category,
      title: title.trim(),
      organizer: organizer.trim(),
      occurred_on: occurredOn,
      valid_from: validFrom,
      valid_to: validTo.trim() ? validTo.trim() : null,
      evaluation_framework: framework,
      evidence_reference: evidenceRef.trim() ? evidenceRef.trim() : null,
    });
  };

  const records = listQuery.data ?? [];
  const filteredRecords = useMemo(
    () =>
      records.filter((r) => {
        if (categoryFilter !== "all" && r.category !== categoryFilter) return false;
        if (statusFilter !== "all" && r.verification_status !== statusFilter) return false;
        return true;
      }),
    [categoryFilter, records, statusFilter],
  );

  const verifiedCount = useMemo(
    () => records.filter((r) => r.verification_status === "verified").length,
    [records],
  );
  const unverifiedCount = useMemo(
    () => records.filter((r) => r.verification_status === "unverified").length,
    [records],
  );

  return (
    <div {...stylex.props(s.pane)}>
      <div {...stylex.props(s.paneHeader)}>
        <h3 {...stylex.props(s.paneHeading)}>資格更新・研修・地域活動実績</h3>
        <div {...stylex.props(s.summaryActions)}>
          <Badge tone="success">確認済み集計対象: {verifiedCount}件</Badge>
          {unverifiedCount > 0 && (
            <Badge tone="neutral">根拠未確認（集計外）: {unverifiedCount}件</Badge>
          )}
        </div>
      </div>

      {feedback && <Alert tone={feedback.tone}>{feedback.text}</Alert>}

      {canEdit && (isSelf || staffId) && (
        <form
          aria-label="資格更新・研修・地域活動実績を登録"
          onSubmit={handleSubmit}
          {...stylex.props(s.sectionCard)}
        >
          <h4 {...stylex.props(s.sectionHeading)}>資格更新・研修・地域活動実績を登録</h4>
          <div {...stylex.props(s.formRow)}>
            <Select
              label="実績種別"
              items={CATEGORY_OPTIONS}
              value={category}
              onValueChange={(val) => {
                if (
                  val === "certification_renewal" ||
                  val === "training" ||
                  val === "community_activity"
                ) {
                  setCategory(val);
                }
              }}
              style={formFieldWidths.compactSelect}
            />
            <TextField
              label="名称（研修名・認定資格名・活動名）"
              value={title}
              onValueChange={setTitle}
              style={formFieldWidths.longText}
              required
            />
            <TextField
              label="主催者・認定機関"
              value={organizer}
              onValueChange={setOrganizer}
              style={formFieldWidths.referenceCode}
              required
            />
          </div>
          <div {...stylex.props(s.formRow)}>
            <TextField
              label="開催日・取得日"
              type="date"
              value={occurredOn}
              onValueChange={setOccurredOn}
              style={formFieldWidths.date}
              required
            />
            <TextField
              label="有効開始日"
              type="date"
              value={validFrom}
              onValueChange={setValidFrom}
              style={formFieldWidths.date}
              required
            />
            <TextField
              label="有効終了日（任意）"
              type="date"
              value={validTo}
              onValueChange={setValidTo}
              style={formFieldWidths.date}
            />
            <Select
              label="利用する評価制度"
              items={FRAMEWORK_OPTIONS}
              value={framework}
              onValueChange={(val) => {
                if (typeof val === "string") setFramework(val);
              }}
              style={formFieldWidths.compactSelect}
            />
          </div>
          <div {...stylex.props(s.formRow)}>
            <TextField
              label="証憑（証明書番号・保管メモ・任意）"
              value={evidenceRef}
              onValueChange={setEvidenceRef}
              style={formFieldWidths.longText}
            />
          </div>
          <div>
            <Button type="submit" disabled={registerMutation.isPending}>
              {registerMutation.isPending ? "登録中…" : "実績を登録"}
            </Button>
          </div>
        </form>
      )}

      <div {...stylex.props(s.formRow)}>
        <Select
          label="種別で絞り込み"
          items={CATEGORY_FILTER_OPTIONS}
          value={categoryFilter}
          onValueChange={(val) => {
            if (typeof val === "string") setCategoryFilter(val);
          }}
          style={formFieldWidths.compactSelect}
        />
        <Select
          label="確認状態で絞り込み"
          items={VERIFICATION_FILTER_OPTIONS}
          value={statusFilter}
          onValueChange={(val) => {
            if (typeof val === "string") setStatusFilter(val);
          }}
          style={formFieldWidths.compactSelect}
        />
      </div>

      {listQuery.isLoading ? (
        <Spinner label="実績一覧を読み込み中…" showLabel />
      ) : listQuery.errorMessage ? (
        <Alert tone="error">{listQuery.errorMessage}</Alert>
      ) : filteredRecords.length === 0 ? (
        <div {...stylex.props(s.emptyState)}>
          該当する資格更新・研修・地域活動実績はありません。
        </div>
      ) : (
        <table {...stylex.props(s.table)}>
          <thead>
            <tr>
              <th {...stylex.props(s.th)}>種別</th>
              <th {...stylex.props(s.th)}>名称・主催者</th>
              <th {...stylex.props(s.th)}>有効期間</th>
              <th {...stylex.props(s.th)}>評価制度・証憑</th>
              <th {...stylex.props(s.th)}>確認状態</th>
              {canVerify && <th {...stylex.props(s.th)}>操作</th>}
            </tr>
          </thead>
          <tbody>
            {filteredRecords.map((item) => (
              <tr key={`${item.id}-${item.recorded_at}`}>
                <td {...stylex.props(s.td)}>
                  <Badge tone="neutral">{categoryLabel(item.category)}</Badge>
                </td>
                <td {...stylex.props(s.td)}>
                  <div>{item.title}</div>
                  <div>{item.organizer}</div>
                </td>
                <td {...stylex.props(s.td)}>
                  <div>実施/取得: {item.occurred_on}</div>
                  <div>
                    {item.valid_from} ～ {item.valid_to ?? "無期限"}
                  </div>
                </td>
                <td {...stylex.props(s.td)}>
                  <div>{item.evaluation_framework}</div>
                  <div>{item.evidence_reference ?? "証憑未登録"}</div>
                </td>
                <td {...stylex.props(s.td)}>
                  <Badge tone={verificationTone(item.verification_status)}>
                    {verificationLabel(item.verification_status)}
                  </Badge>
                </td>
                {canVerify && (
                  <td {...stylex.props(s.td)}>
                    <div {...stylex.props(s.summaryActions)}>
                      {item.verification_status !== "verified" && (
                        <Button
                          type="button"
                          variant="outlined"
                          size="sm"
                          disabled={verifyMutation.isPending || !item.evidence_reference}
                          onClick={() =>
                            verifyMutation.mutate({
                              recordId: item.id,
                              verification_status: "verified",
                            })
                          }
                        >
                          確認済みにする
                        </Button>
                      )}
                      {item.verification_status !== "rejected" && (
                        <Button
                          type="button"
                          variant="text"
                          size="sm"
                          disabled={verifyMutation.isPending}
                          onClick={() =>
                            verifyMutation.mutate({
                              recordId: item.id,
                              verification_status: "rejected",
                            })
                          }
                        >
                          差戻し
                        </Button>
                      )}
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
