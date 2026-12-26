"use client";

import { usePathname, useRouter } from "next/navigation";
import { useEffect } from "react";
import { useTenantConsoleContext } from "./TenantConsoleContext";
import { useClearAuthCache, useCurrentAuthUser } from "./useAuth";
import { useVendorConsoleContext } from "./VendorConsoleContext";

export type RequiredAuthScope = "tenant" | "vendor";

/**
 * 業務画面コンテナ共通の認証・スコープ・パスワード強制変更リダイレクトガード。
 * 未認証・別スコープ・パスワード強制変更対象の場合は適切な遷移先へリダイレクトし、ready=false を返す。
 * 認証以外の失敗（500・ネットワーク断等）では誤リダイレクトせず ready=false を維持する。
 */
export function useScopeAuthGuard(scope: RequiredAuthScope) {
  const router = useRouter();
  const pathname = usePathname();
  const clearAuthCache = useClearAuthCache();
  const vendorConsole = useVendorConsoleContext();
  const tenantConsole = useTenantConsoleContext();
  const usePersistentSession =
    (scope === "vendor" && vendorConsole !== null) ||
    (scope === "tenant" && tenantConsole !== null);
  const session = useCurrentAuthUser({ enabled: !usePersistentSession });
  const user = session.data;
  const hasAuthError = session.isAuthError;
  const wrongScope = Boolean(user && user.affiliation_type !== scope);
  const requiresPasswordChange = Boolean(
    user && user.affiliation_type === scope && user.must_change_password,
  );
  // 既存コンテナ群と同じく、非認証エラー（session.error）時は未認証扱いにして誤遷移させない。
  const unauthenticated = !session.isLoading && !session.error && !user;
  const loginPath = scope === "vendor" ? "/vendor/login" : "/login";
  const changePasswordPath = pathname
    ? `/change-password?next=${encodeURIComponent(pathname)}`
    : "/change-password";

  useEffect(() => {
    if (usePersistentSession) {
      return;
    }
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
      router.replace(changePasswordPath);
    }
  }, [
    changePasswordPath,
    clearAuthCache,
    hasAuthError,
    loginPath,
    requiresPasswordChange,
    router,
    unauthenticated,
    usePersistentSession,
    wrongScope,
  ]);

  if (scope === "vendor" && vendorConsole !== null) {
    return { ready: true, user: vendorConsole.currentUser, isLoading: false };
  }
  if (scope === "tenant" && tenantConsole !== null) {
    return { ready: true, user: tenantConsole.currentUser, isLoading: false };
  }

  const ready = Boolean(
    !session.isLoading && !session.error && user && !wrongScope && !requiresPasswordChange,
  );
  return { ready, user, isLoading: session.isLoading };
}
