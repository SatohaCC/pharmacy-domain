"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { FormErrorAlert } from "@/features/form-error/FormErrorAlert";
import type { ApiUserFacingError } from "@/shared/lib/api/apiClient";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Button } from "@/shared/ui/button/Button";
import { TextField } from "@/shared/ui/text-field/TextField";
import { loginFormStyles as s } from "./LoginForm.styles";

export interface ForcePasswordChangeFormProps {
  displayName: string;
  isSubmitting: boolean;
  isLoggingOut: boolean;
  errorMessage: string | null;
  userFacingError: ApiUserFacingError | null;
  onSubmit: (values: { current_password: string; new_password: string }) => void;
  onLogout: () => void;
}

/** 初回ログイン時・パスワード再設定後の強制パスワード変更フォーム。 */
export function ForcePasswordChangeForm({
  displayName,
  isSubmitting,
  isLoggingOut,
  errorMessage,
  userFacingError,
  onSubmit,
  onLogout,
}: ForcePasswordChangeFormProps) {
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showPasswords, setShowPasswords] = useState(false);
  const [currentError, setCurrentError] = useState<string | undefined>(undefined);
  const [newError, setNewError] = useState<string | undefined>(undefined);
  const [confirmError, setConfirmError] = useState<string | undefined>(undefined);

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const nextCurrentError = currentPassword ? undefined : "現在のパスワードを入力してください。";
    const nextNewError = !newPassword
      ? "新しいパスワードを入力してください。"
      : newPassword === currentPassword
        ? "現在のパスワードとは異なる新しいパスワードを入力してください。"
        : undefined;
    const nextConfirmError = !confirmPassword
      ? "確認用の新しいパスワードを入力してください。"
      : confirmPassword !== newPassword
        ? "新しいパスワードと確認用パスワードが一致しません。"
        : undefined;

    setCurrentError(nextCurrentError);
    setNewError(nextNewError);
    setConfirmError(nextConfirmError);
    if (nextCurrentError || nextNewError || nextConfirmError) {
      return;
    }

    onSubmit({ current_password: currentPassword, new_password: newPassword });
  }

  const busy = isSubmitting || isLoggingOut;

  return (
    <div {...stylex.props(s.shell)}>
      <section aria-labelledby="force-pw-change-heading" {...stylex.props(s.card)}>
        <header {...stylex.props(s.header)}>
          <h1 id="force-pw-change-heading" {...stylex.props(s.title)}>
            初回パスワードの変更
          </h1>
          <p {...stylex.props(s.subtitle)}>
            {displayName}{" "}
            さんは仮パスワードでログインしています。業務を開始する前に、本人のみが知る新しいパスワードへ変更してください。
          </p>
        </header>

        <div {...stylex.props(s.content)}>
          {errorMessage ? (
            <FormErrorAlert
              message={errorMessage}
              fallbackTitle="パスワードを変更できませんでした"
              error={userFacingError}
              formId="force-password-change-form"
              backHref="/login"
              isPending={isSubmitting}
            />
          ) : null}

          <form
            id="force-password-change-form"
            aria-label="初回パスワードの変更"
            onSubmit={handleSubmit}
            noValidate
            {...stylex.props(s.form)}
          >
            <TextField
              style={formFieldWidths.name}
              label="現在のパスワード"
              name="current_password"
              type={showPasswords ? "text" : "password"}
              autoComplete="current-password"
              value={currentPassword}
              onValueChange={(value) => {
                setCurrentPassword(value);
                if (currentError) setCurrentError(undefined);
              }}
              errorMessage={currentError}
              required
              disabled={busy}
            />

            <TextField
              style={formFieldWidths.name}
              label="新しいパスワード"
              name="new_password"
              type={showPasswords ? "text" : "password"}
              autoComplete="new-password"
              maxLength={128}
              description="13文字以上128文字以下、英大文字・英小文字・数字・記号のうち3種類以上を含めてください。"
              value={newPassword}
              onValueChange={(value) => {
                setNewPassword(value);
                if (newError) setNewError(undefined);
              }}
              errorMessage={newError}
              required
              disabled={busy}
              trailing={
                <Button
                  type="button"
                  variant="text"
                  size="sm"
                  onClick={() => setShowPasswords((prev) => !prev)}
                  aria-label={showPasswords ? "パスワードを隠す" : "パスワードを表示"}
                  disabled={busy}
                >
                  {showPasswords ? "隠す" : "表示"}
                </Button>
              }
            />

            <TextField
              style={formFieldWidths.name}
              label="新しいパスワード（確認）"
              name="confirm_password"
              type={showPasswords ? "text" : "password"}
              autoComplete="new-password"
              maxLength={128}
              value={confirmPassword}
              onValueChange={(value) => {
                setConfirmPassword(value);
                if (confirmError) setConfirmError(undefined);
              }}
              errorMessage={confirmError}
              required
              disabled={busy}
            />

            <div {...stylex.props(s.actions)}>
              <Button type="submit" variant="filled" disabled={busy} style={s.submitButton}>
                {isSubmitting ? "変更中…" : "パスワードを変更して続行"}
              </Button>
            </div>
          </form>

          <p {...stylex.props(s.footerNote)}>
            別のアカウントでログインし直す場合は{" "}
            <Button type="button" variant="text" size="sm" disabled={busy} onClick={onLogout}>
              ログアウト
            </Button>{" "}
            してください。
          </p>
        </div>
      </section>
    </div>
  );
}
