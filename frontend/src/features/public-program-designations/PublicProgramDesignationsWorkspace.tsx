"use client";

import * as stylex from "@stylexjs/stylex";
import { useMemo, useState } from "react";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type {
  RegisterPublicProgramDesignationInput,
  UpdatePublicProgramDesignationInput,
} from "./api";
import type { PublicProgramDesignation } from "./schemas";

const PUBLIC_PROGRAM_KIND_LABELS: Record<string, string> = {
  public_assistance: "生活保護",
  independence_support_mental: "自立支援（精神通院医療）",
  independence_support_rehabilitation: "自立支援（更生医療）",
  independence_support_development: "自立支援（育成医療）",
  intractable_disease: "難病",
  tuberculosis: "結核",
  workers_compensation: "労災",
  long_term_care: "介護保険（居宅療養管理指導）",
  other: "その他",
};

export interface PublicProgramDesignationsWorkspaceProps {
  storeId: string;
  asOf: string;
  designations: PublicProgramDesignation[];
  actionError: string | null;
  isWorking: boolean;
  isLoadingList?: boolean;
  onStoreIdChange: (storeId: string) => void;
  onAsOfChange: (asOf: string) => void;
  onRegister: (input: { storeId: string; body: RegisterPublicProgramDesignationInput }) => void;
  onUpdate: (
    input: {
      storeId: string;
      designationId: string;
      body: UpdatePublicProgramDesignationInput;
    },
    options?: { onSuccess?: () => void },
  ) => void;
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

/** 指定を制度種別ごとにまとめる。同一店舗に複数制度を登録できることを示す。 */
export function groupDesignationsByKind(
  designations: PublicProgramDesignation[],
): Array<{ key: string; heading: string; designations: PublicProgramDesignation[] }> {
  const groups = new Map<string, PublicProgramDesignation[]>();
  for (const designation of designations) {
    const existing = groups.get(designation.kind) ?? [];
    existing.push(designation);
    groups.set(designation.kind, existing);
  }
  return [...groups.entries()].map(([kind, items]) => ({
    key: kind,
    heading: `制度: ${PUBLIC_PROGRAM_KIND_LABELS[kind] ?? kind}（${kind}）`,
    designations: items,
  }));
}

/** 公費負担医療・労災・介護指定の登録・更新・基準日照会画面。 */
export function PublicProgramDesignationsWorkspace({
  storeId,
  asOf,
  designations,
  actionError,
  isWorking,
  isLoadingList = false,
  onStoreIdChange,
  onAsOfChange,
  onRegister,
  onUpdate,
}: PublicProgramDesignationsWorkspaceProps) {
  const [kind, setKind] = useState("public_assistance");
  const [number, setNumber] = useState("");
  const [authority, setAuthority] = useState("");
  const [validFrom, setValidFrom] = useState("2026-04-01");
  const [validTo, setValidTo] = useState("");
  const [confirmed, setConfirmed] = useState(true);
  const [evidence, setEvidence] = useState("");
  const [editingTarget, setEditingTarget] = useState<PublicProgramDesignation | null>(null);

  const groups = useMemo(() => groupDesignationsByKind(designations), [designations]);

  const resetForm = () => {
    setKind("public_assistance");
    setNumber("");
    setAuthority("");
    setValidFrom("2026-04-01");
    setValidTo("");
    setConfirmed(true);
    setEvidence("");
  };

  const currentValues = (): UpdatePublicProgramDesignationInput => ({
    number: number.trim(),
    authority: authority.trim(),
    valid_from: validFrom,
    valid_to: validTo.trim().length > 0 ? validTo : null,
    confirmed,
    evidence: evidence.trim().length > 0 ? evidence.trim() : null,
  });

  /** 改訂対象の現在値をフォームへ読み込み、改訂モードに入る。空欄や別指定の入力で上書きしない。 */
  const startEditing = (designation: PublicProgramDesignation) => {
    setKind(designation.kind);
    setNumber(designation.number);
    setAuthority(designation.authority);
    setValidFrom(designation.valid_from);
    setValidTo(designation.valid_to ?? "");
    setConfirmed(designation.confirmed);
    setEvidence(designation.evidence ?? "");
    setEditingTarget(designation);
  };

  /** 改訂モードを終了し、残存値による誤登録を防ぐためフォームを初期化する。 */
  const cancelEditing = () => {
    setEditingTarget(null);
    resetForm();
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
            disabled={editingTarget !== null}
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
            disabled={editingTarget !== null}
            onChange={(event) => onAsOfChange(event.target.value)}
          />
        </label>
      </section>

      <section {...stylex.props(styles.section)} aria-label="公費指定の登録">
        <h2>公費負担医療・労災・介護指定の登録</h2>
        <form
          aria-label="公費指定の登録フォーム"
          onSubmit={(event) => {
            event.preventDefault();
            if (editingTarget) {
              onUpdate(
                {
                  storeId: storeId.trim(),
                  designationId: editingTarget.id,
                  body: currentValues(),
                },
                {
                  onSuccess: () => {
                    cancelEditing();
                  },
                },
              );
              return;
            }
            onRegister({
              storeId: storeId.trim(),
              body: { kind, ...currentValues() },
            });
          }}
        >
          {editingTarget ? (
            <p role="status">
              改訂中: {PUBLIC_PROGRAM_KIND_LABELS[editingTarget.kind] ?? editingTarget.kind}（
              {editingTarget.number}）
            </p>
          ) : null}
          <label {...stylex.props(styles.field)}>
            制度種別
            <select
              aria-label="制度種別"
              value={kind}
              disabled={editingTarget !== null || isWorking}
              onChange={(event) => setKind(event.target.value)}
            >
              {Object.entries(PUBLIC_PROGRAM_KIND_LABELS).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label {...stylex.props(styles.field)}>
            指定番号
            <input
              aria-label="指定番号"
              value={number}
              disabled={isWorking}
              onChange={(event) => setNumber(event.target.value)}
              required
            />
          </label>
          <label {...stylex.props(styles.field)}>
            根拠機関
            <input
              aria-label="根拠機関"
              value={authority}
              disabled={isWorking}
              onChange={(event) => setAuthority(event.target.value)}
              required
            />
          </label>
          <label {...stylex.props(styles.field)}>
            適用開始日
            <input
              aria-label="適用開始日"
              type="date"
              value={validFrom}
              disabled={isWorking}
              onChange={(event) => setValidFrom(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            適用終了日（この日を含まない）
            <input
              aria-label="適用終了日"
              type="date"
              value={validTo}
              disabled={isWorking}
              onChange={(event) => setValidTo(event.target.value)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            根拠確認済み
            <input
              aria-label="根拠確認済み"
              type="checkbox"
              checked={confirmed}
              disabled={isWorking}
              onChange={(event) => setConfirmed(event.target.checked)}
            />
          </label>
          <label {...stylex.props(styles.field)}>
            根拠メモ
            <input
              aria-label="根拠メモ"
              value={evidence}
              disabled={isWorking}
              onChange={(event) => setEvidence(event.target.value)}
            />
          </label>
          {actionError ? (
            <p role="alert" {...stylex.props(styles.error)}>
              {actionError}
            </p>
          ) : null}
          <button type="submit" disabled={isWorking}>
            {editingTarget ? "公費指定の改訂を確定する" : "公費指定を登録する"}
          </button>
          {editingTarget ? (
            <>
              {" "}
              <button type="button" disabled={isWorking} onClick={cancelEditing}>
                改訂をキャンセル
              </button>
            </>
          ) : null}
        </form>

        {isLoadingList ? <Spinner size="sm" label="公費指定を読み込み中…" showLabel /> : null}

        {groups.map((group) => (
          <div key={group.key}>
            <h3>{group.heading}</h3>
            <ul {...stylex.props(styles.list)} aria-label="公費指定の履歴">
              {group.designations.map((designation) => (
                <li key={designation.id} {...stylex.props(styles.card)}>
                  <span {...stylex.props(styles.badge)}>
                    指定番号: {designation.number} 根拠機関: {designation.authority}
                  </span>{" "}
                  適用期間: {designation.valid_from} 〜 {designation.valid_to ?? "終了日なし"}{" "}
                  確認状態: {designation.confirmed ? "確認済み" : "未確認"}
                  <div>
                    <button
                      type="button"
                      disabled={isWorking}
                      onClick={() => startEditing(designation)}
                    >
                      この指定を改訂する
                    </button>
                  </div>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </section>
    </div>
  );
}
