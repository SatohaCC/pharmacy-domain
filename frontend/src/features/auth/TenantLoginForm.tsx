"use client";

import * as stylex from "@stylexjs/stylex";
import { useState } from "react";
import { FormErrorAlert } from "@/features/form-error/FormErrorAlert";
import type { ApiUserFacingError } from "@/shared/lib/api/apiClient";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Button } from "@/shared/ui/button/Button";
import { TextField } from "@/shared/ui/text-field/TextField";
import { loginFormStyles as s } from "./LoginForm.styles";

export interface TenantLoginFormProps {
  isSubmitting: boolean;
  errorMessage: string | null;
  userFacingError: ApiUserFacingError | null;
  onSubmit: (values: { tenant_id: string; login_id: string; password: string }) => void;
  onNavigateHome?: () => void;
}

/** 法人ユーザー専用のログインフォーム（法人ID・ユーザーID・パスワード）。 */
export function TenantLoginForm({
  isSubmitting,
  errorMessage,
  userFacingError,
  onSubmit,
  onNavigateHome,
}: TenantLoginFormProps) {
  const [tenantId, setTenantId] = useState("");
  const [loginId, setLoginId] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [tenantIdError, setTenantIdError] = useState<string | undefined>(undefined);
  const [loginIdError, setLoginIdError] = useState<string | undefined>(undefined);
  const [passwordError, setPasswordError] = useState<string | undefined>(undefined);

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedTenantId = tenantId.trim();
    const trimmedLoginId = loginId.trim();
    const nextTenantIdError = trimmedTenantId ? undefined : "法人IDを入力してください。";
    const nextLoginIdError = trimmedLoginId ? undefined : "ユーザーIDを入力してください。";
    const nextPasswordError = password ? undefined : "パスワードを入力してください。";
    setTenantIdError(nextTenantIdError);
    setLoginIdError(nextLoginIdError);
    setPasswordError(nextPasswordError);

    if (nextTenantIdError || nextLoginIdError || nextPasswordError) {
      return;
    }

    onSubmit({
      tenant_id: trimmedTenantId,
      login_id: trimmedLoginId,
      password,
    });
  }

  return (
    <div {...stylex.props(s.shell)}>
      <section aria-labelledby="tenant-login-heading" {...stylex.props(s.card)}>
        <header {...stylex.props(s.header)}>
          <h1 id="tenant-login-heading" {...stylex.props(s.title)}>
            法人ユーザーログイン
          </h1>
          <p {...stylex.props(s.subtitle)}>
            法人から発行された法人ID・ユーザーID・パスワードでログインしてください。
          </p>
        </header>

        <div {...stylex.props(s.content)}>
          {errorMessage ? (
            <FormErrorAlert
              message={errorMessage}
              fallbackTitle="ログインできませんでした"
              error={userFacingError}
              formId="tenant-login-form"
              backHref="/"
              isPending={isSubmitting}
            />
          ) : null}

          <form
            id="tenant-login-form"
            aria-label="法人ログイン"
            onSubmit={handleSubmit}
            noValidate
            {...stylex.props(s.form)}
          >
            <TextField
              style={formFieldWidths.name}
              label="法人ID"
              name="tenant_id"
              autoComplete="organization"
              value={tenantId}
              onValueChange={(value) => {
                setTenantId(value);
                if (tenantIdError) setTenantIdError(undefined);
              }}
              errorMessage={tenantIdError}
              required
              disabled={isSubmitting}
            />

            <TextField
              style={formFieldWidths.email}
              label="ユーザーID"
              name="login_id"
              autoComplete="username"
              value={loginId}
              onValueChange={(value) => {
                setLoginId(value);
                if (loginIdError) setLoginIdError(undefined);
              }}
              errorMessage={loginIdError}
              required
              disabled={isSubmitting}
            />

            <TextField
              style={formFieldWidths.name}
              label="パスワード"
              name="password"
              type={showPassword ? "text" : "password"}
              autoComplete="current-password"
              value={password}
              onValueChange={(value) => {
                setPassword(value);
                if (passwordError) setPasswordError(undefined);
              }}
              errorMessage={passwordError}
              required
              disabled={isSubmitting}
              trailing={
                <Button
                  variant="text"
                  size="sm"
                  onClick={() => setShowPassword((prev) => !prev)}
                  aria-label={showPassword ? "パスワードを隠す" : "パスワードを表示"}
                  disabled={isSubmitting}
                >
                  {showPassword ? "隠す" : "表示"}
                </Button>
              }
            />

            <div {...stylex.props(s.actions)}>
              <Button type="submit" variant="filled" disabled={isSubmitting} style={s.submitButton}>
                {isSubmitting ? "ログイン中…" : "ログイン"}
              </Button>
            </div>
          </form>

          <p {...stylex.props(s.footerNote)}>
            システムベンダーの方は{" "}
            <a href="/vendor/login" {...stylex.props(s.backLink)}>
              ベンダーログイン
            </a>{" "}
            をご利用ください。{" "}
            {onNavigateHome ? (
              <Button variant="text" size="sm" onClick={onNavigateHome}>
                トップページへ戻る
              </Button>
            ) : (
              <a href="/" {...stylex.props(s.backLink)}>
                トップページへ戻る
              </a>
            )}
          </p>
        </div>
      </section>
    </div>
  );
}
