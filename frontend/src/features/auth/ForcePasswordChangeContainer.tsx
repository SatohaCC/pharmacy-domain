"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError } from "@/shared/lib/api/apiClient";
import { Alert } from "@/shared/ui/alert/Alert";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { ForcePasswordChangeForm } from "./ForcePasswordChangeForm";
import { loginFormStyles } from "./LoginForm.styles";
import type { AffiliationType } from "./schemas";
import { useAuthLogout, useChangePassword, useClearAuthCache, useCurrentAuthUser } from "./useAuth";

/** 所属種別に応じて安全な遷移先相対パスを解決する（オープンリダイレクト防止）。 */
export function resolveSafePostPasswordChangeRedirect(
  nextParam: string | null,
  affiliationType: AffiliationType,
): string {
  const defaultPath = affiliationType === "vendor" ? "/vendor/corporations" : "/tenant";
  if (!nextParam) return defaultPath;
  const allowedPrefix = affiliationType === "vendor" ? "/vendor" : "/tenant";
  if (nextParam !== allowedPrefix && !nextParam.startsWith(`${allowedPrefix}/`)) {
    return defaultPath;
  }
  if (nextParam.startsWith("//") || nextParam.includes("\\") || nextParam.includes("..")) {
    return defaultPath;
  }
  for (let i = 0; i < nextParam.length; i += 1) {
    const code = nextParam.charCodeAt(i);
    if (code < 0x20 || code === 0x7f) {
      return defaultPath;
    }
  }
  return nextParam;
}

/** 初回パスワード変更画面のコンテナ。未認証時は /login、変更不要時は遷移先へ戻す。 */
export function ForcePasswordChangeContainer() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const clearAuthCache = useClearAuthCache();
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  const session = useCurrentAuthUser({
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const user = session.data;
  const targetPath = user
    ? resolveSafePostPasswordChangeRedirect(searchParams.get("next"), user.affiliation_type)
    : "/tenant";

  const changePasswordMutation = useChangePassword((updatedSession) => {
    const destination = resolveSafePostPasswordChangeRedirect(
      searchParams.get("next"),
      updatedSession.user.affiliation_type,
    );
    router.replace(destination);
  });

  const logout = useAuthLogout(() => {
    router.replace(user?.affiliation_type === "vendor" ? "/vendor/login" : "/login");
  });

  const requiresLogin =
    session.isAuthError || (!session.isLoading && !session.isFetching && !session.error && !user);
  const alreadyChanged = Boolean(user && !user.must_change_password);

  useEffect(() => {
    if (logout.isPending || isLoggingOut || changePasswordMutation.data) {
      return;
    }
    if (session.isAuthError) {
      clearAuthCache();
      router.replace("/login");
      return;
    }
    if (requiresLogin) {
      router.replace("/login");
      return;
    }
    if (alreadyChanged) {
      router.replace(targetPath);
    }
  }, [
    alreadyChanged,
    changePasswordMutation.data,
    clearAuthCache,
    isLoggingOut,
    logout.isPending,
    requiresLogin,
    router,
    session.isAuthError,
    targetPath,
  ]);

  if (session.isLoading || requiresLogin || alreadyChanged) {
    return (
      <div {...stylex.props(loginFormStyles.shell)}>
        <Spinner
          size="lg"
          label={alreadyChanged ? "業務画面に移動中…" : "認証状態を確認中…"}
          showLabel
        />
      </div>
    );
  }

  if (!user) {
    return (
      <div {...stylex.props(loginFormStyles.shell)}>
        <Alert tone="error">{session.errorMessage ?? "認証情報を取得できませんでした。"}</Alert>
      </div>
    );
  }

  const userFacingError =
    changePasswordMutation.error instanceof ApiError
      ? changePasswordMutation.error.userFacing
      : null;

  return (
    <ForcePasswordChangeForm
      displayName={user.display_name}
      isSubmitting={changePasswordMutation.isPending}
      isLoggingOut={logout.isPending}
      errorMessage={changePasswordMutation.errorMessage}
      userFacingError={userFacingError}
      onSubmit={(values) => changePasswordMutation.mutate(values)}
      onLogout={() => {
        setIsLoggingOut(true);
        logout.mutate(undefined, { onError: () => setIsLoggingOut(false) });
      }}
    />
  );
}
