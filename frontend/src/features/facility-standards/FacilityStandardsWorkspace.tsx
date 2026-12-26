"use client";

import * as stylex from "@stylexjs/stylex";
import { useMemo, useState } from "react";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { facilityStandardsWorkspaceStyles as s } from "./FacilityStandardsWorkspace.styles";
import type { ComplianceAssessment, ExternalSummary, FacilityNotification } from "./schemas";

const ALL_STORES_VALUE = "__all__";

const NOTIFICATION_KIND_OPTIONS: readonly SelectOption[] = [
  { value: "new", label: "新規" },
  { value: "change", label: "変更" },
  { value: "withdrawal", label: "辞退" },
];

export interface FacilityStandardsWorkspaceProps {
  storeId: string;
  storeOptions?: readonly SelectOption[];
  isLoadingStores?: boolean;
  showExternalSummaries?: boolean;
  viewerNotice?: string | null;
  summaries: ExternalSummary[];
  assessments: ComplianceAssessment[];
  notifications: FacilityNotification[];
  actionError: string | null;
  isWorking: boolean;
  isLoadingList?: boolean;
  readOnly?: boolean;
  selectedNotification?: FacilityNotification | null;
  isLoadingNotificationDetail?: boolean;
  onSelectNotification?: (notificationId: string) => void;
  onStoreIdChange: (storeId: string) => void;
  onRegisterSummary?: (input: {
    store_id: string;
    target_period_start: string;
    target_period_end: string;
    source_note: string;
    summary_values: Array<[string, string]>;
  }) => void;
  onAssess?: (input: {
    store_id: string;
    requirement_version_id: string;
    standard_code?: string;
    reasons: string[];
    evidence_refs: string[];
    external_summary_id?: string;
    group_assessment_id?: string;
    verified_evidence_ids: string[];
  }) => void;
  onDraft?: (input: {
    store_id: string;
    requirement_version_id: string;
    kind: string;
    assessment_id?: string;
    evidence_refs: string[];
    applicable_from?: string;
  }) => void;
  onTransition?: (
    notificationId: string,
    action: "submit" | "confirm" | "correct" | "withdraw",
  ) => void;
}

function splitRefs(value: string): string[] {
  return value
    .split(",")
    .map((part) => part.trim())
    .filter((part) => part.length > 0);
}

function assessmentBadgeTone(result: string): "success" | "danger" | "neutral" {
  if (result === "satisfied") return "success";
  if (result === "indeterminate" || result === "insufficient") return "danger";
  return "neutral";
}

function notificationBadgeTone(status: string): "success" | "danger" | "neutral" {
  if (status === "confirmed") return "success";
  if (status === "withdrawn") return "danger";
  return "neutral";
}

/** 施設基準の外部実績・適合性評価・届出手続の作業画面。readOnly 時は登録・実行・遷移操作を表示しない。 */
export function FacilityStandardsWorkspace({
  storeId,
  storeOptions,
  isLoadingStores = false,
  showExternalSummaries,
  viewerNotice = null,
  summaries,
  assessments,
  notifications,
  actionError,
  isWorking,
  isLoadingList = false,
  readOnly = false,
  selectedNotification = null,
  isLoadingNotificationDetail = false,
  onSelectNotification,
  onStoreIdChange,
  onRegisterSummary,
  onAssess,
  onDraft,
  onTransition,
}: FacilityStandardsWorkspaceProps) {
  const [periodStart, setPeriodStart] = useState("2025-05-01");
  const [periodEnd, setPeriodEnd] = useState("2026-04-30");
  const [sourceNote, setSourceNote] = useState("");
  const [requirementVersion, setRequirementVersion] = useState("req-r8-001");
  const [standardCode, setStandardCode] = useState("dispensing-basic");
  const [reasons, setReasons] = useState("");
  const [evidenceRefs, setEvidenceRefs] = useState("");
  const [verifiedIds, setVerifiedIds] = useState("");
  const [groupAssessmentId, setGroupAssessmentId] = useState("");
  const [notificationKind, setNotificationKind] = useState("new");
  const [applicableFrom, setApplicableFrom] = useState("2026-05-01");
  const [storeError, setStoreError] = useState<string | null>(null);

  const isSelectMode = storeOptions !== undefined;
  const shouldShowExternalSummaries = showExternalSummaries ?? !readOnly;
  const filterStoreItems = useMemo<readonly SelectOption[]>(() => {
    if (!storeOptions) return [];
    return [{ value: ALL_STORES_VALUE, label: "すべての店舗" }, ...storeOptions];
  }, [storeOptions]);

  function ensureStoreSelected(): string | null {
    const trimmed = storeId.trim();
    if (isSelectMode && trimmed.length === 0) {
      setStoreError("対象店舗を選択してください。");
      return null;
    }
    setStoreError(null);
    return trimmed;
  }

  return (
    <div {...stylex.props(s.root)}>
      {viewerNotice ? (
        <Alert tone="info" title="閲覧専用モード">
          {viewerNotice}
        </Alert>
      ) : null}

      {actionError ? <Alert tone="error">{actionError}</Alert> : null}

      <section {...stylex.props(s.section)} aria-label="対象店舗">
        <h2 {...stylex.props(s.sectionTitle)}>対象店舗</h2>
        {isSelectMode ? (
          <Select
            label="対象店舗"
            items={filterStoreItems}
            value={storeId || ALL_STORES_VALUE}
            disabled={isLoadingStores}
            errorMessage={storeError ?? undefined}
            description={
              isLoadingStores
                ? "店舗一覧を読み込み中…"
                : "店舗を選ぶと外部実績サマリー・評価・届出を絞り込めます。"
            }
            onValueChange={(value) => {
              const next = !value || value === ALL_STORES_VALUE ? "" : value;
              setStoreError(null);
              onStoreIdChange(next);
            }}
            style={s.fieldMedium}
          />
        ) : (
          <TextField
            label="店舗ID"
            value={storeId}
            onValueChange={onStoreIdChange}
            placeholder="store-1"
            style={s.fieldMedium}
          />
        )}
        {isLoadingList ? <Spinner size="sm" label="施設基準を読み込み中…" showLabel /> : null}
      </section>

      {shouldShowExternalSummaries ? (
        <section
          {...stylex.props(s.section)}
          aria-label={readOnly ? "外部実績サマリーの一覧" : "外部実績サマリーの登録"}
        >
          <h2 {...stylex.props(s.sectionTitle)}>
            {readOnly ? "外部実績サマリーの一覧" : "外部実績サマリーの登録"}
          </h2>
          {!readOnly ? (
            <form
              {...stylex.props(s.form)}
              aria-label="外部実績サマリーの登録"
              onSubmit={(event) => {
                event.preventDefault();
                const targetStoreId = ensureStoreSelected();
                if (targetStoreId === null) return;
                onRegisterSummary?.({
                  store_id: targetStoreId,
                  target_period_start: periodStart,
                  target_period_end: periodEnd,
                  source_note: sourceNote.trim(),
                  summary_values: [],
                });
              }}
            >
              <div {...stylex.props(s.fieldGrid)}>
                <TextField
                  label="対象期間（開始）"
                  type="date"
                  value={periodStart}
                  onValueChange={setPeriodStart}
                  style={s.fieldCompact}
                />
                <TextField
                  label="対象期間（終了）"
                  type="date"
                  value={periodEnd}
                  onValueChange={setPeriodEnd}
                  style={s.fieldCompact}
                />
              </div>
              <TextField
                label="出典メモ"
                value={sourceNote}
                onValueChange={setSourceNote}
                style={s.fieldWide}
              />
              <div {...stylex.props(s.actions)}>
                <Button type="submit" disabled={isWorking}>
                  サマリーを登録する
                </Button>
              </div>
            </form>
          ) : null}
          {summaries.length === 0 ? (
            <p {...stylex.props(s.emptyText)}>
              {isSelectMode && storeId.trim().length === 0
                ? "対象店舗を選択すると外部実績サマリーが表示されます。"
                : "外部実績サマリーはまだ登録されていません。"}
            </p>
          ) : (
            <ul {...stylex.props(s.list)} aria-label="外部実績サマリーの一覧">
              {summaries.map((summary) => (
                <li key={summary.id} {...stylex.props(s.card)}>
                  <span>
                    サマリー: {summary.source_note}（{summary.target_period_start}〜
                    {summary.target_period_end}）
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      ) : null}

      <section
        {...stylex.props(s.section)}
        aria-label={readOnly ? "適合性評価の履歴" : "適合性評価の実行"}
      >
        <h2 {...stylex.props(s.sectionTitle)}>
          {readOnly ? "適合性評価の履歴" : "適合性評価の実行"}
        </h2>
        {!readOnly ? (
          <form
            {...stylex.props(s.form)}
            aria-label="適合性評価の実行"
            onSubmit={(event) => {
              event.preventDefault();
              const targetStoreId = ensureStoreSelected();
              if (targetStoreId === null) return;
              onAssess?.({
                store_id: targetStoreId,
                requirement_version_id: requirementVersion.trim(),
                standard_code: standardCode.trim() || undefined,
                reasons: splitRefs(reasons),
                evidence_refs: splitRefs(evidenceRefs),
                group_assessment_id: groupAssessmentId.trim() || undefined,
                verified_evidence_ids: splitRefs(verifiedIds),
              });
            }}
          >
            <div {...stylex.props(s.fieldGrid)}>
              <TextField
                label="要件版ID"
                value={requirementVersion}
                onValueChange={setRequirementVersion}
                style={s.fieldMedium}
              />
              <TextField
                label="基準コード"
                value={standardCode}
                onValueChange={setStandardCode}
                style={s.fieldMedium}
              />
            </div>
            <TextField
              label="不足理由"
              description="カンマ区切り（根拠不足時は判定不能として記録されます）"
              value={reasons}
              onValueChange={setReasons}
              style={s.fieldWide}
            />
            <TextField
              label="根拠参照"
              description="カンマ区切り"
              value={evidenceRefs}
              onValueChange={setEvidenceRefs}
              style={s.fieldWide}
            />
            <TextField
              label="確認済み実績ID"
              description="カンマ区切り（VERIFIED のみ有効）"
              value={verifiedIds}
              onValueChange={setVerifiedIds}
              style={s.fieldWide}
            />
            <TextField
              label="同一グループ判定ID"
              description="任意"
              value={groupAssessmentId}
              onValueChange={setGroupAssessmentId}
              style={s.fieldMedium}
            />
            <div {...stylex.props(s.actions)}>
              <Button type="submit" disabled={isWorking}>
                評価を実行する
              </Button>
            </div>
          </form>
        ) : null}
        <ul
          {...stylex.props(s.list)}
          aria-label={readOnly ? "適合性評価の履歴一覧" : "適合性評価の履歴"}
        >
          {assessments.map((assessment) => (
            <li key={assessment.id} {...stylex.props(s.card)}>
              <div {...stylex.props(s.cardHeader)}>
                <Badge tone={assessmentBadgeTone(assessment.result)}>
                  判定: {assessment.result}
                  {assessment.result === "indeterminate" ? "（判定不能）" : null}
                </Badge>
                <Badge tone={assessment.effective_for_billing ? "success" : "neutral"}>
                  算定有効: {assessment.effective_for_billing ? "有効" : "無効"}
                </Badge>
              </div>
              {assessment.reasons.length > 0 ? (
                <p {...stylex.props(s.metaText)}>理由: {assessment.reasons.join("、")}</p>
              ) : null}
            </li>
          ))}
        </ul>
      </section>

      <section
        {...stylex.props(s.section)}
        aria-label={readOnly ? "行政届出の履歴" : "行政届出の管理"}
      >
        <h2 {...stylex.props(s.sectionTitle)}>{readOnly ? "行政届出の履歴" : "行政届出の管理"}</h2>
        {!readOnly ? (
          <form
            {...stylex.props(s.form)}
            aria-label="行政届出の下書き作成"
            onSubmit={(event) => {
              event.preventDefault();
              const targetStoreId = ensureStoreSelected();
              if (targetStoreId === null) return;
              onDraft?.({
                store_id: targetStoreId,
                requirement_version_id: requirementVersion.trim(),
                kind: notificationKind,
                evidence_refs: splitRefs(evidenceRefs),
                applicable_from: applicableFrom || undefined,
              });
            }}
          >
            <div {...stylex.props(s.fieldGrid)}>
              <Select
                label="届出種別"
                items={NOTIFICATION_KIND_OPTIONS}
                value={notificationKind}
                onValueChange={(value) => {
                  if (value) setNotificationKind(value);
                }}
                style={s.fieldCompact}
              />
              <TextField
                label="適用開始日"
                type="date"
                value={applicableFrom}
                onValueChange={setApplicableFrom}
                style={s.fieldCompact}
              />
            </div>
            <div {...stylex.props(s.actions)}>
              <Button type="submit" disabled={isWorking}>
                届出の下書きを作成する
              </Button>
            </div>
          </form>
        ) : null}
        <ul
          {...stylex.props(s.list)}
          aria-label={readOnly ? "行政届出の履歴一覧" : "行政届出の履歴"}
        >
          {notifications.map((notification) => (
            <li key={notification.id} {...stylex.props(s.card)}>
              <div {...stylex.props(s.cardHeader)}>
                <Badge tone={notificationBadgeTone(notification.status)}>
                  状態: {notification.status}
                </Badge>
                <Badge tone={notification.effective_for_billing ? "success" : "neutral"}>
                  算定有効: {notification.effective_for_billing ? "有効" : "無効"}
                </Badge>
              </div>
              <p {...stylex.props(s.metaText)}>履歴: {notification.history.join("→") || "なし"}</p>
              {!readOnly ? (
                <div {...stylex.props(s.actions)}>
                  <Button
                    size="sm"
                    variant="tonal"
                    disabled={isWorking}
                    onClick={() => onTransition?.(notification.id, "submit")}
                  >
                    提出する
                  </Button>
                  <Button
                    size="sm"
                    variant="filled"
                    disabled={isWorking}
                    onClick={() => onTransition?.(notification.id, "confirm")}
                  >
                    受理を確認する
                  </Button>
                  <Button
                    size="sm"
                    variant="outlined"
                    disabled={isWorking}
                    onClick={() => onTransition?.(notification.id, "correct")}
                  >
                    補正する
                  </Button>
                  <Button
                    size="sm"
                    variant="text"
                    disabled={isWorking}
                    onClick={() => onTransition?.(notification.id, "withdraw")}
                  >
                    取り下げる
                  </Button>
                </div>
              ) : null}
              {readOnly && onSelectNotification ? (
                <div {...stylex.props(s.actions)}>
                  <Button
                    size="sm"
                    variant="outlined"
                    onClick={() => onSelectNotification(notification.id)}
                  >
                    詳細を表示する
                  </Button>
                </div>
              ) : null}
            </li>
          ))}
        </ul>
        {isLoadingNotificationDetail ? (
          <Spinner size="sm" label="行政届出の詳細を読み込み中…" showLabel />
        ) : null}
        {selectedNotification ? (
          <section aria-label="行政届出の詳細" {...stylex.props(s.detailPanel)}>
            <h3 {...stylex.props(s.subTitle)}>行政届出の詳細</h3>
            <ul {...stylex.props(s.detailList)}>
              <li>種別: {selectedNotification.kind}</li>
              <li>状態: {selectedNotification.status}</li>
              <li>店舗ID: {selectedNotification.store_id}</li>
              <li>要件版ID: {selectedNotification.requirement_version_id}</li>
              <li>
                適用期間: {selectedNotification.applicable_from ?? "—"}〜
                {selectedNotification.applicable_to ?? "—"}
              </li>
              <li>提出日時: {selectedNotification.submitted_at ?? "—"}</li>
              <li>確認日時: {selectedNotification.confirmed_at ?? "—"}</li>
              <li>算定有効: {selectedNotification.effective_for_billing ? "有効" : "無効"}</li>
              <li>履歴: {selectedNotification.history.join("→") || "なし"}</li>
            </ul>
          </section>
        ) : null}
      </section>
    </div>
  );
}
