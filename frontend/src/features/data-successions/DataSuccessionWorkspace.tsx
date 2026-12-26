"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { RequestErrorAlert } from "@/features/form-error/RequestErrorAlert";
import {
  ActionConfirmation,
  type PendingAction,
} from "@/shared/components/action-confirmation/ActionConfirmation";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { TextField } from "@/shared/ui/text-field/TextField";
import { tokens } from "../../shared/styles/tokens.stylex";
import type { InitiateSuccessionInput } from "./api";
import type { SuccessionItem } from "./schemas";

export interface DataSuccessionWorkspaceProps {
  storeOptions?: readonly SelectOption[];
  successions: SuccessionItem[];
  isLoading: boolean;
  operationError: Error | string | null;
  retroactiveAllowed: boolean | null;
  retroactiveError: Error | string | null;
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

/** データ承継の下書き・承認・実行・照合の作業画面。 */
export function DataSuccessionWorkspace({
  storeOptions,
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
  const [selectedStores, setSelectedStores] = useState<string[]>([]);
  const [includeUnlistedStores, setIncludeUnlistedStores] = useState(false);
  const canEnterStoreIds = !storeOptions || includeUnlistedStores;
  const [consentPolicy, setConsentPolicy] =
    useState<InitiateSuccessionInput["consent_policy"]>("patient_consent");
  const [evidence, setEvidence] = useState("");
  const [executeKeys, setExecuteKeys] = useState<Record<string, string>>({});
  const [copyInputs, setCopyInputs] = useState<Record<string, { source: string; target: string }>>(
    {},
  );
  const [retroactiveId, setRetroactiveId] = useState("");
  const [retroactiveDate, setRetroactiveDate] = useState("2026-03-31");

  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);

  return (
    <div>
      <ActionConfirmation action={pendingAction} onClose={() => setPendingAction(null)} />
      <section {...stylex.props(styles.section)} aria-label="データ承継の下書き">
        <h2>データ承継の下書き</h2>
        <form
          {...stylex.props(styles.form)}
          aria-label="データ承継の下書き"
          onSubmit={(event) => {
            event.preventDefault();
            onInitiate({
              kind,
              source_corporation_id: sourceCorporationId.trim(),
              target_corporation_id: targetCorporationId.trim(),
              migration_date: migrationDate,
              store_id_continuity: continuity,
              store_ids: Array.from(
                new Set([
                  ...selectedStores,
                  ...(canEnterStoreIds
                    ? storeIds
                        .split(",")
                        .map((id) => id.trim())
                        .filter(Boolean)
                    : []),
                ]),
              ),
              record_types: ["dispensing", "billing"],
              consent_policy: consentPolicy,
              evidence: evidence.trim() || undefined,
            });
          }}
        >
          <Select
            label="承継種別"
            value={kind}
            items={[
              { value: "business_transfer", label: "事業譲渡" },
              { value: "absorption_merger", label: "吸収合併" },
              { value: "incorporation", label: "法人成り" },
            ]}
            onValueChange={(value) => {
              if (value) setKind(value as InitiateSuccessionInput["kind"]);
            }}
          />
          <TextField
            label="承継元法人ID"
            value={sourceCorporationId}
            onValueChange={(value) => setSourceCorporationId(value)}
          />
          <TextField
            label="承継先法人ID"
            value={targetCorporationId}
            onValueChange={(value) => setTargetCorporationId(value)}
          />
          <TextField
            label="システム移行日"
            type="date"
            value={migrationDate}
            onValueChange={(value) => setMigrationDate(value)}
          />
          <Select
            label="店舗ID継続判断"
            value={continuity}
            items={[
              { value: "continue_existing", label: "継続する" },
              { value: "issue_new", label: "新規に発行する" },
            ]}
            onValueChange={(value) => {
              if (value) setContinuity(value as InitiateSuccessionInput["store_id_continuity"]);
            }}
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
              label="一覧にない承継元店舗を追加する"
              checked={includeUnlistedStores}
              onCheckedChange={(checked) => setIncludeUnlistedStores(checked === true)}
            />
          )}
          {canEnterStoreIds && (
            <TextField
              label="対象店舗ID"
              value={storeIds}
              onValueChange={(value) => setStoreIds(value)}
              placeholder="store-1, store-2"
            />
          )}
          <Select
            label="同意・共同利用方針"
            value={consentPolicy}
            items={[
              { value: "patient_consent", label: "患者同意" },
              { value: "joint_use", label: "共同利用" },
            ]}
            onValueChange={(value) => {
              if (value) setConsentPolicy(value as InitiateSuccessionInput["consent_policy"]);
            }}
          />
          <TextField label="根拠" value={evidence} onValueChange={(value) => setEvidence(value)} />
          <RequestErrorAlert
            error={operationError}
            title="承継を更新できませんでした"
            backHref={storeOptions ? "/tenant" : "/vendor/corporations"}
          />
          <Button type="submit" disabled={isWorking}>
            下書きを作成する
          </Button>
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
              <Badge>状態: {item.status}</Badge>
              <p>未コピー店舗: {(item.pending_store_ids ?? []).join(", ") || "なし"}</p>
              {item.status === "draft" ? (
                <Button
                  type="button"
                  disabled={isWorking}
                  onClick={() =>
                    setPendingAction({
                      title: "承継を承認",
                      description: `承継ID ${item.id} の承継を承認します。`,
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
                  aria-label={`${item.id}の実行`}
                  onSubmit={(event) => {
                    event.preventDefault();
                    setPendingAction({
                      title: "承継を実行",
                      description: `承継ID ${item.id} の承継を実行します。`,
                      run: () =>
                        onExecute(item.id, executeKeys[item.id]?.trim() || `succession-${item.id}`),
                    });
                  }}
                >
                  <TextField
                    label={`${item.id}の冪等キー`}
                    value={executeKeys[item.id] ?? ""}
                    onValueChange={(value) =>
                      setExecuteKeys((prev) => ({ ...prev, [item.id]: value }))
                    }
                  />
                  <Button type="submit" disabled={isWorking}>
                    実行する
                  </Button>
                </form>
              ) : null}
              {item.status === "executed" ? (
                <form
                  {...stylex.props(styles.form)}
                  aria-label={`${item.id}のコピー記録`}
                  onSubmit={(event) => {
                    event.preventDefault();
                    const entry = copyInputs[item.id] ?? { source: "", target: "" };
                    const target =
                      storeOptions && item.store_id_continuity === "continue_existing"
                        ? entry.source
                        : entry.target;
                    if (
                      storeOptions &&
                      (!item.pending_store_ids?.includes(entry.source) || !target.trim())
                    ) {
                      return;
                    }
                    setPendingAction({
                      title: "店舗コピーを記録",
                      description: `承継ID ${item.id} の店舗コピー（${entry.source.trim()} → ${target.trim()}）を記録します。`,
                      run: () => onRecordCopy(item.id, entry.source.trim(), target.trim()),
                    });
                  }}
                >
                  {storeOptions ? (
                    <Select
                      label="コピー元店舗"
                      items={(item.pending_store_ids ?? []).map((value) => ({
                        value,
                        label: storeOptions.find((store) => store.value === value)?.label ?? value,
                      }))}
                      value={copyInputs[item.id]?.source || null}
                      onValueChange={(value) =>
                        setCopyInputs((previous) => ({
                          ...previous,
                          [item.id]: {
                            source: value ?? "",
                            target: previous[item.id]?.target ?? "",
                          },
                        }))
                      }
                      required
                    />
                  ) : (
                    <TextField
                      label={`${item.id}のコピー元店舗ID`}
                      value={copyInputs[item.id]?.source ?? ""}
                      onValueChange={(value) =>
                        setCopyInputs((prev) => ({
                          ...prev,
                          [item.id]: {
                            source: value,
                            target: prev[item.id]?.target ?? "",
                          },
                        }))
                      }
                    />
                  )}
                  {(!storeOptions || item.store_id_continuity === "issue_new") && (
                    <TextField
                      label={`${item.id}のコピー先店舗ID`}
                      value={copyInputs[item.id]?.target ?? ""}
                      onValueChange={(value) =>
                        setCopyInputs((prev) => ({
                          ...prev,
                          [item.id]: {
                            source: prev[item.id]?.source ?? "",
                            target: value,
                          },
                        }))
                      }
                    />
                  )}
                  <Button type="submit" disabled={isWorking}>
                    コピーを記録する
                  </Button>
                </form>
              ) : null}
            </li>
          ))}
        </ul>
      </section>

      <section {...stylex.props(styles.section)} aria-label="遡及修正の可否照会">
        <h2>遡及修正の可否照会</h2>
        <form
          {...stylex.props(styles.form)}
          aria-label="遡及修正の可否照会"
          onSubmit={(event) => {
            event.preventDefault();
            onCheckRetroactive(retroactiveId.trim(), retroactiveDate, true);
          }}
        >
          <TextField
            label="照会対象の承継ID"
            value={retroactiveId}
            onValueChange={(value) => setRetroactiveId(value)}
          />
          <TextField
            label="記録日"
            type="date"
            value={retroactiveDate}
            onValueChange={(value) => setRetroactiveDate(value)}
          />
          <Button type="submit">遡及可否を照会する</Button>
        </form>
        <RequestErrorAlert
          error={retroactiveError}
          title="遡及可否を照会できませんでした"
          backHref={storeOptions ? "/tenant" : "/vendor/corporations"}
        />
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
