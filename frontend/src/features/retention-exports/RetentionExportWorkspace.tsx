"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import type { CreateRetentionExportInput } from "./api";
import type { RetentionExportItem } from "./schemas";

export interface RetentionExportWorkspaceProps {
  exports: RetentionExportItem[];
  isLoading: boolean;
  operationError: string | null;
  onCreate: (input: CreateRetentionExportInput) => void;
  onApprove: (exportId: string) => void;
  onExport: (
    exportId: string,
    idempotencyKey: string,
    recordCounts: Array<[string, number]>,
  ) => void;
  onHandOver: (exportId: string) => void;
  onReceive: (exportId: string) => void;
  onConfirmRestore: (exportId: string) => void;
  isWorking: boolean;
}

const styles = stylex.create({
  section: { marginBottom: 24 },
  field: { display: "flex", flexDirection: "column", gap: 4, marginBottom: 12, maxWidth: 480 },
  checkboxField: { display: "flex", gap: 8, alignItems: "center", marginBottom: 12 },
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
});

function parseRecordCounts(raw: string): Array<[string, number]> {
  return raw
    .split(",")
    .map((entry) => entry.trim())
    .filter((entry) => entry.length > 0)
    .map((entry) => {
      const separator = entry.indexOf(":");
      if (separator < 0) {
        throw new Error(`出力件数は「記録種別:件数」の形式で指定してください: ${entry}`);
      }
      const recordType = entry.slice(0, separator).trim();
      const countText = entry.slice(separator + 1).trim();
      if (recordType.length === 0 || !/^\d+$/.test(countText)) {
        throw new Error(`出力件数は「記録種別:件数」の形式で指定してください: ${entry}`);
      }
      const count = Number(countText);
      if (!Number.isSafeInteger(count) || count < 0) {
        throw new Error(`出力件数は「記録種別:件数」の形式で指定してください: ${entry}`);
      }
      return [recordType, count] as [string, number];
    });
}

function formatRecordCounts(item: RetentionExportItem): string {
  const counts = item.record_counts ?? [];
  if (counts.length === 0) {
    return "未出力";
  }
  return counts.map(([recordType, count]) => `${recordType}=${count}`).join(", ");
}

/** 法定保存データ出力・保管管理（承認→出力→引渡し→受領→復元確認）の作業画面。 */
export function RetentionExportWorkspace({
  exports,
  isLoading,
  operationError,
  onCreate,
  onApprove,
  onExport,
  onHandOver,
  onReceive,
  onConfirmRestore,
  isWorking,
}: RetentionExportWorkspaceProps) {
  const [corporationId, setCorporationId] = useState("");
  const [storeIds, setStoreIds] = useState("");
  const [retentionUntil, setRetentionUntil] = useState("2031-03-31");
  const [custodianName, setCustodianName] = useState("");
  const [contractConfirmed, setContractConfirmed] = useState(false);
  const [evidence, setEvidence] = useState("");
  const [exportKeys, setExportKeys] = useState<Record<string, string>>({});
  const [exportCounts, setExportCounts] = useState<Record<string, string>>({});
  const [countsError, setCountsError] = useState<string | null>(null);

  return (
    <div>
      <section {...stylex.props(styles.section)} aria-label="法定保存出力の作成">
        <h2>法定保存出力の作成</h2>
        <form
          aria-label="法定保存出力の作成"
          onSubmit={(event) => {
            event.preventDefault();
            onCreate({
              corporation_id: corporationId.trim(),
              store_ids: storeIds
                .split(",")
                .map((value) => value.trim())
                .filter((value) => value.length > 0),
              record_types: ["medication_history", "prescription"],
              retention_until: retentionUntil,
              custodian_name: custodianName.trim(),
              storage_contract_confirmed: contractConfirmed,
              evidence: evidence.trim() || undefined,
            });
          }}
        >
          <label {...stylex.props(styles.field)}>
            出力対象法人ID
            <input
              aria-label="出力対象法人ID"
              value={corporationId}
              onChange={(event) => setCorporationId(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            対象店舗ID（カンマ区切り）
            <input
              aria-label="対象店舗ID"
              value={storeIds}
              onChange={(event) => setStoreIds(event.target.value)}
              placeholder="store-1, store-2"
            />
          </label>
          <label {...stylex.props(styles.field)}>
            保管期限
            <input
              aria-label="保管期限"
              type="date"
              value={retentionUntil}
              onChange={(event) => setRetentionUntil(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            保管担当者名
            <input
              aria-label="保管担当者名"
              value={custodianName}
              onChange={(event) => setCustodianName(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.checkboxField)}>
            <input
              aria-label="保管契約を確認済み"
              type="checkbox"
              checked={contractConfirmed}
              onChange={(event) => setContractConfirmed(event.target.checked)}
            />
            保管契約を確認済みにする
          </label>
          <label {...stylex.props(styles.field)}>
            根拠
            <input
              aria-label="根拠"
              value={evidence}
              onChange={(event) => setEvidence(event.target.value)}
            />
          </label>
          {operationError ? (
            <p role="alert" {...stylex.props(styles.error)}>
              {operationError}
            </p>
          ) : null}
          <button type="submit" disabled={isWorking}>
            作成する
          </button>
        </form>
      </section>

      <section {...stylex.props(styles.section)} aria-label="出力履歴">
        <h2>出力履歴</h2>
        {isLoading ? <p>出力履歴を読み込み中…</p> : null}
        {!isLoading && exports.length === 0 ? <p>出力履歴はありません。</p> : null}
        <ul {...stylex.props(styles.list)}>
          {exports.map((item) => (
            <li key={item.id} {...stylex.props(styles.card)}>
              <p>出力ID: {item.id}</p>
              <p>対象法人: {item.corporation_id}</p>
              <p>対象店舗: {(item.store_ids ?? []).join(", ")}</p>
              <p>保管期限: {item.retention_until}</p>
              <p>保管担当者: {item.custodian_name}</p>
              <p>出力件数: {formatRecordCounts(item)}</p>
              <p>状態: {item.status}</p>
              {item.status === "preparing" ? (
                <button type="button" disabled={isWorking} onClick={() => onApprove(item.id)}>
                  承認する
                </button>
              ) : null}
              {item.status === "approved" ? (
                <form
                  aria-label={`${item.id}の出力`}
                  onSubmit={(event) => {
                    event.preventDefault();
                    try {
                      const counts = parseRecordCounts(exportCounts[item.id] ?? "");
                      setCountsError(null);
                      onExport(
                        item.id,
                        exportKeys[item.id]?.trim() || `retention-${item.id}`,
                        counts,
                      );
                    } catch (error) {
                      setCountsError(
                        error instanceof Error ? error.message : "出力件数が不正です。",
                      );
                    }
                  }}
                >
                  <label>
                    冪等キー
                    <input
                      aria-label={`${item.id}の冪等キー`}
                      value={exportKeys[item.id] ?? ""}
                      onChange={(event) =>
                        setExportKeys((prev) => ({ ...prev, [item.id]: event.target.value }))
                      }
                    />
                  </label>
                  <label>
                    出力件数（記録種別:件数のカンマ区切り）
                    <input
                      aria-label={`${item.id}の出力件数`}
                      value={exportCounts[item.id] ?? ""}
                      onChange={(event) =>
                        setExportCounts((prev) => ({ ...prev, [item.id]: event.target.value }))
                      }
                      placeholder="medication_history:12, prescription:7"
                    />
                  </label>
                  <button type="submit" disabled={isWorking}>
                    出力する
                  </button>
                </form>
              ) : null}
              {item.status === "exported" ? (
                <button type="button" disabled={isWorking} onClick={() => onHandOver(item.id)}>
                  引き渡す
                </button>
              ) : null}
              {item.status === "handed_over" ? (
                <button type="button" disabled={isWorking} onClick={() => onReceive(item.id)}>
                  受領する
                </button>
              ) : null}
              {item.status === "received" ? (
                <button
                  type="button"
                  disabled={isWorking}
                  onClick={() => onConfirmRestore(item.id)}
                >
                  復元確認する
                </button>
              ) : null}
            </li>
          ))}
        </ul>
        {countsError ? (
          <p role="alert" {...stylex.props(styles.error)}>
            {countsError}
          </p>
        ) : null}
      </section>
    </div>
  );
}
