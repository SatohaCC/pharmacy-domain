"use client";

import * as stylex from "@stylexjs/stylex";
import { useMemo, useState } from "react";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import type {
  ConfirmPharmacyRecognitionInput,
  RegisterPharmacyRecognitionInput,
  UpdatePharmacyRecognitionInput,
} from "./api";
import { pharmacyRecognitionsWorkspaceStyles as s } from "./PharmacyRecognitionsWorkspace.styles";
import type { PharmacyRecognition } from "./schemas";

const NO_PREDECESSOR_VALUE = "__none__";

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

const KIND_OPTIONS: readonly SelectOption[] = Object.entries(PHARMACY_RECOGNITION_KIND_LABELS).map(
  ([value, label]) => ({ value, label }),
);

const STATUS_OPTIONS: readonly SelectOption[] = Object.entries(
  PHARMACY_RECOGNITION_STATUS_LABELS,
).map(([value, label]) => ({ value, label }));

export interface PharmacyRecognitionsWorkspaceProps {
  storeId: string;
  storeOptions: readonly SelectOption[];
  isLoadingStores?: boolean;
  asOf: string;
  recognitions: PharmacyRecognition[];
  actionError: string | null;
  isWorking: boolean;
  isLoadingList: boolean;
  readOnly?: boolean;
  viewerNotice?: string | null;
  onStoreIdChange: (storeId: string) => void;
  onAsOfChange: (asOf: string) => void;
  onRegister?: (input: { storeId: string; body: RegisterPharmacyRecognitionInput }) => void;
  onUpdate?: (input: {
    storeId: string;
    recognitionId: string;
    body: UpdatePharmacyRecognitionInput;
  }) => void;
  onConfirm?: (input: {
    storeId: string;
    recognitionId: string;
    body: ConfirmPharmacyRecognitionInput;
  }) => void;
}

function statusBadgeTone(status: string): "success" | "danger" | "neutral" {
  if (status === "confirmed") return "success";
  if (status === "revoked") return "danger";
  return "neutral";
}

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

/** 薬局認定の新規登録・更新申請・認定確認・基準日照会画面。readOnly 時は登録・改訂・確認操作を表示しない。 */
export function PharmacyRecognitionsWorkspace({
  storeId,
  storeOptions,
  isLoadingStores = false,
  asOf,
  recognitions,
  actionError,
  isWorking,
  isLoadingList,
  readOnly = false,
  viewerNotice = null,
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
  const [storeError, setStoreError] = useState<string | null>(null);

  const groups = useMemo(() => groupRecognitionsByKind(recognitions), [recognitions]);
  const editingTarget = editingId
    ? (recognitions.find((recognition) => recognition.id === editingId) ?? null)
    : null;
  // 更新元は同一区分かつ後継未登録の認定に絞り、選択時のサーバーエラーを防ぐ。
  const predecessorItems = useMemo<readonly SelectOption[]>(() => {
    const succeededIds = new Set(
      recognitions.flatMap((recognition) =>
        recognition.predecessor_id ? [recognition.predecessor_id] : [],
      ),
    );
    const candidates = recognitions
      .filter((recognition) => recognition.kind === kind && !succeededIds.has(recognition.id))
      .map((recognition) => ({
        value: recognition.id,
        label: `${PHARMACY_RECOGNITION_KIND_LABELS[recognition.kind] ?? recognition.kind} ${recognition.valid_from}〜${recognition.valid_to ?? "終了日なし"}`,
      }));
    return [{ value: NO_PREDECESSOR_VALUE, label: "なし（新規）" }, ...candidates];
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
    <div {...stylex.props(s.root)}>
      {viewerNotice ? (
        <Alert tone="info" title="閲覧専用モード">
          {viewerNotice}
        </Alert>
      ) : null}

      {actionError ? <Alert tone="error">{actionError}</Alert> : null}

      <section {...stylex.props(s.section)} aria-label="対象店舗と基準日">
        <h2 {...stylex.props(s.sectionTitle)}>対象店舗と基準日</h2>
        <div {...stylex.props(s.fieldGrid)}>
          <Select
            label="対象店舗"
            placeholder="店舗を選択してください"
            items={storeOptions}
            value={storeId || null}
            disabled={isLoadingStores}
            errorMessage={storeError ?? undefined}
            description={isLoadingStores ? "店舗一覧を読み込み中…" : undefined}
            onValueChange={(value) => {
              setEditingId(null);
              setStoreError(null);
              onStoreIdChange(value ?? "");
            }}
            style={s.fieldMedium}
          />
          <TextField
            label="基準日"
            type="date"
            value={asOf}
            onValueChange={onAsOfChange}
            style={s.fieldCompact}
          />
        </div>
      </section>

      <section
        {...stylex.props(s.section)}
        aria-label={readOnly ? "薬局認定の一覧" : "薬局認定の登録"}
      >
        <h2 {...stylex.props(s.sectionTitle)}>
          {readOnly
            ? "薬局認定の一覧"
            : editingTarget
              ? "薬局認定の改訂"
              : "薬局認定の登録・更新申請"}
        </h2>
        {!readOnly ? (
          <>
            {editingTarget ? (
              <p {...stylex.props(s.metaText)}>
                改訂対象: {editingTarget.authority} {editingTarget.valid_from}〜
                {editingTarget.valid_to ?? "終了日なし"}
              </p>
            ) : null}
            <form
              {...stylex.props(s.form)}
              aria-label="薬局認定の登録フォーム"
              onSubmit={(event) => {
                event.preventDefault();
                const targetStoreId = storeId.trim();
                if (targetStoreId.length === 0) {
                  setStoreError("対象店舗を選択してください。");
                  return;
                }
                setStoreError(null);
                if (editingTarget) {
                  onUpdate?.({
                    storeId: targetStoreId,
                    recognitionId: editingTarget.id,
                    body: currentValues(),
                  });
                  return;
                }
                onRegister?.({
                  storeId: targetStoreId,
                  body: {
                    kind,
                    predecessor_id: predecessorId.length > 0 ? predecessorId : null,
                    ...currentValues(),
                  },
                });
              }}
            >
              <div {...stylex.props(s.fieldGrid)}>
                <Select
                  label="認定区分"
                  items={KIND_OPTIONS}
                  value={kind}
                  disabled={editingTarget !== null}
                  onValueChange={(value) => {
                    if (value) {
                      setKind(value);
                      setPredecessorId("");
                    }
                  }}
                  style={s.fieldMedium}
                />
                <Select
                  label="状態"
                  items={STATUS_OPTIONS}
                  value={status}
                  onValueChange={(value) => {
                    if (value) setStatus(value);
                  }}
                  style={s.fieldCompact}
                />
              </div>
              <TextField
                label="認定機関"
                value={authority}
                onValueChange={setAuthority}
                required
                style={s.fieldWide}
              />
              <div {...stylex.props(s.fieldGrid)}>
                <TextField
                  label="認定期間開始日"
                  type="date"
                  value={validFrom}
                  onValueChange={setValidFrom}
                  style={s.fieldCompact}
                />
                <TextField
                  label="認定期間終了日"
                  description="この日を含まない"
                  type="date"
                  value={validTo}
                  onValueChange={setValidTo}
                  style={s.fieldCompact}
                />
              </div>
              <Select
                label="更新元認定"
                items={predecessorItems}
                value={predecessorId || NO_PREDECESSOR_VALUE}
                disabled={editingTarget !== null}
                onValueChange={(value) => {
                  setPredecessorId(!value || value === NO_PREDECESSOR_VALUE ? "" : value);
                }}
                style={s.fieldWide}
              />
              <TextField
                label="根拠メモ"
                value={evidence}
                onValueChange={setEvidence}
                style={s.fieldWide}
              />
              <div {...stylex.props(s.actions)}>
                <Button type="submit" disabled={isWorking}>
                  {editingTarget ? "改訂を確定する" : "薬局認定を登録する"}
                </Button>
                {editingTarget ? (
                  <Button
                    variant="outlined"
                    disabled={isWorking}
                    onClick={() => setEditingId(null)}
                  >
                    改訂をやめる
                  </Button>
                ) : null}
              </div>
            </form>
          </>
        ) : null}

        {isLoadingList ? (
          <Spinner size="md" label="薬局認定を読み込み中…" showLabel />
        ) : storeId.trim().length === 0 ? (
          <p {...stylex.props(s.emptyText)}>対象店舗を選択すると薬局認定の履歴が表示されます。</p>
        ) : (
          groups.map((group) => (
            <div key={group.key} {...stylex.props(s.group)}>
              <h3 {...stylex.props(s.subTitle)}>{group.heading}</h3>
              <ul {...stylex.props(s.list)} aria-label="薬局認定の履歴">
                {group.recognitions.map((recognition) => (
                  <li key={recognition.id} {...stylex.props(s.card)}>
                    <div {...stylex.props(s.cardHeader)}>
                      <span>
                        認定機関: {recognition.authority} 認定期間: {recognition.valid_from} 〜{" "}
                        {recognition.valid_to ?? "終了日なし"}
                      </span>
                      <Badge tone={statusBadgeTone(recognition.status)}>
                        状態:{" "}
                        {PHARMACY_RECOGNITION_STATUS_LABELS[recognition.status] ??
                          recognition.status}
                      </Badge>
                    </div>
                    {recognition.predecessor_id || recognition.evidence ? (
                      <p {...stylex.props(s.metaText)}>
                        {recognition.predecessor_id
                          ? `更新元認定ID: ${recognition.predecessor_id} `
                          : ""}
                        {recognition.evidence ? `根拠: ${recognition.evidence}` : ""}
                      </p>
                    ) : null}
                    {!readOnly ? (
                      <div {...stylex.props(s.actions)}>
                        <Button
                          size="sm"
                          variant="outlined"
                          disabled={isWorking}
                          onClick={() => startEditing(recognition)}
                        >
                          この認定を改訂する
                        </Button>
                        {recognition.status === "application_pending" ? (
                          <Button
                            size="sm"
                            variant="filled"
                            disabled={isWorking}
                            onClick={() =>
                              onConfirm?.({
                                storeId: storeId.trim(),
                                recognitionId: recognition.id,
                                body: {},
                              })
                            }
                          >
                            認定を確認する
                          </Button>
                        ) : null}
                      </div>
                    ) : null}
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
