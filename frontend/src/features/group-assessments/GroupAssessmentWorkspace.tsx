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
import type { FourPointSet, GroupAssessmentItem } from "./schemas";

export interface GroupAssessmentWorkspaceProps {
  storeOptions?: readonly SelectOption[];
  assessments: GroupAssessmentItem[];
  isLoading: boolean;
  confirmError: Error | string | null;
  fourPoint: FourPointSet | null;
  fourPointError: Error | string | null;
  onConfirm: (input: {
    regime_version: string;
    basis_date: string;
    target_corporation_ids: string[];
    evidence: string;
  }) => void;
  onSearchFourPoint: (storeId: string, asOf: string) => void;
  isConfirming: boolean;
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

/** 同一グループ判定の確定・履歴・4点セット確認の作業画面。 */
export function GroupAssessmentWorkspace({
  storeOptions,
  assessments,
  isLoading,
  confirmError,
  fourPoint,
  fourPointError,
  onConfirm,
  onSearchFourPoint,
  isConfirming,
}: GroupAssessmentWorkspaceProps) {
  const [regimeVersion, setRegimeVersion] = useState("2026-04");
  const [basisDate, setBasisDate] = useState("2026-04-01");
  const [targets, setTargets] = useState("");
  const [evidence, setEvidence] = useState("");
  const [storeId, setStoreId] = useState("");
  const [useHistoricalStore, setUseHistoricalStore] = useState(false);
  const [asOf, setAsOf] = useState("2026-04-01");

  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);
  const selectStore = storeOptions !== undefined && !useHistoricalStore;
  const canSearch = selectStore
    ? storeOptions.some((store) => store.value === storeId)
    : storeId.trim().length > 0;

  return (
    <div>
      <ActionConfirmation action={pendingAction} onClose={() => setPendingAction(null)} />
      <section {...stylex.props(styles.section)} aria-label="同一グループ判定の確定">
        <h2>同一グループ判定の確定</h2>
        <form
          {...stylex.props(styles.form)}
          aria-label="同一グループ判定の確定"
          onSubmit={(event) => {
            event.preventDefault();
            const input = {
              regime_version: regimeVersion.trim(),
              basis_date: basisDate,
              target_corporation_ids: targets
                .split(",")
                .map((value) => value.trim())
                .filter((value) => value.length > 0),
              evidence: evidence.trim(),
            };
            setPendingAction({
              title: "同一グループ判定を確定",
              description: `制度版 ${input.regime_version}、基準日 ${input.basis_date}、対象法人 ${input.target_corporation_ids.join("、")} の判定を確定します。`,
              run: () => onConfirm(input),
            });
          }}
        >
          <TextField
            label="制度版"
            value={regimeVersion}
            onValueChange={(value) => setRegimeVersion(value)}
          />
          <TextField
            label="基準日"
            type="date"
            value={basisDate}
            onValueChange={(value) => setBasisDate(value)}
          />
          <TextField
            label="対象法人ID"
            value={targets}
            onValueChange={(value) => setTargets(value)}
            placeholder="corp-a, corp-b"
          />
          <TextField label="根拠" value={evidence} onValueChange={(value) => setEvidence(value)} />
          <RequestErrorAlert
            error={confirmError}
            title="判定を確定できませんでした"
            backHref={storeOptions ? "/tenant" : "/vendor/corporations"}
          />
          <Button type="submit" disabled={isConfirming}>
            確定する
          </Button>
        </form>
      </section>

      <section {...stylex.props(styles.section)} aria-label="判定履歴">
        <h2>判定履歴</h2>
        {isLoading ? <p>判定履歴を読み込み中…</p> : null}
        {!isLoading && assessments.length === 0 ? <p>判定履歴はありません。</p> : null}
        <ul {...stylex.props(styles.list)}>
          {assessments.map((item) => (
            <li key={item.id} {...stylex.props(styles.card)}>
              <p>制度版: {item.regime_version}</p>
              <p>基準日: {item.basis_date}</p>
              <p>結果メンバー: {item.member_corporation_ids.join(", ")}</p>
              <Badge>状態: {item.status}</Badge>
            </li>
          ))}
        </ul>
      </section>

      <section {...stylex.props(styles.section)} aria-label="4点セット確認">
        <h2>4点セット確認</h2>
        <form
          {...stylex.props(styles.form)}
          aria-label="4点セット確認"
          onSubmit={(event) => {
            event.preventDefault();
            if (canSearch) {
              onSearchFourPoint(storeId.trim(), asOf);
            }
          }}
        >
          {storeOptions && (
            <Checkbox
              label="調剤実施日時点の店舗が一覧にない"
              checked={useHistoricalStore}
              onCheckedChange={(checked) => {
                setUseHistoricalStore(checked === true);
                setStoreId("");
              }}
            />
          )}
          {selectStore ? (
            <Select
              label="店舗"
              items={storeOptions}
              value={storeId || null}
              onValueChange={(value) => setStoreId(value ?? "")}
              required
            />
          ) : (
            <TextField
              label="店舗ID"
              value={storeId}
              onValueChange={(value) => setStoreId(value)}
            />
          )}
          <TextField
            label="調剤実施日"
            type="date"
            value={asOf}
            onValueChange={(value) => setAsOf(value)}
          />
          <Button type="submit" disabled={!canSearch}>
            4点セットを表示する
          </Button>
        </form>
        <RequestErrorAlert
          error={fourPointError}
          title="4点セットを照会できませんでした"
          backHref={storeOptions ? "/tenant" : "/vendor/corporations"}
        />
        {fourPoint ? (
          <div>
            <p>開設者: {fourPoint.opener_corporation_name}</p>
            <p>管理薬剤師: {fourPoint.managing_pharmacist_name ?? "未設定"}</p>
            <p>保険薬局コード: {fourPoint.insurance_pharmacy_code ?? "未設定"}</p>
            <p>確認済み施設基準: {fourPoint.confirmed_facility_standards.join(", ") || "なし"}</p>
          </div>
        ) : null}
      </section>
    </div>
  );
}
