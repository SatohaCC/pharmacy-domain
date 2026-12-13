"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import type { InitiateSuccessionInput } from "./api";
import type { SuccessionItem } from "./schemas";

export interface DataSuccessionWorkspaceProps {
  successions: SuccessionItem[];
  isLoading: boolean;
  operationError: string | null;
  retroactiveAllowed: boolean | null;
  retroactiveError: string | null;
  retroactiveSuccession: SuccessionItem | null;
  onInitiate: (input: InitiateSuccessionInput) => void;
  onApprove: (successionId: string) => void;
  onExecute: (successionId: string, idempotencyKey: string) => void;
  onRecordCopy: (successionId: string, sourceStoreId: string, targetStoreId: string) => void;
  onCheckRetroactive: (successionId: string, recordDate: string, confirmed: boolean) => void;
  isWorking: boolean;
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
});

/** データ承継の下書き・承認・実行・照合の作業画面。 */
export function DataSuccessionWorkspace({
  successions,
  isLoading,
  operationError,
  retroactiveAllowed,
  retroactiveError,
  retroactiveSuccession,
  onInitiate,
  onApprove,
  onExecute,
  onRecordCopy,
  onCheckRetroactive,
  isWorking,
}: DataSuccessionWorkspaceProps) {
  const [kind, setKind] = useState<InitiateSuccessionInput["kind"]>("business_transfer");
  const [sourceCorporationId, setSourceCorporationId] = useState("");
  const [targetCorporationId, setTargetCorporationId] = useState("");
  const [migrationDate, setMigrationDate] = useState("2026-04-01");
  const [continuity, setContinuity] =
    useState<InitiateSuccessionInput["store_id_continuity"]>("continue_existing");
  const [storeIds, setStoreIds] = useState("");
  const [consentPolicy, setConsentPolicy] =
    useState<InitiateSuccessionInput["consent_policy"]>("patient_consent");
  const [evidence, setEvidence] = useState("");
  const [executeKeys, setExecuteKeys] = useState<Record<string, string>>({});
  const [copyInputs, setCopyInputs] = useState<Record<string, { source: string; target: string }>>(
    {},
  );
  const [retroactiveId, setRetroactiveId] = useState("");
  const [retroactiveDate, setRetroactiveDate] = useState("2026-03-31");

  return (
    <div>
      <section {...stylex.props(styles.section)} aria-label="データ承継の下書き">
        <h2>データ承継の下書き</h2>
        <form
          aria-label="データ承継の下書き"
          onSubmit={(event) => {
            event.preventDefault();
            onInitiate({
              kind,
              source_corporation_id: sourceCorporationId.trim(),
              target_corporation_id: targetCorporationId.trim(),
              migration_date: migrationDate,
              store_id_continuity: continuity,
              store_ids: storeIds
                .split(",")
                .map((value) => value.trim())
                .filter((value) => value.length > 0),
              record_types: ["dispensing", "billing"],
              consent_policy: consentPolicy,
              evidence: evidence.trim() || undefined,
            });
          }}
        >
          <label {...stylex.props(styles.field)}>
            承継種別
            <select
              aria-label="承継種別"
              value={kind}
              onChange={(e) => setKind(e.target.value as InitiateSuccessionInput["kind"])}
            >
              <option value="business_transfer">事業譲渡</option>
              <option value="absorption_merger">吸収合併</option>
              <option value="incorporation">法人成り</option>
            </select>
          </label>
          <label {...stylex.props(styles.field)}>
            承継元法人ID
            <input
              aria-label="承継元法人ID"
              value={sourceCorporationId}
              onChange={(event) => setSourceCorporationId(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            承継先法人ID
            <input
              aria-label="承継先法人ID"
              value={targetCorporationId}
              onChange={(event) => setTargetCorporationId(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            システム移行日
            <input
              aria-label="システム移行日"
              type="date"
              value={migrationDate}
              onChange={(event) => setMigrationDate(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            店舗ID継続判断
            <select
              aria-label="店舗ID継続判断"
              value={continuity}
              onChange={(e) =>
                setContinuity(e.target.value as InitiateSuccessionInput["store_id_continuity"])
              }
            >
              <option value="continue_existing">継続する</option>
              <option value="issue_new">新規に発行する</option>
            </select>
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
            同意・共同利用方針
            <select
              aria-label="同意・共同利用方針"
              value={consentPolicy}
              onChange={(e) =>
                setConsentPolicy(e.target.value as InitiateSuccessionInput["consent_policy"])
              }
            >
              <option value="patient_consent">患者同意</option>
              <option value="joint_use">共同利用</option>
            </select>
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
            下書きを作成する
          </button>
        </form>
      </section>

      <section {...stylex.props(styles.section)} aria-label="承継履歴">
        <h2>承継履歴</h2>
        {isLoading ? <p>承継履歴を読み込み中…</p> : null}
        {!isLoading && successions.length === 0 ? <p>承継履歴はありません。</p> : null}
        <ul {...stylex.props(styles.list)}>
          {successions.map((item) => (
            <li key={item.id} {...stylex.props(styles.card)}>
              <p>承継ID: {item.id}</p>
              <p>種別: {item.kind}</p>
              <p>
                承継元: {item.source_corporation_id} → 承継先: {item.target_corporation_id}
              </p>
              <p>移行日: {item.migration_date}</p>
              <p>状態: {item.status}</p>
              <p>未コピー店舗: {(item.pending_store_ids ?? []).join(", ") || "なし"}</p>
              {item.status === "draft" ? (
                <button type="button" disabled={isWorking} onClick={() => onApprove(item.id)}>
                  承認する
                </button>
              ) : null}
              {item.status === "approved" ? (
                <form
                  aria-label={`${item.id}の実行`}
                  onSubmit={(event) => {
                    event.preventDefault();
                    onExecute(item.id, executeKeys[item.id]?.trim() || `succession-${item.id}`);
                  }}
                >
                  <label>
                    冪等キー
                    <input
                      aria-label={`${item.id}の冪等キー`}
                      value={executeKeys[item.id] ?? ""}
                      onChange={(event) =>
                        setExecuteKeys((prev) => ({ ...prev, [item.id]: event.target.value }))
                      }
                    />
                  </label>
                  <button type="submit" disabled={isWorking}>
                    実行する
                  </button>
                </form>
              ) : null}
              {item.status === "executed" ? (
                <form
                  aria-label={`${item.id}のコピー記録`}
                  onSubmit={(event) => {
                    event.preventDefault();
                    const entry = copyInputs[item.id] ?? { source: "", target: "" };
                    onRecordCopy(item.id, entry.source.trim(), entry.target.trim());
                  }}
                >
                  <label>
                    コピー元店舗ID
                    <input
                      aria-label={`${item.id}のコピー元店舗ID`}
                      value={copyInputs[item.id]?.source ?? ""}
                      onChange={(event) =>
                        setCopyInputs((prev) => ({
                          ...prev,
                          [item.id]: {
                            source: event.target.value,
                            target: prev[item.id]?.target ?? "",
                          },
                        }))
                      }
                    />
                  </label>
                  <label>
                    コピー先店舗ID
                    <input
                      aria-label={`${item.id}のコピー先店舗ID`}
                      value={copyInputs[item.id]?.target ?? ""}
                      onChange={(event) =>
                        setCopyInputs((prev) => ({
                          ...prev,
                          [item.id]: {
                            source: prev[item.id]?.source ?? "",
                            target: event.target.value,
                          },
                        }))
                      }
                    />
                  </label>
                  <button type="submit" disabled={isWorking}>
                    コピーを記録する
                  </button>
                </form>
              ) : null}
            </li>
          ))}
        </ul>
      </section>

      <section {...stylex.props(styles.section)} aria-label="遡及修正の可否照会">
        <h2>遡及修正の可否照会</h2>
        <form
          aria-label="遡及修正の可否照会"
          onSubmit={(event) => {
            event.preventDefault();
            onCheckRetroactive(retroactiveId.trim(), retroactiveDate, true);
          }}
        >
          <label {...stylex.props(styles.field)}>
            承継ID
            <input
              aria-label="照会対象の承継ID"
              value={retroactiveId}
              onChange={(event) => setRetroactiveId(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            記録日
            <input
              aria-label="記録日"
              type="date"
              value={retroactiveDate}
              onChange={(event) => setRetroactiveDate(event.target.value)}
            />
          </label>
          <button type="submit">遡及可否を照会する</button>
        </form>
        {retroactiveError ? (
          <p role="alert" {...stylex.props(styles.error)}>
            {retroactiveError}
          </p>
        ) : null}
        {retroactiveAllowed === true ? <p>遡及修正できます。</p> : null}
        {retroactiveSuccession ? (
          <div>
            <p>承認済み参照範囲の移行日: {retroactiveSuccession.migration_date}</p>
            <p>承認済み参照範囲の店舗: {(retroactiveSuccession.store_ids ?? []).join(", ")}</p>
            <p>
              承認済み参照範囲の記録種別: {(retroactiveSuccession.record_types ?? []).join(", ")}
            </p>
          </div>
        ) : null}
      </section>
    </div>
  );
}
