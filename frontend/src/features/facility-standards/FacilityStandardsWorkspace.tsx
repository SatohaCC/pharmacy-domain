"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { ComplianceAssessment, ExternalSummary, FacilityNotification } from "./schemas";

export interface FacilityStandardsWorkspaceProps {
  storeId: string;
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

const styles = stylex.create({
  section: { marginBottom: 24 },
  field: { display: "flex", flexDirection: "column", gap: 4, marginBottom: 12, maxWidth: 480 },
  list: {
    listStyle: "none",
    padding: 0,
    margin: 0,
    display: "flex",
    flexDirection: "column",
    gap: 8,
  },
  card: { borderWidth: 1, borderStyle: "solid", padding: 12, borderRadius: 8 },
  error: { color: "var(--destructive)" },
  badge: { fontWeight: "bold" },
  row: { display: "flex", gap: 8, flexWrap: "wrap" },
});

function splitRefs(value: string): string[] {
  return value
    .split(",")
    .map((part) => part.trim())
    .filter((part) => part.length > 0);
}

/** 施設基準の外部実績・適合性評価・届出手続の作業画面。readOnly 時は登録・実行・遷移操作を表示しない。 */
export function FacilityStandardsWorkspace({
  storeId,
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
  const [applicableFrom, setApplicableFrom] = useState("2026-05-01");

  return (
    <div>
      {readOnly && actionError ? (
        <p role="alert" {...stylex.props(styles.error)}>
          {actionError}
        </p>
      ) : null}

      <section {...stylex.props(styles.section)} aria-label="対象店舗">
        <h2>対象店舗</h2>
        <label {...stylex.props(styles.field)}>
          店舗ID
          <input
            aria-label="店舗ID"
            value={storeId}
            onChange={(event) => onStoreIdChange(event.target.value)}
            placeholder="store-1"
          />
        </label>
        {isLoadingList ? <Spinner size="sm" label="施設基準を読み込み中…" showLabel /> : null}
      </section>

      {!readOnly ? (
        <section {...stylex.props(styles.section)} aria-label="外部実績サマリーの登録">
          <h2>外部実績サマリーの登録</h2>
          <form
            aria-label="外部実績サマリーの登録"
            onSubmit={(event) => {
              event.preventDefault();
              onRegisterSummary?.({
                store_id: storeId.trim(),
                target_period_start: periodStart,
                target_period_end: periodEnd,
                source_note: sourceNote.trim(),
                summary_values: [],
              });
            }}
          >
            <label {...stylex.props(styles.field)}>
              対象期間（開始）
              <input
                aria-label="対象期間（開始）"
                type="date"
                value={periodStart}
                onChange={(event) => setPeriodStart(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              対象期間（終了）
              <input
                aria-label="対象期間（終了）"
                type="date"
                value={periodEnd}
                onChange={(event) => setPeriodEnd(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              出典メモ
              <input
                aria-label="出典メモ"
                value={sourceNote}
                onChange={(event) => setSourceNote(event.target.value)}
              />
            </label>
            {actionError ? (
              <p role="alert" {...stylex.props(styles.error)}>
                {actionError}
              </p>
            ) : null}
            <button type="submit" disabled={isWorking}>
              サマリーを登録する
            </button>
          </form>
          <ul {...stylex.props(styles.list)} aria-label="外部実績サマリーの一覧">
            {summaries.map((summary) => (
              <li key={summary.id} {...stylex.props(styles.card)}>
                サマリー: {summary.source_note}（{summary.target_period_start}〜
                {summary.target_period_end}）
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <section
        {...stylex.props(styles.section)}
        aria-label={readOnly ? "適合性評価の履歴" : "適合性評価の実行"}
      >
        <h2>{readOnly ? "適合性評価の履歴" : "適合性評価の実行"}</h2>
        {!readOnly ? (
          <form
            aria-label="適合性評価の実行"
            onSubmit={(event) => {
              event.preventDefault();
              onAssess?.({
                store_id: storeId.trim(),
                requirement_version_id: requirementVersion.trim(),
                standard_code: standardCode.trim() || undefined,
                reasons: splitRefs(reasons),
                evidence_refs: splitRefs(evidenceRefs),
                group_assessment_id: groupAssessmentId.trim() || undefined,
                verified_evidence_ids: splitRefs(verifiedIds),
              });
            }}
          >
            <label {...stylex.props(styles.field)}>
              要件版ID
              <input
                aria-label="要件版ID"
                value={requirementVersion}
                onChange={(event) => setRequirementVersion(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              基準コード
              <input
                aria-label="基準コード"
                value={standardCode}
                onChange={(event) => setStandardCode(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              不足理由（カンマ区切り、根拠不足時は判定不能）
              <input
                aria-label="不足理由"
                value={reasons}
                onChange={(event) => setReasons(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              根拠参照（カンマ区切り）
              <input
                aria-label="根拠参照"
                value={evidenceRefs}
                onChange={(event) => setEvidenceRefs(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              確認済み実績ID（カンマ区切り、VERIFIEDのみ有効）
              <input
                aria-label="確認済み実績ID"
                value={verifiedIds}
                onChange={(event) => setVerifiedIds(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              同一グループ判定ID（任意）
              <input
                aria-label="同一グループ判定ID"
                value={groupAssessmentId}
                onChange={(event) => setGroupAssessmentId(event.target.value)}
              />
            </label>
            <button type="submit" disabled={isWorking}>
              評価を実行する
            </button>
          </form>
        ) : null}
        <ul
          {...stylex.props(styles.list)}
          aria-label={readOnly ? "適合性評価の履歴一覧" : "適合性評価の履歴"}
        >
          {assessments.map((assessment) => (
            <li key={assessment.id} {...stylex.props(styles.card)}>
              <span {...stylex.props(styles.badge)}>
                判定: {assessment.result}
                {assessment.result === "indeterminate" ? "（判定不能）" : null}
              </span>{" "}
              算定有効: {assessment.effective_for_billing ? "有効" : "無効"}
              {assessment.reasons.length > 0 ? (
                <span> 理由: {assessment.reasons.join("、")}</span>
              ) : null}
            </li>
          ))}
        </ul>
      </section>

      <section
        {...stylex.props(styles.section)}
        aria-label={readOnly ? "行政届出の履歴" : "行政届出の管理"}
      >
        <h2>{readOnly ? "行政届出の履歴" : "行政届出の管理"}</h2>
        {!readOnly ? (
          <form
            aria-label="行政届出の下書き作成"
            onSubmit={(event) => {
              event.preventDefault();
              onDraft?.({
                store_id: storeId.trim(),
                requirement_version_id: requirementVersion.trim(),
                kind: "new",
                evidence_refs: splitRefs(evidenceRefs),
                applicable_from: applicableFrom || undefined,
              });
            }}
          >
            <label {...stylex.props(styles.field)}>
              適用開始日
              <input
                aria-label="適用開始日"
                type="date"
                value={applicableFrom}
                onChange={(event) => setApplicableFrom(event.target.value)}
              />
            </label>
            <button type="submit" disabled={isWorking}>
              届出の下書きを作成する
            </button>
          </form>
        ) : null}
        <ul
          {...stylex.props(styles.list)}
          aria-label={readOnly ? "行政届出の履歴一覧" : "行政届出の履歴"}
        >
          {notifications.map((notification) => (
            <li key={notification.id} {...stylex.props(styles.card)}>
              <span {...stylex.props(styles.badge)}>状態: {notification.status}</span> 算定有効:{" "}
              {notification.effective_for_billing ? "有効" : "無効"} 履歴:{" "}
              {notification.history.join("→") || "なし"}
              {!readOnly ? (
                <div {...stylex.props(styles.row)}>
                  <button
                    type="button"
                    disabled={isWorking}
                    onClick={() => onTransition?.(notification.id, "submit")}
                  >
                    提出する
                  </button>
                  <button
                    type="button"
                    disabled={isWorking}
                    onClick={() => onTransition?.(notification.id, "confirm")}
                  >
                    受理を確認する
                  </button>
                  <button
                    type="button"
                    disabled={isWorking}
                    onClick={() => onTransition?.(notification.id, "correct")}
                  >
                    補正する
                  </button>
                  <button
                    type="button"
                    disabled={isWorking}
                    onClick={() => onTransition?.(notification.id, "withdraw")}
                  >
                    取り下げる
                  </button>
                </div>
              ) : null}
              {readOnly && onSelectNotification ? (
                <div {...stylex.props(styles.row)}>
                  <button type="button" onClick={() => onSelectNotification(notification.id)}>
                    詳細を表示する
                  </button>
                </div>
              ) : null}
            </li>
          ))}
        </ul>
        {isLoadingNotificationDetail ? (
          <Spinner size="sm" label="行政届出の詳細を読み込み中…" showLabel />
        ) : null}
        {selectedNotification ? (
          <section aria-label="行政届出の詳細" {...stylex.props(styles.section)}>
            <h3>行政届出の詳細</h3>
            <ul {...stylex.props(styles.list)}>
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
