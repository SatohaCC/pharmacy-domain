"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { isAuthenticationError } from "./api";
import { useClearAuthCache, useCurrentAuthUser } from "./useAuth";

export type RequiredAuthScope = "tenant" | "vendor";

/**
 * 業務画面コンテナ共通の認証・スコープ・パスワード強制変更リダイレクトガード。
 * 未認証・別スコープ・パスワード強制変更対象の場合は適切な遷移先へリダイレクトし、ready=false を返す。
 */
export function useScopeAuthGuard(scope: RequiredAuthScope, extraErrors: readonly unknown[] = []) {
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const session = useCurrentAuthUser();
  const user = session.data;
  const hasAuthError =
    session.isAuthError || extraErrors.some((error) => isAuthenticationError(error));
  const wrongScope = Boolean(user && user.affiliation_type !== scope);
  const requiresPasswordChange = Boolean(
    user && user.affiliation_type === scope && user.must_change_password,
  );
  const unauthenticated = !session.isLoading && !user;
  const loginPath = scope === "vendor" ? "/vendor/login" : "/login";

  useEffect(() => {
    if (hasAuthError) {
      clearAuthCache();
      router.replace(loginPath);
      return;
    }
    if (wrongScope || unauthenticated) {
      router.replace(loginPath);
      return;
    }
    if (requiresPasswordChange) {
      router.replace("/change-password");
    }
  }, [
    clearAuthCache,
    hasAuthError,
    loginPath,
    requiresPasswordChange,
    router,
    unauthenticated,
    wrongScope,
  ]);

  const ready = Boolean(
    !session.isLoading && !hasAuthError && user && !wrongScope && !requiresPasswordChange,
  );
  return { ready, user, isLoading: session.isLoading };
}
