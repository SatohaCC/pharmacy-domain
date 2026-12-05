"use client";

import * as stylex from "@stylexjs/stylex";
import { useEffect, useState } from "react";
import { FormErrorAlert } from "@/features/form-error/FormErrorAlert";
import type { ApiUserFacingError } from "@/shared/lib/api/apiClient";
import { formFieldWidths } from "@/shared/styles/formFieldWidths.styles";
import { Button } from "@/shared/ui/button/Button";
import { Checkbox } from "@/shared/ui/checkbox/Checkbox";
import { TextField } from "@/shared/ui/text-field/TextField";
import { loginFormStyles as s } from "./LoginForm.styles";

export const TENANT_CORPORATION_KEY_STORAGE_KEY = "tenant_remembered_corporation_key";
const CORPORATION_KEY_PATTERN = /^[A-Z0-9]{6}$/;

function readRememberedCorporationKey(): string {
  try {
    const raw = globalThis.localStorage?.getItem(TENANT_CORPORATION_KEY_STORAGE_KEY);
    if (!raw) return "";
    const normalized = raw.trim().toUpperCase();
    return CORPORATION_KEY_PATTERN.test(normalized) ? normalized : "";
  } catch {
    return "";
  }
}

function writeRememberedCorporationKey(normalizedKey: string | null): void {
  try {
    if (normalizedKey) {
      globalThis.localStorage?.setItem(TENANT_CORPORATION_KEY_STORAGE_KEY, normalizedKey);
    } else {
      globalThis.localStorage?.removeItem(TENANT_CORPORATION_KEY_STORAGE_KEY);
    }
  } catch {
    // プライベートブラウズ等で localStorage が利用不可の場合は無視する。
  }
}

export interface TenantLoginFormProps {
  isSubmitting: boolean;
  errorMessage: string | null;
  userFacingError: ApiUserFacingError | null;
  onSubmit: (values: { corporation_key: string; login_id: string; password: string }) => void;
  onNavigateHome?: () => void;
}

/** 法人ユーザー専用のログインフォーム（法人Key・ユーザーID・パスワード）。 */
export function TenantLoginForm({
  isSubmitting,
  errorMessage,
  userFacingError,
  onSubmit,
  onNavigateHome,
}: TenantLoginFormProps) {
  const [corporationKey, setCorporationKey] = useState("");
  const [rememberCorporationKey, setRememberCorporationKey] = useState(false);

  useEffect(() => {
    const saved = readRememberedCorporationKey();
    if (saved) {
      setCorporationKey(saved);
      setRememberCorporationKey(true);
    }
  }, []);
  const [loginId, setLoginId] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [corporationKeyError, setCorporationKeyError] = useState<string | undefined>(undefined);
  const [loginIdError, setLoginIdError] = useState<string | undefined>(undefined);
  const [passwordError, setPasswordError] = useState<string | undefined>(undefined);

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const normalizedKey = corporationKey.trim().toUpperCase();
    const trimmedLoginId = loginId.trim();
    const nextKeyError = !normalizedKey
      ? "法人Keyを入力してください。"
      : CORPORATION_KEY_PATTERN.test(normalizedKey)
        ? undefined
        : "法人Keyは半角英数字6文字で入力してください。";
    const nextLoginIdError = trimmedLoginId ? undefined : "ユーザーIDを入力してください。";
    const nextPasswordError = password ? undefined : "パスワードを入力してください。";
    setCorporationKeyError(nextKeyError);
    setLoginIdError(nextLoginIdError);
    setPasswordError(nextPasswordError);

    if (nextKeyError || nextLoginIdError || nextPasswordError) {
      return;
    }

    writeRememberedCorporationKey(rememberCorporationKey ? normalizedKey : null);
    onSubmit({
      corporation_key: normalizedKey,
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
            法人から発行された法人Key（6文字）・ユーザーID・パスワードでログインしてください。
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
              style={formFieldWidths.referenceCode}
              label="法人Key"
              name="corporation_key"
              autoComplete="organization"
              autoCorrect="off"
              autoCapitalize="characters"
              spellCheck={false}
              maxLength={6}
              placeholder="A7K3P9"
              value={corporationKey}
              onValueChange={(value) => {
                setCorporationKey(value.toUpperCase());
                if (corporationKeyError) setCorporationKeyError(undefined);
              }}
              errorMessage={corporationKeyError}
              required
              disabled={isSubmitting}
            />

            <Checkbox
              label="この端末に法人Keyを記憶する"
              checked={rememberCorporationKey}
              onCheckedChange={(checked) => {
                const next = checked === true;
                setRememberCorporationKey(next);
                if (!next) {
                  writeRememberedCorporationKey(null);
                }
              }}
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
