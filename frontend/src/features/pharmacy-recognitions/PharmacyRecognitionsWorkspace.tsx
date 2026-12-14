"use client";

import * as stylex from "@stylexjs/stylex";
import { useMemo, useState } from "react";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type {
  ConfirmPharmacyRecognitionInput,
  RegisterPharmacyRecognitionInput,
  UpdatePharmacyRecognitionInput,
} from "./api";
import type { PharmacyRecognition } from "./schemas";

const PHARMACY_RECOGNITION_KIND_LABELS: Record<string, string> = {
  regional_partnership: "地域連携薬局",
  specialized_medical_partnership: "専門医療機関連携薬局",
  health_promotion_support: "健康増進支援薬局（健康サポート薬局）",
  other: "その他",
};

const PHARMACY_RECOGNITION_STATUS_LABELS: Record<string, string> = {
  application_pending: "申請中",
  confirmed: "認定確認済み",
  revoked: "失効",
};

export interface PharmacyRecognitionsWorkspaceProps {
  storeId: string;
  asOf: string;
  recognitions: PharmacyRecognition[];
  actionError: string | null;
  isWorking: boolean;
  isLoadingList: boolean;
  onStoreIdChange: (storeId: string) => void;
  onAsOfChange: (asOf: string) => void;
  onRegister: (input: { storeId: string; body: RegisterPharmacyRecognitionInput }) => void;
  onUpdate: (input: {
    storeId: string;
    recognitionId: string;
    body: UpdatePharmacyRecognitionInput;
  }) => void;
  onConfirm: (input: {
    storeId: string;
    recognitionId: string;
    body: ConfirmPharmacyRecognitionInput;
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

/** 薬局認定を認定区分ごとにまとめる。新旧の認定を区分別に確認できることを示す。 */
export function groupRecognitionsByKind(
  recognitions: PharmacyRecognition[],
): Array<{ key: string; heading: string; recognitions: PharmacyRecognition[] }> {
  const groups = new Map<string, PharmacyRecognition[]>();
  for (const recognition of recognitions) {
    const existing = groups.get(recognition.kind) ?? [];
    existing.push(recognition);
    groups.set(recognition.kind, existing);
  }
  return [...groups.entries()].map(([kind, items]) => ({
    key: kind,
    heading: `認定区分: ${PHARMACY_RECOGNITION_KIND_LABELS[kind] ?? kind}（${kind}）`,
    recognitions: items,
  }));
}

/** 薬局認定の新規登録・更新申請・認定確認・基準日照会画面。 */
export function PharmacyRecognitionsWorkspace({
  storeId,
  asOf,
  recognitions,
  actionError,
  isWorking,
  isLoadingList,
  onStoreIdChange,
  onAsOfChange,
  onRegister,
  onUpdate,
  onConfirm,
}: PharmacyRecognitionsWorkspaceProps) {
  const [kind, setKind] = useState("regional_partnership");
  const [authority, setAuthority] = useState("");
  const [validFrom, setValidFrom] = useState("2026-04-01");
  const [validTo, setValidTo] = useState("");
  const [status, setStatus] = useState("application_pending");
  const [predecessorId, setPredecessorId] = useState("");
  const [evidence, setEvidence] = useState("");
  const [editingId, setEditingId] = useState<string | null>(null);

  const groups = useMemo(() => groupRecognitionsByKind(recognitions), [recognitions]);
  const editingTarget = editingId
    ? (recognitions.find((recognition) => recognition.id === editingId) ?? null)
    : null;
  // 更新元は同一区分かつ後継未登録の認定に絞り、選択時のサーバーエラーを防ぐ。
  const predecessorOptions = useMemo(() => {
    const succeededIds = new Set(
      recognitions.flatMap((recognition) =>
        recognition.predecessor_id ? [recognition.predecessor_id] : [],
      ),
    );
    return recognitions.filter(
      (recognition) => recognition.kind === kind && !succeededIds.has(recognition.id),
    );
  }, [recognitions, kind]);

  const currentValues = (): UpdatePharmacyRecognitionInput => ({
    authority: authority.trim(),
    valid_from: validFrom,
    valid_to: validTo.trim().length > 0 ? validTo : null,
    status,
    evidence: evidence.trim().length > 0 ? evidence.trim() : null,
  });

  /** 改訂対象の現在値をフォームへ読み込み、改訂モードに入る。共有値のまま送信しない。 */
  const startEditing = (recognition: PharmacyRecognition) => {
    setKind(recognition.kind);
    setAuthority(recognition.authority);
    setValidFrom(recognition.valid_from);
    setValidTo(recognition.valid_to ?? "");
    setStatus(recognition.status);
    setPredecessorId("");
    setEvidence(recognition.evidence ?? "");
    setEditingId(recognition.id);
  };

  return (
    <div>
      <section {...stylex.props(styles.section)} aria-label="対象店舗と基準日">
        <h2>対象店舗と基準日</h2>
        <label {...stylex.props(styles.field)}>
          店舗ID
          <input
            aria-label="店舗ID"
            value={storeId}
            onChange={(event) => onStoreIdChange(event.target.value)}
            placeholder="store-1"
          />
        </label>
        <label {...stylex.props(styles.field)}>
          基準日
          <input
            aria-label="基準日"
            type="date"
            value={asOf}
            onChange={(event) => onAsOfChange(event.target.value)}
          />
        </label>
      </section>

      <section {...stylex.props(styles.section)} aria-label="薬局認定の登録">
        <h2>{editingTarget ? "薬局認定の改訂" : "薬局認定の登録・更新申請"}</h2>
        {editingTarget ? (
          <p>
            改訂対象: {editingTarget.authority} {editingTarget.valid_from}〜
            {editingTarget.valid_to ?? "終了日なし"}
          </p>
        ) : null}
        <form
          aria-label="薬局認定の登録フォーム"
          onSubmit={(event) => {
            event.preventDefault();
            if (editingTarget) {
              onUpdate({
                storeId: storeId.trim(),
                recognitionId: editingTarget.id,
                body: currentValues(),
              });
              return;
            }
            onRegister({
              storeId: storeId.trim(),
              body: {
                kind,
                predecessor_id: predecessorId.length > 0 ? predecessorId : null,
                ...currentValues(),
              },
            });
          }}
        >
          <label {...stylex.props(styles.field)}>
            認定区分
            <select
              aria-label="認定区分"
              value={kind}
              disabled={editingTarget !== null}
              onChange={(event) => setKind(event.target.value)}
            >
              {Object.entries(PHARMACY_RECOGNITION_KIND_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label {...stylex.props(styles.field)}>
            認定機関
            <input
              aria-label="認定機関"
              value={authority}
              onChange={(event) => setAuthority(event.target.value)}
              required
            />
          </label>
          <label {...stylex.props(styles.field)}>
            認定期間開始日
            <input
              aria-label="認定期間開始日"
              type="date"
              value={validFrom}
              onChange={(event) => setValidFrom(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            認定期間終了日（この日を含まない）
            <input
              aria-label="認定期間終了日"
              type="date"
              value={validTo}
              onChange={(event) => setValidTo(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            状態
            <select
              aria-label="状態"
              value={status}
              onChange={(event) => setStatus(event.target.value)}
            >
              {Object.entries(PHARMACY_RECOGNITION_STATUS_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label {...stylex.props(styles.field)}>
            更新元認定
            <select
              aria-label="更新元認定"
              value={predecessorId}
              disabled={editingTarget !== null}
              onChange={(event) => setPredecessorId(event.target.value)}
            >
              <option value="">なし（新規）</option>
              {predecessorOptions.map((recognition) => (
                <option key={recognition.id} value={recognition.id}>
                  {`${PHARMACY_RECOGNITION_KIND_LABELS[recognition.kind] ?? recognition.kind} ${recognition.valid_from}〜${recognition.valid_to ?? "終了日なし"}`}
                </option>
              ))}
            </select>
          </label>
          <label {...stylex.props(styles.field)}>
            根拠メモ
            <input
              aria-label="根拠メモ"
              value={evidence}
              onChange={(event) => setEvidence(event.target.value)}
            />
          </label>
          {actionError ? (
            <p role="alert" {...stylex.props(styles.error)}>
              {actionError}
            </p>
          ) : null}
          <button type="submit" disabled={isWorking}>
            {editingTarget ? "改訂を確定する" : "薬局認定を登録する"}
          </button>{" "}
          {editingTarget ? (
            <button type="button" disabled={isWorking} onClick={() => setEditingId(null)}>
              改訂をやめる
            </button>
          ) : null}
        </form>

        {isLoadingList ? (
          <Spinner size="md" label="薬局認定を読み込み中…" showLabel />
        ) : (
          groups.map((group) => (
            <div key={group.key}>
              <h3>{group.heading}</h3>
              <ul {...stylex.props(styles.list)} aria-label="薬局認定の履歴">
                {group.recognitions.map((recognition) => (
                  <li key={recognition.id} {...stylex.props(styles.card)}>
                    <span {...stylex.props(styles.badge)}>
                      認定機関: {recognition.authority} 認定期間: {recognition.valid_from} 〜{" "}
                      {recognition.valid_to ?? "終了日なし"}
                    </span>{" "}
                    状態:{" "}
                    {PHARMACY_RECOGNITION_STATUS_LABELS[recognition.status] ?? recognition.status}
                    {recognition.predecessor_id ? (
                      <> 更新元認定ID: {recognition.predecessor_id}</>
                    ) : null}
                    {recognition.evidence ? <> 根拠: {recognition.evidence}</> : null}
                    <div>
                      <button
                        type="button"
                        disabled={isWorking}
                        onClick={() => startEditing(recognition)}
                      >
                        この認定を改訂する
                      </button>{" "}
                      {recognition.status === "application_pending" ? (
                        <button
                          type="button"
                          disabled={isWorking}
                          onClick={() =>
                            onConfirm({
                              storeId: storeId.trim(),
                              recognitionId: recognition.id,
                              body: {},
                            })
                          }
                        >
                          認定を確認する
                        </button>
                      ) : null}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          ))
        )}
      </section>
    </div>
  );
}
