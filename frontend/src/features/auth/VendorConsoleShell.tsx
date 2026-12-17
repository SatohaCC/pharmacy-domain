"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import type { ManagementShellBadge } from "@/shared/components/management-shell/ManagementShell";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { subscribeAuthFailure } from "./api";
import { formatAuthRoleLabel } from "./formatAuthRoleLabel";
import { type AuthUser, authRoleSchema } from "./schemas";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "./useAuth";
import { VendorConsoleContext } from "./VendorConsoleContext";
import { VendorConsoleHeader } from "./VendorConsoleHeader";
import { vendorConsoleShellStyles as s } from "./VendorConsoleShell.styles";
import { VendorConsoleSidebar } from "./VendorConsoleSidebar";

export interface VendorConsoleShellProps {
  children: ReactNode;
}

/**
 * ベンダーログイン後ルート共通の永続レイアウトシェル。
 * 認証ガードとログアウト制御を一元化し、常駐ヘッダー（VendorConsoleHeader）をルート遷移間で再マウント・再レンダリングさせない。
 */
export function VendorConsoleShell({ children }: VendorConsoleShellProps) {
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const [collapsed, setCollapsed] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [logoutFallbackUser, setLogoutFallbackUser] = useState<AuthUser | null>(null);
  const currentUserQuery = useCurrentAuthUser({ enabled: !isLoggingOut && !sessionExpired });
  const navId = useId();

  const isLoggingOutRef = useRef(false);

  const logoutMutation = useAuthLogout(
    () => {
      router.replace("/vendor/login");
    },
    () => {
      isLoggingOutRef.current = false;
      setIsLoggingOut(false);
      setLogoutFallbackUser(null);
    },
  );

  const user = currentUserQuery.data;
  const displayUser = user ?? (isLoggingOut ? logoutFallbackUser : null);

  const currentUserRef = useRef<AuthUser | null>(user);
  currentUserRef.current = user;

  isLoggingOutRef.current = isLoggingOut || logoutMutation.isPending;

  const sessionExpiredTriggeredRef = useRef(false);

  const logoutMutateRef = useRef(logoutMutation.mutate);
  logoutMutateRef.current = logoutMutation.mutate;

  const logoutResetRef = useRef(logoutMutation.reset);
  logoutResetRef.current = logoutMutation.reset;

  const handleLogout = useCallback(() => {
    if (currentUserRef.current) {
      setLogoutFallbackUser(currentUserRef.current);
    }
    isLoggingOutRef.current = true;
    setIsLoggingOut(true);
    logoutMutateRef.current();
  }, []);

  const handleToggleSidebar = useCallback(() => {
    setCollapsed((prev) => !prev);
  }, []);

  const handleDismissLogoutError = useCallback(() => {
    logoutResetRef.current();
  }, []);

  const handleSessionExpired = useCallback(() => {
    if (isLoggingOutRef.current || sessionExpiredTriggeredRef.current) {
      return;
    }
    sessionExpiredTriggeredRef.current = true;
    setSessionExpired(true);
    clearAuthCache();
    router.replace("/vendor/login");
  }, [clearAuthCache, router]);

  useEffect(() => {
    return subscribeAuthFailure(() => {
      if (!isLoggingOutRef.current) {
        handleSessionExpired();
      }
    });
  }, [handleSessionExpired]);

  const hasAuthError = currentUserQuery.isAuthError;
  const isNonVendorUser = Boolean(user && user.affiliation_type !== "vendor");
  const requiresPasswordChange = Boolean(
    user && user.affiliation_type === "vendor" && user.must_change_password,
  );
  const unauthenticated = !currentUserQuery.isLoading && !currentUserQuery.error && !user;

  useEffect(() => {
    if (user && user.affiliation_type === "vendor" && !user.must_change_password) {
      sessionExpiredTriggeredRef.current = false;
    }
    // ログアウト実行中・セッション失効処理中の間は、認証キャッシュ削除による /vendor/login 再リダイレクト競合を防ぐ。
    if (
      isLoggingOut ||
      logoutMutation.isPending ||
      sessionExpired ||
      sessionExpiredTriggeredRef.current
    ) {
      return;
    }
    if (hasAuthError) {
      handleSessionExpired();
      return;
    }
    if (isNonVendorUser || unauthenticated) {
      router.replace("/vendor/login");
      return;
    }
    if (requiresPasswordChange) {
      const currentPath =
        typeof window !== "undefined" &&
        (window.location.pathname === "/vendor" ||
          window.location.pathname.startsWith("/vendor/")) &&
        window.location.pathname !== "/vendor/login"
          ? `${window.location.pathname}${window.location.search}`
          : "/vendor/corporations";
      router.replace(`/change-password?next=${encodeURIComponent(currentPath)}`);
    }
  }, [
    handleSessionExpired,
    hasAuthError,
    isLoggingOut,
    isNonVendorUser,
    logoutMutation.isPending,
    requiresPasswordChange,
    router,
    sessionExpired,
    unauthenticated,
    user,
  ]);

  const roleKey = displayUser ? displayUser.roles.join(",") : "";
  const roleBadges = useMemo<readonly ManagementShellBadge[]>(() => {
    if (!roleKey) return [];
    return roleKey
      .split(",")
      .filter((item) => item.length > 0)
      .map((rawRole) => {
        const parsed = authRoleSchema.safeParse(rawRole);
        const label = parsed.success ? formatAuthRoleLabel(parsed.data) : rawRole;
        return {
          label,
          tone: rawRole === "vendor_admin" ? ("success" as const) : ("neutral" as const),
        };
      });
  }, [roleKey]);

  const contextValue = useMemo(
    () =>
      displayUser
        ? {
            currentUser: displayUser,
            isLoggingOut,
            onLogout: handleLogout,
            handleSessionExpired,
          }
        : null,
    [displayUser, handleLogout, handleSessionExpired, isLoggingOut],
  );

  const isGuardedState =
    !isLoggingOut &&
    (sessionExpired ||
      currentUserQuery.isLoading ||
      hasAuthError ||
      isNonVendorUser ||
      unauthenticated ||
      requiresPasswordChange);

  if (isGuardedState) {
    return (
      <main id="main-content" tabIndex={-1} {...stylex.props(s.guardMain)}>
        <div {...stylex.props(s.guardInner)}>
          <Spinner size="lg" label="認証状態を確認中…" showLabel />
        </div>
      </main>
    );
  }

  if (!displayUser || !contextValue) {
    return (
      <main id="main-content" tabIndex={-1} {...stylex.props(s.guardMain)}>
        <div {...stylex.props(s.guardInner)}>
          <Alert
            tone="error"
            action={<Button onClick={() => void currentUserQuery.refetch()}>再試行</Button>}
          >
            {currentUserQuery.errorMessage ?? "認証情報を取得できませんでした。"}
          </Alert>
        </div>
      </main>
    );
  }

  const userSubLabel = displayUser.email ?? displayUser.login_id ?? displayUser.id;

  return (
    <VendorConsoleContext.Provider value={contextValue}>
      <div data-vendor-console="" {...stylex.props(s.shell)}>
        <VendorConsoleHeader
          userDisplayName={displayUser.display_name}
          userSubLabel={userSubLabel}
          roleBadges={roleBadges}
          isLoggingOut={isLoggingOut}
          logoutErrorMessage={logoutMutation.errorMessage}
          onDismissLogoutError={handleDismissLogoutError}
          onLogout={handleLogout}
          sidebarCollapsed={collapsed}
          navId={navId}
          onToggleSidebar={handleToggleSidebar}
        />
        <div {...stylex.props(s.body)}>
          <VendorConsoleSidebar collapsed={collapsed} navId={navId} />
          <main id="main-content" tabIndex={-1} {...stylex.props(s.mainArea)}>
            {children}
          </main>
        </div>
      </div>
    </VendorConsoleContext.Provider>
  );
}
