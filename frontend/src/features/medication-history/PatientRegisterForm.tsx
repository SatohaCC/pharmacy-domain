"use client";

import * as stylex from "@stylexjs/stylex";
import { type FormEvent, useState } from "react";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Select } from "@/shared/ui/select/Select";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { TextField } from "@/shared/ui/text-field/TextField";
import { Textarea } from "@/shared/ui/textarea/Textarea";
import { patientRegisterFormStyles as styles } from "./PatientRegisterForm.styles";
import type { PatientSex } from "./schemas";

export interface PatientRegistrationInput {
  full_name: string;
  full_name_kana: string;
  birth_date: string | null;
  sex: PatientSex;
  allergies: string[];
}

export interface PatientRegisterFormProps {
  canRegister: boolean;
  isSubmitting: boolean;
  errorMessage: string | null;
  now?: Date;
  onSubmit: (data: PatientRegistrationInput) => void;
  onBack: () => void;
}

const SEX_OPTIONS = [
  { value: "unknown", label: "未設定" },
  { value: "male", label: "男性" },
  { value: "female", label: "女性" },
] as const satisfies readonly { value: PatientSex; label: string }[];

/** 患者基本情報を入力し、検証済みの登録項目を呼び出し元に渡す。 */
export function PatientRegisterForm({
  canRegister,
  isSubmitting,
  errorMessage,
  now,
  onSubmit,
  onBack,
}: PatientRegisterFormProps) {
  const [fullName, setFullName] = useState("");
  const [fullNameKana, setFullNameKana] = useState("");
  const [birthDate, setBirthDate] = useState("");
  const [sex, setSex] = useState<PatientSex>("unknown");
  const [allergies, setAllergies] = useState("");
  const [submitted, setSubmitted] = useState(false);

  const fullNameError = fullName.trim() ? undefined : "氏名を入力してください。";
  const fullNameKanaError = fullNameKana.trim() ? undefined : "フリガナを入力してください。";
  const birthDateError =
    birthDate &&
    (!/^\d{4}-\d{2}-\d{2}$/.test(birthDate) || birthDate > formatBusinessDateInTokyo(now))
      ? "生年月日は今日以前の日付を入力してください。"
      : undefined;

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canRegister || isSubmitting) return;
    setSubmitted(true);
    if (fullNameError || fullNameKanaError || birthDateError) return;

    onSubmit({
      full_name: fullName.trim(),
      full_name_kana: fullNameKana.trim(),
      birth_date: birthDate || null,
      sex,
      allergies: allergies
        .split(/[、\r\n]+/u)
        .map((value) => value.trim())
        .filter(Boolean),
    });
  }

  return (
    <section {...stylex.props(styles.section)} aria-label="患者登録">
      {canRegister ? (
        <form
          {...stylex.props(styles.form)}
          aria-label="患者登録"
          noValidate
          onSubmit={handleSubmit}
        >
          {errorMessage && (
            <Alert tone="error" role="alert">
              {errorMessage}
            </Alert>
          )}
          <TextField
            label="氏名"
            value={fullName}
            onValueChange={setFullName}
            required
            disabled={isSubmitting}
            errorMessage={submitted ? fullNameError : undefined}
          />
          <TextField
            label="フリガナ"
            value={fullNameKana}
            onValueChange={setFullNameKana}
            required
            disabled={isSubmitting}
            errorMessage={submitted ? fullNameKanaError : undefined}
          />
          <div {...stylex.props(styles.fields)}>
            <TextField
              label="生年月日"
              type="date"
              value={birthDate}
              onValueChange={setBirthDate}
              disabled={isSubmitting}
              errorMessage={submitted ? birthDateError : undefined}
              style={styles.shortField}
            />
            <Select
              label="性別"
              items={SEX_OPTIONS}
              value={sex}
              onValueChange={(value) => {
                const option = SEX_OPTIONS.find((candidate) => candidate.value === value);
                if (option) setSex(option.value);
              }}
              disabled={isSubmitting}
              style={styles.shortField}
            />
          </div>
          <Textarea
            label="アレルギー"
            description="複数ある場合は読点または改行で区切ってください。"
            value={allergies}
            onValueChange={setAllergies}
            disabled={isSubmitting}
          />
          <div {...stylex.props(styles.actions)}>
            <Button type="submit" disabled={isSubmitting}>
              登録する
            </Button>
            {isSubmitting && <Spinner size="sm" label="登録中…" showLabel />}
          </div>
        </form>
      ) : (
        <Alert tone="info" role="alert">
          患者を登録する権限がありません。
        </Alert>
      )}
      <Button variant="text" style={styles.back} onClick={onBack}>
        患者一覧へ戻る
      </Button>
    </section>
  );
}
