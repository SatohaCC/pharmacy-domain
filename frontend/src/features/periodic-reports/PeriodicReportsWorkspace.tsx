"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { MedicalSafetyInspection, PeriodicReport } from "./schemas";

export interface PeriodicReportsWorkspaceProps {
  storeId: string;
  reports: PeriodicReport[];
  inspections: MedicalSafetyInspection[];
  actionError: string | null;
  isWorking: boolean;
  isLoadingList?: boolean;
  readOnly?: boolean;
  selectedReport?: PeriodicReport | null;
  isLoadingReportDetail?: boolean;
  onSelectReport?: (reportId: string) => void;
  onStoreIdChange: (storeId: string) => void;
  onDraft?: (input: {
    store_id: string;
    kind: string;
    target_period_start: string;
    target_period_end: string;
    submission_deadline: string;
    recipient: string;
    submission_copy_refs: string[];
  }) => void;
  onTransition?: (
    reportId: string,
    action: "submit" | "accept" | "return",
    body?: { submission_copy_refs?: string[]; return_reason?: string },
  ) => void;
  onRecordInspection?: (input: {
    store_id: string;
    target_period_start: string;
    target_period_end: string;
    guideline_ref: string;
    items: Array<{ item_code: string; item_name: string; result: string; note?: string }>;
    procedure_refs: string[];
    findings: string[];
  }) => void;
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

/** 定期行政報告と医療安全点検の作業画面。readOnly 時は登録・遷移操作を表示しない。 */
export function PeriodicReportsWorkspace({
  storeId,
  reports,
  inspections,
  actionError,
  isWorking,
  isLoadingList = false,
  readOnly = false,
  selectedReport = null,
  isLoadingReportDetail = false,
  onSelectReport,
  onStoreIdChange,
  onDraft,
  onTransition,
  onRecordInspection,
}: PeriodicReportsWorkspaceProps) {
  const [kind, setKind] = useState("g_mis");
  const [periodStart, setPeriodStart] = useState("2025-04-01");
  const [periodEnd, setPeriodEnd] = useState("2026-03-31");
  const [deadline, setDeadline] = useState("2026-05-31");
  const [recipient, setRecipient] = useState("地方厚生局");
  const [copyRefs, setCopyRefs] = useState("");
  const [returnReason, setReturnReason] = useState("");
  const [guidelineRef, setGuidelineRef] = useState("");
  const [itemCode, setItemCode] = useState("safety-01");
  const [itemName, setItemName] = useState("インシデント報告手順");
  const [itemResult, setItemResult] = useState("compliant");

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
        {isLoadingList ? <Spinner size="sm" label="定期行政報告を読み込み中…" showLabel /> : null}
      </section>

      <section
        {...stylex.props(styles.section)}
        aria-label={readOnly ? "定期行政報告の履歴" : "定期行政報告の管理"}
      >
        <h2>{readOnly ? "定期行政報告の履歴" : "定期行政報告の管理"}</h2>
        {!readOnly ? (
          <form
            aria-label="定期行政報告の下書き作成"
            onSubmit={(event) => {
              event.preventDefault();
              onDraft?.({
                store_id: storeId.trim(),
                kind,
                target_period_start: periodStart,
                target_period_end: periodEnd,
                submission_deadline: deadline,
                recipient: recipient.trim(),
                submission_copy_refs: splitRefs(copyRefs),
              });
            }}
          >
            <label {...stylex.props(styles.field)}>
              報告種別
              <input
                aria-label="報告種別"
                value={kind}
                onChange={(event) => setKind(event.target.value)}
              />
            </label>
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
              提出期限
              <input
                aria-label="提出期限"
                type="date"
                value={deadline}
                onChange={(event) => setDeadline(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              提出先
              <input
                aria-label="提出先"
                value={recipient}
                onChange={(event) => setRecipient(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              提出控え参照（カンマ区切り）
              <input
                aria-label="提出控え参照"
                value={copyRefs}
                onChange={(event) => setCopyRefs(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              差戻し理由
              <input
                aria-label="差戻し理由"
                value={returnReason}
                onChange={(event) => setReturnReason(event.target.value)}
              />
            </label>
            {actionError ? (
              <p role="alert" {...stylex.props(styles.error)}>
                {actionError}
              </p>
            ) : null}
            <button type="submit" disabled={isWorking}>
              報告の下書きを作成する
            </button>
          </form>
        ) : null}
        <ul
          {...stylex.props(styles.list)}
          aria-label={readOnly ? "定期行政報告の履歴一覧" : "定期行政報告の履歴"}
        >
          {reports.map((report) => (
            <li key={report.id} {...stylex.props(styles.card)}>
              <span {...stylex.props(styles.badge)}>
                種別: {report.kind} 状態: {report.status}
              </span>{" "}
              提出控え: {report.submission_copy_refs.join("、") || "なし"} 履歴:{" "}
              {report.history.join("→") || "なし"}
              {report.return_reason ? <span> 差戻し理由: {report.return_reason}</span> : null}
              {!readOnly ? (
                <div {...stylex.props(styles.row)}>
                  <button
                    type="button"
                    disabled={isWorking}
                    onClick={() =>
                      onTransition?.(report.id, "submit", {
                        submission_copy_refs: splitRefs(copyRefs),
                      })
                    }
                  >
                    提出する
                  </button>
                  <button
                    type="button"
                    disabled={isWorking}
                    onClick={() => onTransition?.(report.id, "accept")}
                  >
                    受理を確認する
                  </button>
                  <button
                    type="button"
                    disabled={isWorking}
                    onClick={() =>
                      onTransition?.(report.id, "return", {
                        return_reason: returnReason.trim() || "差戻し",
                      })
                    }
                  >
                    差戻す
                  </button>
                </div>
              ) : null}
              {readOnly && onSelectReport ? (
                <div {...stylex.props(styles.row)}>
                  <button type="button" onClick={() => onSelectReport(report.id)}>
                    詳細を表示する
                  </button>
                </div>
              ) : null}
            </li>
          ))}
        </ul>
        {isLoadingReportDetail ? (
          <Spinner size="sm" label="定期行政報告の詳細を読み込み中…" showLabel />
        ) : null}
        {selectedReport ? (
          <section aria-label="定期行政報告の詳細" {...stylex.props(styles.section)}>
            <h3>定期行政報告の詳細</h3>
            <ul {...stylex.props(styles.list)}>
              <li>種別: {selectedReport.kind}</li>
              <li>状態: {selectedReport.status}</li>
              <li>店舗ID: {selectedReport.store_id}</li>
              <li>
                対象期間: {selectedReport.target_period_start}〜{selectedReport.target_period_end}
              </li>
              <li>提出期限: {selectedReport.submission_deadline}</li>
              <li>提出先: {selectedReport.recipient}</li>
              <li>提出控え: {selectedReport.submission_copy_refs.join("、") || "なし"}</li>
              <li>提出日時: {selectedReport.submitted_at ?? "—"}</li>
              <li>受理日時: {selectedReport.accepted_at ?? "—"}</li>
              <li>差戻し日時: {selectedReport.returned_at ?? "—"}</li>
              <li>差戻し理由: {selectedReport.return_reason ?? "—"}</li>
              <li>履歴: {selectedReport.history.join("→") || "なし"}</li>
              <li>受理済み: {selectedReport.is_accepted ? "はい" : "いいえ"}</li>
            </ul>
          </section>
        ) : null}
      </section>

      <section
        {...stylex.props(styles.section)}
        aria-label={readOnly ? "医療安全点検の履歴" : "医療安全点検の記録"}
      >
        <h2>{readOnly ? "医療安全点検の履歴" : "医療安全点検の記録"}</h2>
        {!readOnly ? (
          <form
            aria-label="医療安全点検の登録"
            onSubmit={(event) => {
              event.preventDefault();
              onRecordInspection?.({
                store_id: storeId.trim(),
                target_period_start: periodStart,
                target_period_end: periodEnd,
                guideline_ref: guidelineRef.trim(),
                items: [
                  {
                    item_code: itemCode.trim(),
                    item_name: itemName.trim(),
                    result: itemResult,
                  },
                ],
                procedure_refs: [],
                findings: [],
              });
            }}
          >
            <label {...stylex.props(styles.field)}>
              医療安全管理指針
              <input
                aria-label="医療安全管理指針"
                value={guidelineRef}
                onChange={(event) => setGuidelineRef(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              点検項目コード
              <input
                aria-label="点検項目コード"
                value={itemCode}
                onChange={(event) => setItemCode(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              点検項目名
              <input
                aria-label="点検項目名"
                value={itemName}
                onChange={(event) => setItemName(event.target.value)}
              />
            </label>
            <label {...stylex.props(styles.field)}>
              点検結果
              <input
                aria-label="点検結果"
                value={itemResult}
                onChange={(event) => setItemResult(event.target.value)}
              />
            </label>
            <button type="submit" disabled={isWorking}>
              点検結果を記録する
            </button>
          </form>
        ) : null}
        <ul
          {...stylex.props(styles.list)}
          aria-label={readOnly ? "医療安全点検の履歴一覧" : "医療安全点検の履歴"}
        >
          {inspections.map((inspection) => (
            <li key={inspection.id} {...stylex.props(styles.card)}>
              点検: {inspection.guideline_ref}（{inspection.target_period_start}〜
              {inspection.target_period_end}）不適合あり:{" "}
              {inspection.has_non_compliance ? "あり" : "なし"}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
