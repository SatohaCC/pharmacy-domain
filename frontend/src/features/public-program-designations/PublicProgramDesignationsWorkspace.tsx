"use client";

import * as stylex from "@stylexjs/stylex";
import { useMemo, useState } from "react";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { Select, type SelectOption } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import type {
  RegisterPublicProgramDesignationInput,
  UpdatePublicProgramDesignationInput,
} from "./api";
import { publicProgramDesignationsWorkspaceStyles as s } from "./PublicProgramDesignationsWorkspace.styles";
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

const KIND_OPTIONS: readonly SelectOption[] = Object.entries(PUBLIC_PROGRAM_KIND_LABELS).map(
  ([value, label]) => ({ value, label }),
);

export interface PublicProgramDesignationsWorkspaceProps {
  storeId: string;
  storeOptions: readonly SelectOption[];
  isLoadingStores?: boolean;
  asOf: string;
  designations: PublicProgramDesignation[];
  actionError: string | null;
  isWorking: boolean;
  isLoadingList?: boolean;
  readOnly?: boolean;
  viewerNotice?: string | null;
  onStoreIdChange: (storeId: string) => void;
  onAsOfChange: (asOf: string) => void;
  onRegister?: (input: { storeId: string; body: RegisterPublicProgramDesignationInput }) => void;
  onUpdate?: (
    input: {
      storeId: string;
      designationId: string;
      body: UpdatePublicProgramDesignationInput;
    },
    options?: { onSuccess?: () => void },
  ) => void;
}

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

/** 公費負担医療・労災・介護指定の登録・更新・基準日照会画面。readOnly 時は登録・改訂操作を表示しない。 */
export function PublicProgramDesignationsWorkspace({
  storeId,
  storeOptions,
  isLoadingStores = false,
  asOf,
  designations,
  actionError,
  isWorking,
  isLoadingList = false,
  readOnly = false,
  viewerNotice = null,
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
  const [storeError, setStoreError] = useState<string | null>(null);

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
            disabled={editingTarget !== null || isLoadingStores}
            errorMessage={storeError ?? undefined}
            description={isLoadingStores ? "店舗一覧を読み込み中…" : undefined}
            onValueChange={(value) => {
              setStoreError(null);
              onStoreIdChange(value ?? "");
            }}
            style={s.fieldMedium}
          />
          <TextField
            label="基準日"
            type="date"
            value={asOf}
            disabled={editingTarget !== null}
            onValueChange={onAsOfChange}
            style={s.fieldCompact}
          />
        </div>
      </section>

      <section
        {...stylex.props(s.section)}
        aria-label={readOnly ? "公費指定の一覧" : "公費指定の登録"}
      >
        <h2 {...stylex.props(s.sectionTitle)}>
          {readOnly ? "公費負担医療・労災・介護指定の一覧" : "公費負担医療・労災・介護指定の登録"}
        </h2>
        {!readOnly ? (
          <form
            {...stylex.props(s.form)}
            aria-label="公費指定の登録フォーム"
            onSubmit={(event) => {
              event.preventDefault();
              const targetStoreId = storeId.trim();
              if (targetStoreId.length === 0) {
                setStoreError("対象店舗を選択してください。");
                return;
              }
              setStoreError(null);
              if (editingTarget) {
                onUpdate?.(
                  {
                    storeId: targetStoreId,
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
              onRegister?.({
                storeId: targetStoreId,
                body: { kind, ...currentValues() },
              });
            }}
          >
            {editingTarget ? (
              <p role="status" {...stylex.props(s.metaText)}>
                改訂中: {PUBLIC_PROGRAM_KIND_LABELS[editingTarget.kind] ?? editingTarget.kind}（
                {editingTarget.number}）
              </p>
            ) : null}
            <Select
              label="制度種別"
              items={KIND_OPTIONS}
              value={kind}
              disabled={editingTarget !== null || isWorking}
              onValueChange={(value) => {
                if (value) setKind(value);
              }}
              style={s.fieldMedium}
            />
            <div {...stylex.props(s.fieldGrid)}>
              <TextField
                label="指定番号"
                value={number}
                disabled={isWorking}
                onValueChange={setNumber}
                required
                style={s.fieldMedium}
              />
              <TextField
                label="根拠機関"
                value={authority}
                disabled={isWorking}
                onValueChange={setAuthority}
                required
                style={s.fieldMedium}
              />
            </div>
            <div {...stylex.props(s.fieldGrid)}>
              <TextField
                label="適用開始日"
                type="date"
                value={validFrom}
                disabled={isWorking}
                onValueChange={setValidFrom}
                style={s.fieldCompact}
              />
              <TextField
                label="適用終了日"
                description="この日を含まない"
                type="date"
                value={validTo}
                disabled={isWorking}
                onValueChange={setValidTo}
                style={s.fieldCompact}
              />
            </div>
            <Checkbox
              label="根拠確認済み"
              checked={confirmed}
              disabled={isWorking}
              onCheckedChange={(checked) => setConfirmed(checked === true)}
            />
            <TextField
              label="根拠メモ"
              value={evidence}
              disabled={isWorking}
              onValueChange={setEvidence}
              style={s.fieldWide}
            />
            <div {...stylex.props(s.actions)}>
              <Button type="submit" disabled={isWorking}>
                {editingTarget ? "公費指定の改訂を確定する" : "公費指定を登録する"}
              </Button>
              {editingTarget ? (
                <Button variant="outlined" disabled={isWorking} onClick={cancelEditing}>
                  改訂をキャンセル
                </Button>
              ) : null}
            </div>
          </form>
        ) : null}

        {isLoadingList ? (
          <Spinner size="sm" label="公費指定を読み込み中…" showLabel />
        ) : storeId.trim().length === 0 ? (
          <p {...stylex.props(s.emptyText)}>対象店舗を選択すると公費指定の履歴が表示されます。</p>
        ) : (
          groups.map((group) => (
            <div key={group.key} {...stylex.props(s.group)}>
              <h3 {...stylex.props(s.subTitle)}>{group.heading}</h3>
              <ul {...stylex.props(s.list)} aria-label="公費指定の履歴">
                {group.designations.map((designation) => (
                  <li key={designation.id} {...stylex.props(s.card)}>
                    <div {...stylex.props(s.cardHeader)}>
                      <span>
                        指定番号: {designation.number} 根拠機関: {designation.authority}
                      </span>
                      <Badge tone={designation.confirmed ? "success" : "neutral"}>
                        確認状態: {designation.confirmed ? "確認済み" : "未確認"}
                      </Badge>
                    </div>
                    <p {...stylex.props(s.metaText)}>
                      適用期間: {designation.valid_from} 〜 {designation.valid_to ?? "終了日なし"}
                    </p>
                    {!readOnly ? (
                      <div {...stylex.props(s.actions)}>
                        <Button
                          size="sm"
                          variant="outlined"
                          disabled={isWorking}
                          onClick={() => startEditing(designation)}
                        >
                          この指定を改訂する
                        </Button>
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
