"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useState } from "react";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Alert } from "../../../shared/ui/alert/Alert";
import { Button } from "../../../shared/ui/button/Button";
import { Select, type SelectOption } from "../../../shared/ui/select/Select";
import { TextField } from "../../../shared/ui/text-field/TextField";
import {
  changeStaffRelation,
  correctStaffRelation,
  endStaffRelation,
  type StaffRelation,
} from "../api";
import { userDetailStyles as s } from "./UserDetailTwoPane.styles";

type AssignmentCategory = "regular" | "support" | "intern" | "other";

const ASSIGNMENT_CATEGORY_OPTIONS: readonly SelectOption[] = [
  { value: "regular", label: "通常配属" },
  { value: "support", label: "応援" },
  { value: "intern", label: "実習・研修" },
  { value: "other", label: "その他" },
];

function isAssignmentCategory(value: string): value is AssignmentCategory {
  return value === "regular" || value === "support" || value === "intern" || value === "other";
}

function formatCategoryLabel(category: string): string {
  switch (category) {
    case "regular":
      return "通常配属";
    case "support":
      return "応援";
    case "intern":
      return "実習";
    case "other":
      return "その他";
    default:
      return category;
  }
}

export interface UserStoreAssignmentManageSectionProps {
  staffId: string;
  selectedStoreId: string;
  canEdit: boolean;
  isMutating: boolean;
  today: string;
  assignments: readonly StaffRelation[];
  availableStoreOptions: readonly SelectOption[];
  onChangedStore?: (nextStoreId: string) => void;
  runMutation: (fn: () => Promise<void>, successText: string) => Promise<void>;
}

/** 選択中店舗の店舗配属（訂正・終了・異動切替）セクション。 */
export function UserStoreAssignmentManageSection({
  staffId,
  selectedStoreId,
  canEdit,
  isMutating,
  today,
  assignments,
  availableStoreOptions,
  onChangedStore,
  runMutation,
}: UserStoreAssignmentManageSectionProps) {
  const [activeAction, setActiveAction] = useState<{
    relationId: string;
    mode: "correct" | "end" | "change";
  } | null>(null);
  const [nextStoreId, setNextStoreId] = useState(selectedStoreId);
  const [nextCategory, setNextCategory] = useState<AssignmentCategory>("regular");
  const [nextValidFrom, setNextValidFrom] = useState(today);
  const [nextValidTo, setNextValidTo] = useState("");
  const [endDate, setEndDate] = useState(today);

  const openAction = (rel: StaffRelation, mode: "correct" | "end" | "change") => {
    setActiveAction({ relationId: rel.id, mode });
    setNextStoreId(rel.store_id ?? selectedStoreId);
    setNextCategory(isAssignmentCategory(rel.category) ? rel.category : "other");
    setNextValidFrom(mode === "change" ? today : rel.valid_from);
    setNextValidTo(mode === "change" ? "" : (rel.valid_to ?? ""));
    setEndDate(today);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeAction) return;
    if (activeAction.mode === "end") {
      await runMutation(async () => {
        await endStaffRelation(staffId, activeAction.relationId, endDate);
        setActiveAction(null);
      }, "店舗配属を終了しました。");
      return;
    }
    await runMutation(
      async () => {
        const payload = {
          kind: "assignment" as const,
          store_id: activeAction.mode === "change" ? nextStoreId : selectedStoreId,
          category: nextCategory,
          valid_from: nextValidFrom,
          valid_to: nextValidTo.trim() || null,
        };
        if (activeAction.mode === "correct") {
          await correctStaffRelation(staffId, activeAction.relationId, payload);
        } else {
          await changeStaffRelation(staffId, activeAction.relationId, payload);
          onChangedStore?.(nextStoreId);
        }
        setActiveAction(null);
      },
      activeAction.mode === "correct"
        ? "店舗配属を訂正しました。"
        : "店舗配属を異動・切り替えました。",
    );
  };

  return (
    <div {...stylex.props(s.sectionCard)}>
      <h4 {...stylex.props(s.sectionHeading)}>店舗配属の履歴・異動管理</h4>
      <Alert tone="info">
        店舗配属の登録・異動だけでは店舗アクセスや業務操作権限は付与されません。権限は下の店舗権限設定で管理します。
      </Alert>

      {assignments.length === 0 ? (
        <p {...stylex.props(s.mutedText)}>この店舗への有効な配属記録はありません。</p>
      ) : (
        <table {...stylex.props(s.table)}>
          <thead>
            <tr>
              <th {...stylex.props(s.th)}>区分</th>
              <th {...stylex.props(s.th)}>有効期間</th>
              {canEdit && <th {...stylex.props(s.th)}>操作</th>}
            </tr>
          </thead>
          <tbody>
            {assignments.map((rel) => (
              <tr key={rel.id}>
                <td {...stylex.props(s.td)}>{formatCategoryLabel(rel.category)}</td>
                <td {...stylex.props(s.td)}>
                  {rel.valid_from} ～ {rel.valid_to ?? "無期限"}
                </td>
                {canEdit && (
                  <td {...stylex.props(s.td)}>
                    <div {...stylex.props(s.formRow)}>
                      <Button
                        type="button"
                        variant="outlined"
                        size="sm"
                        disabled={isMutating}
                        onClick={() => openAction(rel, "correct")}
                      >
                        配属を訂正
                      </Button>
                      <Button
                        type="button"
                        variant="outlined"
                        size="sm"
                        disabled={isMutating}
                        onClick={() => openAction(rel, "end")}
                      >
                        配属を終了
                      </Button>
                      <Button
                        type="button"
                        variant="outlined"
                        size="sm"
                        disabled={isMutating}
                        onClick={() => openAction(rel, "change")}
                      >
                        異動・切替
                      </Button>
                    </div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {canEdit && activeAction && (
        <form onSubmit={handleSubmit} {...stylex.props(s.sectionCard)}>
          <h5 {...stylex.props(s.sectionHeading)}>
            {activeAction.mode === "correct"
              ? "店舗配属の訂正"
              : activeAction.mode === "end"
                ? "店舗配属の終了"
                : "店舗配属の異動・切替"}
          </h5>
          {activeAction.mode === "end" ? (
            <TextField
              label="配属終了日"
              type="date"
              value={endDate}
              onValueChange={setEndDate}
              style={formFieldWidths.date}
              required
            />
          ) : (
            <div {...stylex.props(s.formRow)}>
              {activeAction.mode === "change" && availableStoreOptions.length > 0 && (
                <Select
                  label="異動先店舗"
                  items={availableStoreOptions}
                  value={nextStoreId}
                  onValueChange={(val) => {
                    if (typeof val === "string") setNextStoreId(val);
                  }}
                />
              )}
              <Select
                label="変更後の配属区分"
                items={ASSIGNMENT_CATEGORY_OPTIONS}
                value={nextCategory}
                onValueChange={(val) => {
                  if (typeof val === "string" && isAssignmentCategory(val)) {
                    setNextCategory(val);
                  }
                }}
              />
              <TextField
                label="変更後の配属開始日"
                type="date"
                value={nextValidFrom}
                onValueChange={setNextValidFrom}
                style={formFieldWidths.date}
                required
              />
              <TextField
                label="変更後の配属終了日（任意）"
                type="date"
                value={nextValidTo}
                onValueChange={setNextValidTo}
                style={formFieldWidths.date}
              />
            </div>
          )}
          <div {...stylex.props(s.formRow)}>
            <Button type="submit" disabled={isMutating}>
              {activeAction.mode === "correct"
                ? "配属訂正を保存"
                : activeAction.mode === "end"
                  ? "配属終了を確定"
                  : "異動・切替を保存"}
            </Button>
            <Button
              type="button"
              variant="outlined"
              disabled={isMutating}
              onClick={() => setActiveAction(null)}
            >
              キャンセル
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}
