"use client";

import * as stylex from "@stylexjs/stylex";
import { useMemo, useState } from "react";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { periodicReportsWorkspaceStyles as s } from "./PeriodicReportsWorkspace.styles";
import type { MedicalSafetyInspection, PeriodicReport } from "./schemas";

const ALL_STORES_VALUE = "__all__";

const REPORT_KIND_OPTIONS: readonly SelectOption[] = [
  { value: "g_mis", label: "G-MIS" },
  { value: "narcotics_annual", label: "麻薬年間届" },
  { value: "july_periodic", label: "7月定例報告" },
];

const INSPECTION_RESULT_OPTIONS: readonly SelectOption[] = [
  { value: "compliant", label: "適合" },
  { value: "non_compliant", label: "不適合" },
  { value: "not_applicable", label: "対象外" },
];

export interface PeriodicReportsWorkspaceProps {
  storeId: string;
  storeOptions?: readonly SelectOption[];
  isLoadingStores?: boolean;
  viewerNotice?: string | null;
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

function splitRefs(value: string): string[] {
  return value
    .split(",")
    .map((part) => part.trim())
    .filter((part) => part.length > 0);
}

function reportBadgeTone(status: string): "success" | "danger" | "neutral" {
  if (status === "accepted") return "success";
  if (status === "returned") return "danger";
  return "neutral";
}

/** 定期行政報告と医療安全点検の作業画面。readOnly 時は登録・遷移操作を表示しない。 */
export function PeriodicReportsWorkspace({
  storeId,
  storeOptions,
  isLoadingStores = false,
  viewerNotice = null,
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
  const [storeError, setStoreError] = useState<string | null>(null);

  const isSelectMode = storeOptions !== undefined;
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
                : "店舗を選ぶと定期行政報告・医療安全点検を絞り込めます。"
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
        {isLoadingList ? <Spinner size="sm" label="定期行政報告を読み込み中…" showLabel /> : null}
      </section>

      <section
        {...stylex.props(s.section)}
        aria-label={readOnly ? "定期行政報告の履歴" : "定期行政報告の管理"}
      >
        <h2 {...stylex.props(s.sectionTitle)}>
          {readOnly ? "定期行政報告の履歴" : "定期行政報告の管理"}
        </h2>
        {!readOnly ? (
          <form
            {...stylex.props(s.form)}
            aria-label="定期行政報告の下書き作成"
            onSubmit={(event) => {
              event.preventDefault();
              const targetStoreId = ensureStoreSelected();
              if (targetStoreId === null) return;
              onDraft?.({
                store_id: targetStoreId,
                kind,
                target_period_start: periodStart,
                target_period_end: periodEnd,
                submission_deadline: deadline,
                recipient: recipient.trim(),
                submission_copy_refs: splitRefs(copyRefs),
              });
            }}
          >
            <div {...stylex.props(s.fieldGrid)}>
              <Select
                label="報告種別"
                items={REPORT_KIND_OPTIONS}
                value={kind}
                onValueChange={(value) => {
                  if (value) setKind(value);
                }}
                style={s.fieldMedium}
              />
              <TextField
                label="提出先"
                value={recipient}
                onValueChange={setRecipient}
                style={s.fieldMedium}
              />
            </div>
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
              <TextField
                label="提出期限"
                type="date"
                value={deadline}
                onValueChange={setDeadline}
                style={s.fieldCompact}
              />
            </div>
            <TextField
              label="提出控え参照"
              description="カンマ区切り"
              value={copyRefs}
              onValueChange={setCopyRefs}
              style={s.fieldWide}
            />
            <TextField
              label="差戻し理由"
              value={returnReason}
              onValueChange={setReturnReason}
              style={s.fieldWide}
            />
            <div {...stylex.props(s.actions)}>
              <Button type="submit" disabled={isWorking}>
                報告の下書きを作成する
              </Button>
            </div>
          </form>
        ) : null}
        <ul
          {...stylex.props(s.list)}
          aria-label={readOnly ? "定期行政報告の履歴一覧" : "定期行政報告の履歴"}
        >
          {reports.map((report) => (
            <li key={report.id} {...stylex.props(s.card)}>
              <div {...stylex.props(s.cardHeader)}>
                <Badge tone={reportBadgeTone(report.status)}>
                  種別: {report.kind} 状態: {report.status}
                </Badge>
              </div>
              <p {...stylex.props(s.metaText)}>
                提出控え: {report.submission_copy_refs.join("、") || "なし"} 履歴:{" "}
                {report.history.join("→") || "なし"}
                {report.return_reason ? ` 差戻し理由: ${report.return_reason}` : ""}
              </p>
              {!readOnly ? (
                <div {...stylex.props(s.actions)}>
                  <Button
                    size="sm"
                    variant="tonal"
                    disabled={isWorking}
                    onClick={() =>
                      onTransition?.(report.id, "submit", {
                        submission_copy_refs: splitRefs(copyRefs),
                      })
                    }
                  >
                    提出する
                  </Button>
                  <Button
                    size="sm"
                    variant="filled"
                    disabled={isWorking}
                    onClick={() => onTransition?.(report.id, "accept")}
                  >
                    受理を確認する
                  </Button>
                  <Button
                    size="sm"
                    variant="outlined"
                    disabled={isWorking}
                    onClick={() =>
                      onTransition?.(report.id, "return", {
                        return_reason: returnReason.trim() || "差戻し",
                      })
                    }
                  >
                    差戻す
                  </Button>
                </div>
              ) : null}
              {readOnly && onSelectReport ? (
                <div {...stylex.props(s.actions)}>
                  <Button size="sm" variant="outlined" onClick={() => onSelectReport(report.id)}>
                    詳細を表示する
                  </Button>
                </div>
              ) : null}
            </li>
          ))}
        </ul>
        {isLoadingReportDetail ? (
          <Spinner size="sm" label="定期行政報告の詳細を読み込み中…" showLabel />
        ) : null}
        {selectedReport ? (
          <section aria-label="定期行政報告の詳細" {...stylex.props(s.detailPanel)}>
            <h3 {...stylex.props(s.subTitle)}>定期行政報告の詳細</h3>
            <ul {...stylex.props(s.detailList)}>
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
        {...stylex.props(s.section)}
        aria-label={readOnly ? "医療安全点検の履歴" : "医療安全点検の記録"}
      >
        <h2 {...stylex.props(s.sectionTitle)}>
          {readOnly ? "医療安全点検の履歴" : "医療安全点検の記録"}
        </h2>
        {!readOnly ? (
          <form
            {...stylex.props(s.form)}
            aria-label="医療安全点検の登録"
            onSubmit={(event) => {
              event.preventDefault();
              const targetStoreId = ensureStoreSelected();
              if (targetStoreId === null) return;
              onRecordInspection?.({
                store_id: targetStoreId,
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
            <TextField
              label="医療安全管理指針"
              value={guidelineRef}
              onValueChange={setGuidelineRef}
              style={s.fieldWide}
            />
            <div {...stylex.props(s.fieldGrid)}>
              <TextField
                label="点検項目コード"
                value={itemCode}
                onValueChange={setItemCode}
                style={s.fieldCompact}
              />
              <TextField
                label="点検項目名"
                value={itemName}
                onValueChange={setItemName}
                style={s.fieldMedium}
              />
              <Select
                label="点検結果"
                items={INSPECTION_RESULT_OPTIONS}
                value={itemResult}
                onValueChange={(value) => {
                  if (value) setItemResult(value);
                }}
                style={s.fieldCompact}
              />
            </div>
            <div {...stylex.props(s.actions)}>
              <Button type="submit" disabled={isWorking}>
                点検結果を記録する
              </Button>
            </div>
          </form>
        ) : null}
        <ul
          {...stylex.props(s.list)}
          aria-label={readOnly ? "医療安全点検の履歴一覧" : "医療安全点検の履歴"}
        >
          {inspections.map((inspection) => (
            <li key={inspection.id} {...stylex.props(s.card)}>
              <div {...stylex.props(s.cardHeader)}>
                <span>
                  点検: {inspection.guideline_ref}（{inspection.target_period_start}〜
                  {inspection.target_period_end}）
                </span>
                <Badge tone={inspection.has_non_compliance ? "danger" : "success"}>
                  不適合あり: {inspection.has_non_compliance ? "あり" : "なし"}
                </Badge>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
