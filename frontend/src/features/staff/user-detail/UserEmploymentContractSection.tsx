"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useState } from "react";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Button } from "../../../shared/ui/button/Button";
import { Select, type SelectOption } from "../../../shared/ui/select/Select";
import { TextField } from "../../../shared/ui/text-field/TextField";
import {
  changeStaffRelation,
  correctStaffRelation,
  endStaffRelation,
  registerStaffRelation,
  type StaffRelation,
} from "../api";
import { userDetailStyles as s } from "./UserDetailTwoPane.styles";

const EMPLOYMENT_CATEGORY_OPTIONS: readonly SelectOption[] = [
  { value: "正社員", label: "正社員" },
  { value: "パート・アルバイト", label: "パート・アルバイト" },
  { value: "派遣", label: "派遣" },
  { value: "業務委託", label: "業務委託" },
  { value: "実務実習生", label: "実務実習生" },
  { value: "その他", label: "その他（自由入力）" },
];

const STANDARD_EMPLOYMENT_CATEGORIES = new Set([
  "正社員",
  "パート・アルバイト",
  "派遣",
  "業務委託",
  "実務実習生",
]);

export interface UserEmploymentContractSectionProps {
  staffId: string;
  canEdit: boolean;
  isMutating: boolean;
  today: string;
  contracts: readonly StaffRelation[];
  onValidationError: (message: string) => void;
  runMutation: (fn: () => Promise<void>, successText: string) => Promise<void>;
}

/** 基本情報タブ内の雇用契約（所属契約）一覧・登録・訂正・終了・切替セクション。 */
export function UserEmploymentContractSection({
  staffId,
  canEdit,
  isMutating,
  today,
  contracts,
  onValidationError,
  runMutation,
}: UserEmploymentContractSectionProps) {
  const [newCategory, setNewCategory] = useState("正社員");
  const [newCustomCategory, setNewCustomCategory] = useState("");
  const [newValidFrom, setNewValidFrom] = useState(today);
  const [newValidTo, setNewValidTo] = useState("");

  const [activeAction, setActiveAction] = useState<{
    relationId: string;
    mode: "correct" | "end" | "change";
  } | null>(null);
  const [editCategory, setEditCategory] = useState("正社員");
  const [editCustomCategory, setEditCustomCategory] = useState("");
  const [editValidFrom, setEditValidFrom] = useState(today);
  const [editValidTo, setEditValidTo] = useState("");
  const [endDate, setEndDate] = useState(today);

  const openAction = (rel: StaffRelation, mode: "correct" | "end" | "change") => {
    setActiveAction({ relationId: rel.id, mode });
    if (STANDARD_EMPLOYMENT_CATEGORIES.has(rel.category)) {
      setEditCategory(rel.category);
      setEditCustomCategory("");
    } else {
      setEditCategory("その他");
      setEditCustomCategory(rel.category);
    }
    setEditValidFrom(mode === "change" ? today : rel.valid_from);
    setEditValidTo(mode === "change" ? "" : (rel.valid_to ?? ""));
    setEndDate(today);
  };

  const handleRegister = async (e: FormEvent) => {
    e.preventDefault();
    const resolvedCategory = newCategory === "その他" ? newCustomCategory.trim() : newCategory;
    if (!resolvedCategory) {
      onValidationError("雇用区分を入力してください。");
      return;
    }
    await runMutation(async () => {
      await registerStaffRelation(staffId, {
        kind: "contract",
        category: resolvedCategory,
        valid_from: newValidFrom,
        valid_to: newValidTo.trim() || null,
      });
      setNewCustomCategory("");
      setNewValidTo("");
    }, "雇用契約を登録しました。");
  };

  const handleActionSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeAction) return;
    if (activeAction.mode === "end") {
      await runMutation(async () => {
        await endStaffRelation(staffId, activeAction.relationId, endDate);
        setActiveAction(null);
      }, "雇用契約を終了しました。");
      return;
    }
    const resolvedCategory = editCategory === "その他" ? editCustomCategory.trim() : editCategory;
    if (!resolvedCategory) {
      onValidationError("雇用区分を入力してください。");
      return;
    }
    await runMutation(
      async () => {
        const payload = {
          kind: "contract" as const,
          category: resolvedCategory,
          valid_from: editValidFrom,
          valid_to: editValidTo.trim() || null,
        };
        if (activeAction.mode === "correct") {
          await correctStaffRelation(staffId, activeAction.relationId, payload);
        } else {
          await changeStaffRelation(staffId, activeAction.relationId, payload);
        }
        setActiveAction(null);
      },
      activeAction.mode === "correct" ? "雇用契約を訂正しました。" : "雇用契約を切り替えました。",
    );
  };

  return (
    <div {...stylex.props(s.sectionCard)}>
      <h4 {...stylex.props(s.sectionHeading)}>雇用契約（所属区分）</h4>
      {canEdit && (
        <form onSubmit={handleRegister} {...stylex.props(s.sectionCard)}>
          <div {...stylex.props(s.formRow)}>
            <Select
              label="雇用区分"
              items={EMPLOYMENT_CATEGORY_OPTIONS}
              value={newCategory}
              onValueChange={(val) => {
                if (typeof val === "string") setNewCategory(val);
              }}
              style={formFieldWidths.compactSelect}
            />
            {newCategory === "その他" && (
              <TextField
                label="雇用区分（自由入力）"
                value={newCustomCategory}
                onValueChange={setNewCustomCategory}
                style={formFieldWidths.referenceCode}
                required
              />
            )}
            <TextField
              label="契約開始日"
              type="date"
              value={newValidFrom}
              onValueChange={setNewValidFrom}
              style={formFieldWidths.date}
              required
            />
            <TextField
              label="契約終了日（任意）"
              type="date"
              value={newValidTo}
              onValueChange={setNewValidTo}
              style={formFieldWidths.date}
            />
          </div>
          <div>
            <Button type="submit" disabled={isMutating}>
              雇用契約を登録
            </Button>
          </div>
        </form>
      )}

      {contracts.length === 0 ? (
        <p {...stylex.props(s.mutedText)}>登録済みの雇用契約はありません。</p>
      ) : (
        <table {...stylex.props(s.table)}>
          <thead>
            <tr>
              <th {...stylex.props(s.th)}>雇用区分</th>
              <th {...stylex.props(s.th)}>有効期間</th>
              {canEdit && <th {...stylex.props(s.th)}>操作</th>}
            </tr>
          </thead>
          <tbody>
            {contracts.map((rel) => (
              <tr key={rel.id}>
                <td {...stylex.props(s.td)}>{rel.category}</td>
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
                        契約を訂正
                      </Button>
                      <Button
                        type="button"
                        variant="outlined"
                        size="sm"
                        disabled={isMutating}
                        onClick={() => openAction(rel, "end")}
                      >
                        契約を終了
                      </Button>
                      <Button
                        type="button"
                        variant="outlined"
                        size="sm"
                        disabled={isMutating}
                        onClick={() => openAction(rel, "change")}
                      >
                        契約を切替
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
        <form onSubmit={handleActionSubmit} {...stylex.props(s.sectionCard)}>
          <h5 {...stylex.props(s.sectionHeading)}>
            {activeAction.mode === "correct"
              ? "雇用契約の訂正"
              : activeAction.mode === "end"
                ? "雇用契約の終了"
                : "雇用契約の切替"}
          </h5>
          {activeAction.mode === "end" ? (
            <TextField
              label="契約終了確定日"
              type="date"
              value={endDate}
              onValueChange={setEndDate}
              style={formFieldWidths.date}
              required
            />
          ) : (
            <div {...stylex.props(s.formRow)}>
              <Select
                label="変更後の雇用区分"
                items={EMPLOYMENT_CATEGORY_OPTIONS}
                value={editCategory}
                onValueChange={(val) => {
                  if (typeof val === "string") setEditCategory(val);
                }}
                style={formFieldWidths.compactSelect}
              />
              {editCategory === "その他" && (
                <TextField
                  label="変更後の雇用区分（自由入力）"
                  value={editCustomCategory}
                  onValueChange={setEditCustomCategory}
                  style={formFieldWidths.referenceCode}
                  required
                />
              )}
              <TextField
                label="変更後の契約開始日"
                type="date"
                value={editValidFrom}
                onValueChange={setEditValidFrom}
                style={formFieldWidths.date}
                required
              />
              <TextField
                label="変更後の契約終了日（任意）"
                type="date"
                value={editValidTo}
                onValueChange={setEditValidTo}
                style={formFieldWidths.date}
              />
            </div>
          )}
          <div {...stylex.props(s.formRow)}>
            <Button type="submit" disabled={isMutating}>
              {activeAction.mode === "correct"
                ? "契約訂正を保存"
                : activeAction.mode === "end"
                  ? "契約終了を確定"
                  : "契約切替を保存"}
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
