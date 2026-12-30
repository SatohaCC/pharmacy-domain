"use client";

import * as stylex from "@stylexjs/stylex";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { isAuthenticationError, subscribeAuthFailure } from "@/features/auth/api";
import type { AuthUser } from "@/features/auth/schemas";
import { type TenantAdminTier, TenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { fetchMyAccess } from "@/features/staff/api";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { fetchTenantStoresLanding, type TenantStoresLanding } from "./api";
import { TenantConsoleHeader } from "./TenantConsoleHeader";
import { tenantConsoleShellStyles as s } from "./TenantConsoleShell.styles";
import { TenantConsoleSidebar } from "./TenantConsoleSidebar";
import { resolveTenantShellMode } from "./tenantNav";

export interface TenantConsoleShellProps {
  children: ReactNode;
}

interface TenantConsoleChromeProps {
  adminTier: TenantAdminTier;
  canOpenTraining: boolean;
  hasAccessibleStores: boolean;
  userDisplayName: string;
  userSubLabel: string;
  isLoggingOut: boolean;
  logoutErrorMessage: string | null;
  onDismissLogoutError: () => void;
  onLogout: () => void;
  sidebarCollapsed: boolean;
  navId: string;
  onToggleSidebar: () => void;
  children: ReactNode;
}

/**
 * usePathname() をこのコンポーネントに隔離し、ルート遷移で算出されるプリミティブ mode のみを
 * memo 化された TenantConsoleHeader に渡すことで、同一モード遷移時の再レンダリングを防ぐ。
 */
function TenantConsoleChrome({
  adminTier,
  canOpenTraining,
  hasAccessibleStores,
  userDisplayName,
  userSubLabel,
  isLoggingOut,
  logoutErrorMessage,
  onDismissLogoutError,
  onLogout,
  sidebarCollapsed,
  navId,
  onToggleSidebar,
  children,
}: TenantConsoleChromeProps) {
  const pathname = usePathname();
  const mode = resolveTenantShellMode(pathname, adminTier);

  return (
    <div data-tenant-console="" {...stylex.props(s.shell)}>
      <TenantConsoleHeader
        mode={mode}
        adminTier={adminTier}
        canOpenTraining={canOpenTraining}
        hasAccessibleStores={hasAccessibleStores}
        userDisplayName={userDisplayName}
        userSubLabel={userSubLabel}
        isLoggingOut={isLoggingOut}
        logoutErrorMessage={logoutErrorMessage}
        onDismissLogoutError={onDismissLogoutError}
        onLogout={onLogout}
        sidebarCollapsed={sidebarCollapsed}
        navId={navId}
        onToggleSidebar={onToggleSidebar}
      />
      <div {...stylex.props(s.body)}>
        {mode === "management" ? (
          <TenantConsoleSidebar adminTier={adminTier} collapsed={sidebarCollapsed} navId={navId} />
        ) : null}
        <main id="main-content" tabIndex={-1} {...stylex.props(s.mainArea)}>
          {children}
        </main>
      </div>
    </div>
  );
}

function getCurrentTenantPath(): string {
  if (typeof window === "undefined") {
    return "/tenant";
  }
  const { pathname, search } = window.location;
  if (pathname === "/tenant" || pathname.startsWith("/tenant/")) {
    return `${pathname}${search}`;
  }
  return "/tenant";
}

/**
 * テナントログイン後ルート共通の永続レイアウトシェル。
 * 認証ガード・権限区分取得・セッション失効・ログアウトを一元化し、常駐ヘッダーの再レンダリングを防ぐ。
 */
export function TenantConsoleShell({ children }: TenantConsoleShellProps) {
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const [collapsed, setCollapsed] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [logoutFallbackUser, setLogoutFallbackUser] = useState<AuthUser | null>(null);
  const [logoutFallbackLanding, setLogoutFallbackLanding] = useState<TenantStoresLanding | null>(
    null,
  );
  const navId = useId();

  const currentUserQuery = useCurrentAuthUser({ enabled: !isLoggingOut && !sessionExpired });
  const user = currentUserQuery.data;
  const canFetchLanding = Boolean(
    !isLoggingOut &&
      !sessionExpired &&
      user &&
      user.affiliation_type === "tenant" &&
      user.tenant_id &&
      !user.must_change_password,
  );

  const landingQuery = useAppQuery({
    queryKey: ["tenant", "stores", "landing", user?.id ?? ""],
    queryFn: ({ signal }) => fetchTenantStoresLanding(signal),
    enabled: canFetchLanding,
    retry: false,
  });

  // 店舗業務ホームの研修カードと同じ照会で、常駐ヘッダーの研修導線を出し分ける。
  // 一覧系パスに店舗文脈がないため `isFullAccess` は見ず、`staff_id` の有無と取得成否のみで判定する。
  // 未連携・取得失敗・読込中は非表示（fail-closed）にする。
  const staffAccessQuery = useAppQuery({
    queryKey: ["auth", "access", "me", user?.id ?? ""],
    queryFn: ({ signal }) => fetchMyAccess(signal),
    enabled: canFetchLanding,
    retry: false,
  });
  const canOpenTraining = !staffAccessQuery.error && Boolean(staffAccessQuery.data?.staff_id);

  const isLoggingOutRef = useRef(false);
  const sessionExpiredTriggeredRef = useRef(false);
  const currentUserRef = useRef<AuthUser | null>(user);
  currentUserRef.current = user;
  const currentLandingRef = useRef<TenantStoresLanding | undefined>(landingQuery.data);
  currentLandingRef.current = landingQuery.data;

  const logoutMutation = useAuthLogout(
    () => {
      router.replace("/login");
    },
    () => {
      isLoggingOutRef.current = false;
      setIsLoggingOut(false);
      setLogoutFallbackUser(null);
      setLogoutFallbackLanding(null);
    },
  );

  isLoggingOutRef.current = isLoggingOut || logoutMutation.isPending;

  const logoutMutateRef = useRef(logoutMutation.mutate);
  logoutMutateRef.current = logoutMutation.mutate;
  const logoutResetRef = useRef(logoutMutation.reset);
  logoutResetRef.current = logoutMutation.reset;

  const handleLogout = useCallback(() => {
    if (isLoggingOutRef.current) {
      return;
    }
    if (currentUserRef.current) {
      setLogoutFallbackUser(currentUserRef.current);
    }
    if (currentLandingRef.current) {
      setLogoutFallbackLanding(currentLandingRef.current);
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
    router.replace(`/login?next=${encodeURIComponent(getCurrentTenantPath())}`);
  }, [clearAuthCache, router]);

  useEffect(() => {
    return subscribeAuthFailure(() => {
      if (!isLoggingOutRef.current) {
        handleSessionExpired();
      }
    });
  }, [handleSessionExpired]);

  const hasAuthError = currentUserQuery.isAuthError || isAuthenticationError(landingQuery.error);
  const isNonTenantUser = Boolean(user && user.affiliation_type !== "tenant");
  const requiresPasswordChange = Boolean(
    user && user.affiliation_type === "tenant" && user.must_change_password,
  );
  const unauthenticated = !currentUserQuery.isLoading && !currentUserQuery.error && !user;

  useEffect(() => {
    if (user && user.affiliation_type === "tenant" && !user.must_change_password) {
      sessionExpiredTriggeredRef.current = false;
    }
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
    if (isNonTenantUser || unauthenticated) {
      router.replace(`/login?next=${encodeURIComponent(getCurrentTenantPath())}`);
      return;
    }
    if (requiresPasswordChange) {
      router.replace(`/change-password?next=${encodeURIComponent(getCurrentTenantPath())}`);
    }
  }, [
    handleSessionExpired,
    hasAuthError,
    isLoggingOut,
    isNonTenantUser,
    logoutMutation.isPending,
    requiresPasswordChange,
    router,
    sessionExpired,
    unauthenticated,
    user,
  ]);

  const displayUser = user ?? (isLoggingOut ? logoutFallbackUser : null);
  const displayLanding = landingQuery.data ?? (isLoggingOut ? logoutFallbackLanding : undefined);
  const adminTier: TenantAdminTier = displayLanding?.admin_tier ?? "store_user";
  const hasAccessibleStores = Boolean(displayLanding && displayLanding.stores.length > 0);

  const contextValue = useMemo(
    () =>
      displayUser
        ? {
            currentUser: displayUser,
            adminTier,
            hasAccessibleStores,
            isLoggingOut,
            onLogout: handleLogout,
            handleSessionExpired,
          }
        : null,
    [adminTier, displayUser, handleLogout, handleSessionExpired, hasAccessibleStores, isLoggingOut],
  );

  const isGuardedState =
    !isLoggingOut &&
    (sessionExpired ||
      currentUserQuery.isLoading ||
      currentUserQuery.isFetching ||
      hasAuthError ||
      isNonTenantUser ||
      unauthenticated ||
      requiresPasswordChange ||
      (canFetchLanding && landingQuery.isLoading));

  if (isGuardedState) {
    return (
      <main id="main-content" tabIndex={-1} {...stylex.props(s.guardMain)}>
        <div {...stylex.props(s.guardInner)}>
          <Spinner size="lg" label="認証状態を確認中…" showLabel />
        </div>
      </main>
    );
  }

  if (!displayUser || !contextValue || (!displayLanding && canFetchLanding)) {
    const errorMessage =
      currentUserQuery.errorMessage ??
      landingQuery.errorMessage ??
      "認証情報を取得できませんでした。";
    const handleRetry = () => {
      if (currentUserQuery.error) {
        void currentUserQuery.refetch();
      } else {
        void landingQuery.refetch();
      }
    };
    return (
      <main id="main-content" tabIndex={-1} {...stylex.props(s.guardMain)}>
        <div {...stylex.props(s.guardInner)}>
          <Alert tone="error" action={<Button onClick={handleRetry}>再試行</Button>}>
            {errorMessage}
          </Alert>
        </div>
      </main>
    );
  }

  const userSubLabel = displayUser.login_id ?? displayUser.email ?? displayUser.id;

  return (
    <TenantConsoleContext.Provider value={contextValue}>
      <TenantConsoleChrome
        adminTier={adminTier}
        canOpenTraining={canOpenTraining}
        hasAccessibleStores={hasAccessibleStores}
        userDisplayName={displayUser.display_name}
        userSubLabel={userSubLabel}
        isLoggingOut={isLoggingOut}
        logoutErrorMessage={logoutMutation.errorMessage}
        onDismissLogoutError={handleDismissLogoutError}
        onLogout={handleLogout}
        sidebarCollapsed={collapsed}
        navId={navId}
        onToggleSidebar={handleToggleSidebar}
      >
        {children}
      </TenantConsoleChrome>
    </TenantConsoleContext.Provider>
  );
}
