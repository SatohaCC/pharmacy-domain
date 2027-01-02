"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { TextField } from "@/shared/ui/text-field/TextField";
import { Textarea } from "@/shared/ui/textarea/Textarea";
import type { PatientDetailProfile, UpdatePatientProfileInput } from "../schemas";
import { patientDetailStyles as styles } from "./PatientDetailContainer.styles";

function splitList(value: string): string[] {
  return value
    .split(/[、\r\n]+/u)
    .map((item) => item.trim())
    .filter(Boolean);
}

/** 患者詳細の左カラム（患者プロフィールと編集フォーム）。 */
export function PatientProfilePanel({
  profile,
  canWrite,
  isReadOnly,
  isSaving,
  saveError,
  onSave,
  onEditStart,
}: {
  profile: PatientDetailProfile;
  canWrite: boolean;
  isReadOnly: boolean;
  isSaving: boolean;
  saveError: string | null;
  onSave: (input: UpdatePatientProfileInput, onSuccess?: () => void) => void;
  onEditStart?: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [height, setHeight] = useState(profile.height_cm ?? "");
  const [weight, setWeight] = useState(profile.weight_kg ?? "");
  const [address, setAddress] = useState(profile.address ?? "");
  const [phone, setPhone] = useState(profile.phone ?? "");
  const [allergies, setAllergies] = useState((profile.allergies ?? []).join("、"));
  const [adverseReactions, setAdverseReactions] = useState(
    (profile.adverse_reactions ?? []).join("、"),
  );
  const [precaution, setPrecaution] = useState(profile.has_ongoing_precaution ?? false);
  // 編集開始時の版番号と併用薬を固定し、再取得で新しい props が混ざらないようにする。
  const [editingVersion, setEditingVersion] = useState<number | null>(null);
  const [editingConcomitant, setEditingConcomitant] = useState<
    Array<{ brand_name: string; generic_name: string; ingredient_name: string }>
  >([]);

  function openEditor() {
    setHeight(profile.height_cm ?? "");
    setWeight(profile.weight_kg ?? "");
    setAddress(profile.address ?? "");
    setPhone(profile.phone ?? "");
    setAllergies((profile.allergies ?? []).join("、"));
    setAdverseReactions((profile.adverse_reactions ?? []).join("、"));
    setPrecaution(profile.has_ongoing_precaution ?? false);
    setEditingVersion(profile.version ?? 1);
    setEditingConcomitant(
      (profile.concomitant_medications ?? []).map((entry) => ({
        brand_name: entry.brand_name,
        generic_name: entry.generic_name,
        ingredient_name: entry.ingredient_name,
      })),
    );
    onEditStart?.();
    setEditing(true);
  }

  function handleSave() {
    // フォームは成功時のみ閉じる。失敗時は入力とエラー表示を保持する。
    onSave(
      {
        version: editingVersion ?? profile.version ?? 1,
        height_cm: height.trim() ? height.trim() : null,
        weight_kg: weight.trim() ? weight.trim() : null,
        address,
        phone,
        allergies: splitList(allergies),
        adverse_reactions: splitList(adverseReactions),
        concomitant_medications: editingConcomitant,
        has_ongoing_precaution: precaution,
      },
      () => setEditing(false),
    );
  }

  return (
    <>
      <h2 {...stylex.props(styles.panelTitle)}>サマリー</h2>
      {isReadOnly && (
        <Alert tone="info" role="alert">
          閲覧専用店舗のため、表示のみ可能です。
        </Alert>
      )}
      <dl {...stylex.props(styles.definitionList)}>
        <div {...stylex.props(styles.definitionRow)}>
          <dt {...stylex.props(styles.term)}>アレルギー</dt>
          <dd {...stylex.props(styles.detail)}>
            {(profile.allergies ?? []).length > 0 ? (profile.allergies ?? []).join("、") : "なし"}
          </dd>
        </div>
        <div {...stylex.props(styles.definitionRow)}>
          <dt {...stylex.props(styles.term)}>副作用歴</dt>
          <dd {...stylex.props(styles.detail)}>
            {(profile.adverse_reactions ?? []).length > 0
              ? (profile.adverse_reactions ?? []).join("、")
              : "なし"}
          </dd>
        </div>
        <div {...stylex.props(styles.definitionRow)}>
          <dt {...stylex.props(styles.term)}>併用薬</dt>
          <dd {...stylex.props(styles.detail)}>
            {(profile.concomitant_medications ?? []).length > 0
              ? (profile.concomitant_medications ?? []).map((entry) => entry.brand_name).join("、")
              : "なし"}
          </dd>
        </div>
        <div {...stylex.props(styles.definitionRow)}>
          <dt {...stylex.props(styles.term)}>継続的留意点</dt>
          <dd {...stylex.props(styles.detail)}>
            {profile.has_ongoing_precaution ? "あり" : "なし"}
          </dd>
        </div>
        <div {...stylex.props(styles.definitionRow)}>
          <dt {...stylex.props(styles.term)}>最終来局日</dt>
          <dd {...stylex.props(styles.detail)}>{profile.last_visit_date ?? "未設定"}</dd>
        </div>
        <div {...stylex.props(styles.definitionRow)}>
          <dt {...stylex.props(styles.term)}>住所</dt>
          <dd {...stylex.props(styles.detail)}>{profile.address ? profile.address : "未設定"}</dd>
        </div>
        <div {...stylex.props(styles.definitionRow)}>
          <dt {...stylex.props(styles.term)}>電話番号</dt>
          <dd {...stylex.props(styles.detail)}>{profile.phone ? profile.phone : "未設定"}</dd>
        </div>
      </dl>
      {canWrite && !editing && (
        <div {...stylex.props(styles.actions)}>
          <Button variant="tonal" onClick={openEditor}>
            プロフィールを編集
          </Button>
        </div>
      )}
      {canWrite && editing && (
        <form
          {...stylex.props(styles.form)}
          onSubmit={(event) => {
            event.preventDefault();
            handleSave();
          }}
        >
          {saveError && (
            <Alert tone="error" role="alert">
              {saveError}
            </Alert>
          )}
          <TextField
            label="身長（cm）"
            value={height}
            onValueChange={setHeight}
            disabled={isSaving}
          />
          <TextField
            label="体重（kg）"
            value={weight}
            onValueChange={setWeight}
            disabled={isSaving}
          />
          <TextField label="住所" value={address} onValueChange={setAddress} disabled={isSaving} />
          <TextField label="電話番号" value={phone} onValueChange={setPhone} disabled={isSaving} />
          <Textarea
            label="アレルギー"
            value={allergies}
            onValueChange={setAllergies}
            disabled={isSaving}
          />
          <Textarea
            label="副作用歴"
            value={adverseReactions}
            onValueChange={setAdverseReactions}
            disabled={isSaving}
          />
          <label>
            <input
              type="checkbox"
              checked={precaution}
              onChange={(event) => setPrecaution(event.target.checked)}
              disabled={isSaving}
            />{" "}
            継続的留意点あり
          </label>
          <div {...stylex.props(styles.actions)}>
            <Button type="submit" disabled={isSaving}>
              プロフィールを保存
            </Button>
            <Button variant="text" onClick={() => setEditing(false)} disabled={isSaving}>
              キャンセル
            </Button>
          </div>
        </form>
      )}
    </>
  );
}
