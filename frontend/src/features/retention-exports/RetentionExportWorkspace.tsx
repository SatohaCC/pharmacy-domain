"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { RequestErrorAlert } from "@/features/form-error/RequestErrorAlert";
import {
  ActionConfirmation,
  type PendingAction,
} from "@/shared/components/action-confirmation/ActionConfirmation";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import type { SelectOption } from "@/shared/ui/select/Select";
import { TextField } from "@/shared/ui/text-field/TextField";
import { tokens } from "../../shared/styles/tokens.stylex";
import type { CreateRetentionExportInput } from "./api";
import type { RetentionExportItem } from "./schemas";

export interface RetentionExportWorkspaceProps {
  storeOptions?: readonly SelectOption[];
  exports: RetentionExportItem[];
  isLoading: boolean;
  operationError: Error | string | null;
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
  form: { display: "grid", gap: 12, maxWidth: 480 },
  list: {
    listStyle: "none",
    padding: 0,
    margin: 0,
    display: "flex",
    flexDirection: "column",
    gap: 8,
  },
  card: {
    borderWidth: 1,
    borderStyle: "solid",
    borderColor: tokens.outlineVariant,
    backgroundColor: tokens.surfaceContainerLow,
    padding: 12,
    borderRadius: 8,
  },
});

function parseRecordCounts(raw: string): Array<[string, number]> {
  return raw
    .split(",")
    .map((entry) => entry.trim())
    .filter((entry) => entry.length > 0)
    .map((entry) => {
      const separator = entry.indexOf(":");
      if (separator === -1) {
        throw new Error(`出力件数は「記録種別:件数」の形式で指定してください: ${entry}`);
      }
      const recordType = entry.slice(0, separator).trim();
      const countText = entry.slice(separator + 1).trim();
      if (recordType.length === 0 || !/^\d+$/.test(countText)) {
        throw new Error(`出力件数は「記録種別:件数」の形式で指定してください: ${entry}`);
      }
      const count = Number(countText);
      if (!Number.isSafeInteger(count)) {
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
  storeOptions,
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
  const [selectedStores, setSelectedStores] = useState<string[]>([]);
  const [includeUnlistedStores, setIncludeUnlistedStores] = useState(false);
  const [retentionUntil, setRetentionUntil] = useState("2031-03-31");
  const [custodianName, setCustodianName] = useState("");
  const [contractConfirmed, setContractConfirmed] = useState(false);
  const [evidence, setEvidence] = useState("");
  const [exportKeys, setExportKeys] = useState<Record<string, string>>({});
  const [exportCounts, setExportCounts] = useState<Record<string, string>>({});
  const [countsError, setCountsError] = useState<string | null>(null);

  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);

  return (
    <div>
      <ActionConfirmation action={pendingAction} onClose={() => setPendingAction(null)} />
      <section {...stylex.props(styles.section)} aria-label="法定保存出力の作成">
        <h2>法定保存出力の作成</h2>
        <form
          {...stylex.props(styles.form)}
          aria-label="法定保存出力の作成"
          onSubmit={(event) => {
            event.preventDefault();
            onCreate({
              corporation_id: corporationId.trim(),
              store_ids: Array.from(
                new Set([
                  ...selectedStores,
                  ...(!storeOptions || includeUnlistedStores
                    ? storeIds
                        .split(",")
                        .map((id) => id.trim())
                        .filter(Boolean)
                    : []),
                ]),
              ),
              record_types: ["medication_history", "prescription"],
              retention_until: retentionUntil,
              custodian_name: custodianName.trim(),
              storage_contract_confirmed: contractConfirmed,
              evidence: evidence.trim() || undefined,
            });
          }}
        >
          <TextField
            label="出力対象法人ID"
            value={corporationId}
            onValueChange={(value) => setCorporationId(value)}
          />
          {storeOptions && (
            <fieldset>
              <legend>対象店舗</legend>
              {storeOptions.length === 0 && <p>選択できる店舗がありません。</p>}
              {[
                ...storeOptions,
                ...selectedStores
                  .filter((id) => !storeOptions.some((store) => store.value === id))
                  .map((id) => ({ value: id, label: id })),
              ].map((store) => (
                <Checkbox
                  key={store.value}
                  label={store.label}
                  checked={selectedStores.includes(store.value)}
                  onCheckedChange={(checked) => {
                    setSelectedStores((previous) =>
                      checked === true
                        ? [...previous, store.value]
                        : previous.filter((id) => id !== store.value),
                    );
                  }}
                />
              ))}
            </fieldset>
          )}
          {storeOptions && (
            <Checkbox
              label="一覧にない閉店・休止店舗を追加する"
              checked={includeUnlistedStores}
              onCheckedChange={(checked) => setIncludeUnlistedStores(checked === true)}
            />
          )}
          {(!storeOptions || includeUnlistedStores) && (
            <TextField
              label="対象店舗ID"
              value={storeIds}
              onValueChange={(value) => setStoreIds(value)}
              placeholder="store-1, store-2"
            />
          )}
          <TextField
            label="保管期限"
            type="date"
            value={retentionUntil}
            onValueChange={(value) => setRetentionUntil(value)}
          />
          <TextField
            label="保管担当者名"
            value={custodianName}
            onValueChange={(value) => setCustodianName(value)}
          />
          <Checkbox
            label="保管契約を確認済み"
            checked={contractConfirmed}
            onCheckedChange={(checked) => setContractConfirmed(checked === true)}
          />
          <TextField label="根拠" value={evidence} onValueChange={(value) => setEvidence(value)} />
          <RequestErrorAlert
            error={operationError}
            title="出力を更新できませんでした"
            backHref={storeOptions ? "/tenant" : "/vendor/corporations"}
          />
          <Button type="submit" disabled={isWorking}>
            作成する
          </Button>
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
              <Badge>状態: {item.status}</Badge>
              {item.status === "preparing" ? (
                <Button
                  type="button"
                  disabled={isWorking}
                  onClick={() =>
                    setPendingAction({
                      title: "出力を承認",
                      description: `出力ID ${item.id} の出力を承認します。`,
                      run: () => onApprove(item.id),
                    })
                  }
                >
                  承認する
                </Button>
              ) : null}
              {item.status === "approved" ? (
                <form
                  {...stylex.props(styles.form)}
                  aria-label={`${item.id}の出力`}
                  onSubmit={(event) => {
                    event.preventDefault();
                    try {
                      const counts = parseRecordCounts(exportCounts[item.id] ?? "");
                      setCountsError(null);
                      setPendingAction({
                        title: "法定保存データを出力",
                        description: `出力ID ${item.id} の法定保存データを出力します。`,
                        run: () =>
                          onExport(
                            item.id,
                            exportKeys[item.id]?.trim() || `retention-${item.id}`,
                            counts,
                          ),
                      });
                    } catch (error) {
                      setCountsError(
                        error instanceof Error ? error.message : "出力件数が不正です。",
                      );
                    }
                  }}
                >
                  <TextField
                    label={`${item.id}の冪等キー`}
                    value={exportKeys[item.id] ?? ""}
                    onValueChange={(value) =>
                      setExportKeys((prev) => ({ ...prev, [item.id]: value }))
                    }
                  />
                  <TextField
                    label={`${item.id}の出力件数`}
                    value={exportCounts[item.id] ?? ""}
                    onValueChange={(value) =>
                      setExportCounts((prev) => ({ ...prev, [item.id]: value }))
                    }
                    placeholder="medication_history:12, prescription:7"
                  />
                  <Button type="submit" disabled={isWorking}>
                    出力する
                  </Button>
                </form>
              ) : null}
              {item.status === "exported" ? (
                <Button
                  type="button"
                  disabled={isWorking}
                  onClick={() =>
                    setPendingAction({
                      title: "出力データを引き渡す",
                      description: `出力ID ${item.id} の出力データの引渡しを記録します。`,
                      run: () => onHandOver(item.id),
                    })
                  }
                >
                  引き渡す
                </Button>
              ) : null}
              {item.status === "handed_over" ? (
                <Button
                  type="button"
                  disabled={isWorking}
                  onClick={() =>
                    setPendingAction({
                      title: "出力データを受領",
                      description: `出力ID ${item.id} の出力データの受領を記録します。`,
                      run: () => onReceive(item.id),
                    })
                  }
                >
                  受領する
                </Button>
              ) : null}
              {item.status === "received" ? (
                <Button
                  type="button"
                  disabled={isWorking}
                  onClick={() =>
                    setPendingAction({
                      title: "出力データの復元を確認",
                      description: `出力ID ${item.id} の出力データの復元確認を記録します。`,
                      run: () => onConfirmRestore(item.id),
                    })
                  }
                >
                  復元確認する
                </Button>
              ) : null}
            </li>
          ))}
        </ul>
        {countsError ? (
          <Alert tone="error" role="alert">
            {countsError}
          </Alert>
        ) : null}
      </section>
    </div>
  );
}
