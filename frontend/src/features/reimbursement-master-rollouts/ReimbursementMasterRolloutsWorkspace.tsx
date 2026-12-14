"use client";

import * as stylex from "@stylexjs/stylex";
import { useEffect, useRef, useState } from "react";
import type {
  MarkStoreMasterApplicationAppliedInput,
  MarkStoreMasterApplicationFailedInput,
  RegisterReimbursementMasterRolloutInput,
  RetryStoreMasterApplicationInput,
} from "./api";
import type { ReimbursementMasterRollout } from "./schemas";

const MASTER_KIND_LABELS: Record<string, string> = {
  drug_price: "薬価",
  dispensing_fee: "調剤報酬",
  local_public: "地方公費",
  other: "その他",
};

const APPLICATION_STATUS_LABELS: Record<string, string> = {
  pending: "適用予定",
  applied: "適用済み",
  failed: "配信失敗",
};

export interface ReimbursementMasterRolloutsWorkspaceProps {
  rollouts: ReimbursementMasterRollout[];
  actionError: string | null;
  isWorking: boolean;
  onRegister: (input: RegisterReimbursementMasterRolloutInput) => void;
  onApplied: (input: {
    rolloutId: string;
    applicationId: string;
    body: MarkStoreMasterApplicationAppliedInput;
  }) => void;
  onFailed: (input: {
    rolloutId: string;
    applicationId: string;
    body: MarkStoreMasterApplicationFailedInput;
  }) => void;
  onRetry: (input: {
    rolloutId: string;
    applicationId: string;
    body: RetryStoreMasterApplicationInput;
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
});

/** 配信版の見出し行。各店舗の適用版（種別・地域・版）と適用日を識別できる形で返す。 */
export function rolloutHeading(rollout: ReimbursementMasterRollout): string {
  const kindLabel = MASTER_KIND_LABELS[rollout.kind] ?? rollout.kind;
  return `${kindLabel} ${rollout.region} 版 ${rollout.version} 適用日: ${rollout.effective_date}`;
}

/** 算定用マスタの配信登録と店舗別適用確認の画面。 */
export function ReimbursementMasterRolloutsWorkspace({
  rollouts,
  actionError,
  isWorking,
  onRegister,
  onApplied,
  onFailed,
  onRetry,
}: ReimbursementMasterRolloutsWorkspaceProps) {
  const [kind, setKind] = useState("drug_price");
  const [version, setVersion] = useState("2026-04");
  const [region, setRegion] = useState("東京都");
  const [effectiveDate, setEffectiveDate] = useState("2026-04-01");
  const [storeIdsText, setStoreIdsText] = useState("");
  const [sourceReference, setSourceReference] = useState("");
  // 失敗理由は適用記録ごとに入力し、他店舗への誤送信を防ぐ。
  const [failureReasons, setFailureReasons] = useState<Record<string, string>>({});
  // 送信済みの適用記録ID。成功確定（pendingでなくなる）後に理由入力を消去する。
  const submittedIdsRef = useRef<Set<string>>(new Set());
  useEffect(() => {
    const pendingIds = new Set(
      rollouts.flatMap((rollout) =>
        (rollout.store_applications ?? [])
          .filter((application) => application.status === "pending")
          .map((application) => application.id),
      ),
    );
    for (const submittedId of submittedIdsRef.current) {
      if (!pendingIds.has(submittedId)) {
        submittedIdsRef.current.delete(submittedId);
        setFailureReasons((previous) => {
          if (!(submittedId in previous)) {
            return previous;
          }
          const next = { ...previous };
          delete next[submittedId];
          return next;
        });
      }
    }
  }, [rollouts]);

  const storeIds = storeIdsText
    .split(/[\s,]+/)
    .map((value) => value.trim())
    .filter((value) => value.length > 0);

  return (
    <div>
      <section {...stylex.props(styles.section)} aria-label="算定用マスタの配信">
        <h2>算定用マスタの配信</h2>
        <form
          aria-label="算定用マスタ配信フォーム"
          onSubmit={(event) => {
            event.preventDefault();
            onRegister({
              kind,
              version: version.trim(),
              region: region.trim(),
              effective_date: effectiveDate,
              store_ids: storeIds,
              source_reference: sourceReference.trim().length > 0 ? sourceReference.trim() : null,
            });
          }}
        >
          <label {...stylex.props(styles.field)}>
            マスタ種別
            <select aria-label="マスタ種別" value={kind} onChange={(e) => setKind(e.target.value)}>
              {Object.entries(MASTER_KIND_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label {...stylex.props(styles.field)}>
            バージョン識別子
            <input
              aria-label="バージョン識別子"
              value={version}
              onChange={(e) => setVersion(e.target.value)}
              required
            />
          </label>
          <label {...stylex.props(styles.field)}>
            対象地域
            <input
              aria-label="対象地域"
              value={region}
              onChange={(e) => setRegion(e.target.value)}
              required
            />
          </label>
          <label {...stylex.props(styles.field)}>
            適用日
            <input
              aria-label="適用日"
              type="date"
              value={effectiveDate}
              onChange={(e) => setEffectiveDate(e.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            対象店舗ID（1行に1件）
            <textarea
              aria-label="対象店舗ID"
              value={storeIdsText}
              onChange={(e) => setStoreIdsText(e.target.value)}
              required
            />
          </label>
          <label {...stylex.props(styles.field)}>
            配信元資料
            <input
              aria-label="配信元資料"
              value={sourceReference}
              onChange={(e) => setSourceReference(e.target.value)}
            />
          </label>
          {actionError ? (
            <p role="alert" {...stylex.props(styles.error)}>
              {actionError}
            </p>
          ) : null}
          <button type="submit" disabled={isWorking}>
            算定用マスタを配信する
          </button>
        </form>
      </section>

      <section {...stylex.props(styles.section)} aria-label="配信版と店舗別適用状況">
        <h2>配信版と店舗別適用状況</h2>
        <ul {...stylex.props(styles.list)} aria-label="算定用マスタ配信版履歴">
          {rollouts.map((rollout) => (
            <li key={rollout.id} {...stylex.props(styles.card)}>
              <span {...stylex.props(styles.badge)}>{rolloutHeading(rollout)}</span>
              {rollout.source_reference ? <> 配信元資料: {rollout.source_reference}</> : null}
              <ul {...stylex.props(styles.list)} aria-label="店舗別適用記録">
                {(rollout.store_applications ?? []).map((application) => (
                  <li key={application.id}>
                    店舗ID: {application.store_id} 状態:{" "}
                    {APPLICATION_STATUS_LABELS[application.status] ?? application.status}
                    {application.failure_reason ? (
                      <> 失敗理由: {application.failure_reason}</>
                    ) : null}
                    {application.applied_at ? <> 適用日時: {application.applied_at}</> : null}
                    <div>
                      {application.status === "pending" ? (
                        <>
                          <button
                            type="button"
                            disabled={isWorking}
                            onClick={() =>
                              onApplied({
                                rolloutId: rollout.id,
                                applicationId: application.id,
                                body: {},
                              })
                            }
                          >
                            適用済みにする
                          </button>{" "}
                          <label {...stylex.props(styles.field)}>
                            失敗理由（{application.store_id}）
                            <input
                              aria-label={`失敗理由（${application.store_id}）`}
                              value={failureReasons[application.id] ?? ""}
                              onChange={(e) =>
                                setFailureReasons((previous) => ({
                                  ...previous,
                                  [application.id]: e.target.value,
                                }))
                              }
                            />
                          </label>{" "}
                          <button
                            type="button"
                            disabled={
                              isWorking ||
                              (failureReasons[application.id] ?? "").trim().length === 0
                            }
                            onClick={() => {
                              const reason = (failureReasons[application.id] ?? "").trim();
                              // 送信を記録する。成功確定後に理由入力を消去し、失敗時は再送のため残す。
                              submittedIdsRef.current.add(application.id);
                              onFailed({
                                rolloutId: rollout.id,
                                applicationId: application.id,
                                body: { failure_reason: reason },
                              });
                            }}
                          >
                            配信失敗にする
                          </button>
                        </>
                      ) : null}
                      {application.status === "failed" ? (
                        <button
                          type="button"
                          disabled={isWorking}
                          onClick={() =>
                            onRetry({
                              rolloutId: rollout.id,
                              applicationId: application.id,
                              body: {},
                            })
                          }
                        >
                          再配信する
                        </button>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
