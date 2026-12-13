"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import type { FourPointSet, GroupAssessmentItem } from "./schemas";

export interface GroupAssessmentWorkspaceProps {
  assessments: GroupAssessmentItem[];
  isLoading: boolean;
  confirmError: string | null;
  fourPoint: FourPointSet | null;
  fourPointError: string | null;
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

/** 同一グループ判定の確定・履歴・4点セット確認の作業画面。 */
export function GroupAssessmentWorkspace({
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
  const [asOf, setAsOf] = useState("2026-04-01");

  return (
    <div>
      <section {...stylex.props(styles.section)} aria-label="同一グループ判定の確定">
        <h2>同一グループ判定の確定</h2>
        <form
          aria-label="同一グループ判定の確定"
          onSubmit={(event) => {
            event.preventDefault();
            onConfirm({
              regime_version: regimeVersion.trim(),
              basis_date: basisDate,
              target_corporation_ids: targets
                .split(",")
                .map((value) => value.trim())
                .filter((value) => value.length > 0),
              evidence: evidence.trim(),
            });
          }}
        >
          <label {...stylex.props(styles.field)}>
            制度版
            <input
              aria-label="制度版"
              value={regimeVersion}
              onChange={(event) => setRegimeVersion(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            基準日
            <input
              aria-label="基準日"
              type="date"
              value={basisDate}
              onChange={(event) => setBasisDate(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            対象法人ID（カンマ区切り）
            <input
              aria-label="対象法人ID"
              value={targets}
              onChange={(event) => setTargets(event.target.value)}
              placeholder="corp-a, corp-b"
            />
          </label>
          <label {...stylex.props(styles.field)}>
            根拠
            <input
              aria-label="根拠"
              value={evidence}
              onChange={(event) => setEvidence(event.target.value)}
            />
          </label>
          {confirmError ? (
            <p role="alert" {...stylex.props(styles.error)}>
              {confirmError}
            </p>
          ) : null}
          <button type="submit" disabled={isConfirming}>
            確定する
          </button>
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
              <p>状態: {item.status}</p>
            </li>
          ))}
        </ul>
      </section>

      <section {...stylex.props(styles.section)} aria-label="4点セット確認">
        <h2>4点セット確認</h2>
        <form
          aria-label="4点セット確認"
          onSubmit={(event) => {
            event.preventDefault();
            onSearchFourPoint(storeId.trim(), asOf);
          }}
        >
          <label {...stylex.props(styles.field)}>
            店舗ID
            <input
              aria-label="店舗ID"
              value={storeId}
              onChange={(event) => setStoreId(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            調剤実施日
            <input
              aria-label="調剤実施日"
              type="date"
              value={asOf}
              onChange={(event) => setAsOf(event.target.value)}
            />
          </label>
          <button type="submit">4点セットを表示する</button>
        </form>
        {fourPointError ? (
          <p role="alert" {...stylex.props(styles.error)}>
            {fourPointError}
          </p>
        ) : null}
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
