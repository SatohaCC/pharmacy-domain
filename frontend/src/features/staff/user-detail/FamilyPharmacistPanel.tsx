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
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import {
  assessFamilyPharmacist,
  assessFamilyPharmacistAsStoreAdmin,
  type FamilyPharmacistAssessment,
  fetchFamilyPharmacistAssessments,
  fetchVendorFamilyPharmacistAssessments,
  finalizeFamilyPharmacistAssessment,
  finalizeFamilyPharmacistAssessmentAsStoreAdmin,
} from "../api";
import { userDetailStyles as s } from "./UserDetailTwoPane.styles";

export interface FamilyPharmacistPanelProps {
  /** 対象スタッフ ID。 */
  staffId: string;
  /** ベンダー操作時の法人 ID。 */
  corporationId?: string;
  /** 評価・確定の実行方法（参照専用は実行不可）。 */
  assessMode: "admin" | "store-admin" | "readonly";
  /** 店舗選択肢（任意）。 */
  stores?: ReadonlyArray<{ id: string; name: string }>;
}

const PERSON_REQUIREMENTS = [
  { key: "weekly_hours", label: "週勤務時間（31時間以上）" },
  { key: "store_tenure", label: "店舗在籍（6か月以上）" },
  { key: "pharmacy_experience", label: "薬局勤務経験（3年以上）" },
  { key: "certified_pharmacist", label: "認定薬剤師（確認済み）" },
  { key: "community_activity", label: "地域活動実績（確認済み）" },
] as const;

const STORE_REQUIREMENTS = [
  { key: "full_time_average_tenure", label: "常勤平均在籍（1年以上）" },
  { key: "managing_pharmacist_tenure", label: "管理薬剤師在籍（3年以上）" },
] as const;

function sectionTone(missingCount: number): "success" | "danger" {
  return missingCount === 0 ? "success" : "danger";
}

const EMPTY_STORES: ReadonlyArray<{ id: string; name: string }> = [];

/** かかりつけ薬剤師要件を評価し、本人・店舗・未確認根拠を分けて表示するパネル。 */
export function FamilyPharmacistPanel({
  staffId,
  corporationId,
  assessMode,
  stores = EMPTY_STORES,
}: FamilyPharmacistPanelProps) {
  const isVendor = Boolean(corporationId);
  const canAssess = assessMode !== "readonly";
  const [storeId, setStoreId] = useState("");
  const [asOf, setAsOf] = useState(() => formatBusinessDateInTokyo());
  const [feedback, setFeedback] = useState<{ tone: "success" | "error"; text: string } | null>(
    null,
  );

  const storeOptions = useMemo(
    () => stores.map((store) => ({ value: store.id, label: store.name })),
    [stores],
  );

  const queryKey = useMemo(
    () => ["staff", "family-pharmacist", corporationId ?? "", staffId] as const,
    [corporationId, staffId],
  );

  const listQuery = useAppQuery({
    queryKey,
    queryFn: ({ signal }) => {
      if (isVendor && corporationId) {
        return fetchVendorFamilyPharmacistAssessments(corporationId, staffId, signal);
      }
      return fetchFamilyPharmacistAssessments(staffId, signal);
    },
    enabled: Boolean(staffId),
    retry: false,
  });

  const assessMutation = useAppMutation({
    mutationFn: (body: { store_id: string; as_of: string }) => {
      if (assessMode === "store-admin") {
        return assessFamilyPharmacistAsStoreAdmin(staffId, body);
      }
      return assessFamilyPharmacist(staffId, body);
    },
    invalidateKeys: [queryKey],
    onSuccess: () => {
      setFeedback({ tone: "success", text: "要件を評価しました。" });
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "要件の評価に失敗しました。";
      setFeedback({ tone: "error", text: msg });
    },
  });

  const finalizeMutation = useAppMutation({
    mutationFn: (assessmentId: string) => {
      if (assessMode === "store-admin") {
        return finalizeFamilyPharmacistAssessmentAsStoreAdmin(staffId, assessmentId);
      }
      return finalizeFamilyPharmacistAssessment(staffId, assessmentId);
    },
    invalidateKeys: [queryKey],
    onSuccess: () => {
      setFeedback({ tone: "success", text: "要件評価を確定しました。" });
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "要件評価の確定に失敗しました。";
      setFeedback({ tone: "error", text: msg });
    },
  });

  const handleAssess = (event: FormEvent) => {
    event.preventDefault();
    setFeedback(null);
    assessMutation.mutate({ store_id: storeId, as_of: asOf });
  };

  const assessments = listQuery.data ?? [];

  return (
    <div {...stylex.props(s.pane)}>
      <div {...stylex.props(s.paneHeader)}>
        <h3 {...stylex.props(s.paneHeading)}>かかりつけ薬剤師要件評価</h3>
        <div {...stylex.props(s.summaryActions)}>
          <Badge tone="neutral">要件評価: {assessments.length}件</Badge>
        </div>
      </div>

      {feedback && <Alert tone={feedback.tone}>{feedback.text}</Alert>}

      {canAssess && (
        <form aria-label="要件を評価" onSubmit={handleAssess} {...stylex.props(s.sectionCard)}>
          <h4 {...stylex.props(s.sectionHeading)}>要件を評価</h4>
          <div {...stylex.props(s.formRow)}>
            {storeOptions.length > 0 ? (
              <Select
                label="対象店舗"
                items={storeOptions}
                value={storeId}
                onValueChange={(val) => {
                  if (typeof val === "string") setStoreId(val);
                }}
                style={formFieldWidths.compactSelect}
              />
            ) : (
              <TextField
                label="対象店舗ID"
                value={storeId}
                onValueChange={setStoreId}
                style={formFieldWidths.referenceCode}
                required
              />
            )}
            <TextField
              label="基準日"
              type="date"
              value={asOf}
              onValueChange={setAsOf}
              style={formFieldWidths.date}
              required
            />
          </div>
          <div>
            <Button type="submit" disabled={assessMutation.isPending || !storeId || !asOf}>
              {assessMutation.isPending ? "評価中…" : "評価を実行"}
            </Button>
          </div>
        </form>
      )}

      {listQuery.isLoading ? (
        <Spinner label="要件評価を読み込んでいます。" />
      ) : listQuery.errorMessage ? (
        <Alert tone="error">要件評価の取得に失敗しました。</Alert>
      ) : assessments.length === 0 ? (
        <div {...stylex.props(s.emptyState)}>登録済みの要件評価はありません。</div>
      ) : (
        <ul>
          {assessments.map((assessment) => (
            <AssessmentCard
              key={assessment.id}
              assessment={assessment}
              canAssess={canAssess}
              isFinalizing={finalizeMutation.isPending}
              onFinalize={() => {
                setFeedback(null);
                finalizeMutation.mutate(assessment.id);
              }}
            />
          ))}
        </ul>
      )}
    </div>
  );
}

function AssessmentCard({
  assessment,
  canAssess,
  isFinalizing,
  onFinalize,
}: {
  assessment: FamilyPharmacistAssessment;
  canAssess: boolean;
  isFinalizing: boolean;
  onFinalize: () => void;
}) {
  return (
    <li {...stylex.props(s.sectionCard)}>
      <div {...stylex.props(s.paneHeader)}>
        <h4 {...stylex.props(s.sectionHeading)}>
          基準日 {assessment.as_of}（{assessment.store_id}）
        </h4>
        <div {...stylex.props(s.summaryActions)}>
          <Badge tone={assessment.finalized ? "success" : "neutral"}>
            {assessment.finalized ? "確定済み" : "未確定"}
          </Badge>
        </div>
      </div>

      <h5 {...stylex.props(s.sectionHeading)}>
        本人要件{" "}
        <Badge tone={sectionTone(assessment.person_missing.length)}>
          {assessment.person_missing.length === 0 ? "充足" : "不足あり"}
        </Badge>
      </h5>
      <ul>
        {PERSON_REQUIREMENTS.map((item) => (
          <li key={item.key}>
            {item.label}：{assessment.person_missing.includes(item.key) ? "不足" : "充足"}
          </li>
        ))}
      </ul>

      <h5 {...stylex.props(s.sectionHeading)}>
        店舗要件{" "}
        <Badge tone={sectionTone(assessment.store_missing.length)}>
          {assessment.store_missing.length === 0 ? "充足" : "不足あり"}
        </Badge>
      </h5>
      <ul>
        {STORE_REQUIREMENTS.map((item) => (
          <li key={item.key}>
            {item.label}：{assessment.store_missing.includes(item.key) ? "不足" : "充足"}
          </li>
        ))}
      </ul>

      <h5 {...stylex.props(s.sectionHeading)}>
        未確認根拠{" "}
        <Badge tone={sectionTone(assessment.unverified_evidence_ids.length)}>
          {assessment.unverified_evidence_ids.length === 0 ? "なし" : "あり"}
        </Badge>
      </h5>
      {assessment.unverified_evidence_ids.length === 0 ? (
        <p>未確認の根拠はありません。</p>
      ) : (
        <ul>
          {assessment.unverified_evidence_ids.map((evidenceId) => (
            <li key={evidenceId}>{evidenceId}</li>
          ))}
        </ul>
      )}

      <p>{assessment.tenure_basis}</p>

      {canAssess && !assessment.finalized && (
        <div>
          <Button type="button" disabled={isFinalizing} onClick={onFinalize}>
            {isFinalizing ? "確定中…" : "確定する"}
          </Button>
        </div>
      )}
    </li>
  );
}
