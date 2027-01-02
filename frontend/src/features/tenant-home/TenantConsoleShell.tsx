"use client";

import * as stylex from "@stylexjs/stylex";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { isAuthenticationError, subscribeAuthFailure } from "@/features/auth/api";
import type { AuthUser } from "@/features/auth/schemas";
import { type TenantAdminTier, TenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { fetchMyAccess } from "@/features/staff/api";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import {
  type AccessibleStore,
  fetchTenantStoresLanding,
  TENANT_LANDING_STALE_TIME,
  type TenantStoresLanding,
} from "./api";
import { TenantConsoleHeader } from "./TenantConsoleHeader";
import { tenantConsoleShellStyles as s } from "./TenantConsoleShell.styles";
import { TenantConsoleSidebar } from "./TenantConsoleSidebar";
import { resolveTenantShellMode } from "./tenantNav";

export interface TenantConsoleShellProps {
  children: ReactNode;
}

interface TenantConsoleChromeProps {
  adminTier: TenantAdminTier;
  accessibleStores: readonly AccessibleStore[];
  activeStoreId: string | null;
  pathname: string;
  userDisplayName: string;
  onLogout: () => void;
  isLoggingOut: boolean;
  children: ReactNode;
}

/**
 * ルート情報をこのコンポーネントに隔離し、表示内容が変わらない限りヘッダーを再描画しない。
 */
function TenantConsoleChrome({
  adminTier,
  accessibleStores,
  activeStoreId,
  pathname,
  userDisplayName,
  onLogout,
  isLoggingOut,
  children,
}: TenantConsoleChromeProps) {
  const mode = resolveTenantShellMode(pathname, adminTier);
  const currentStore = accessibleStores.find((store) => store.id === activeStoreId);
  const currentStoreName = currentStore?.name ?? null;
  const patientHref = currentStore?.permissions.includes("medication_history_read")
    ? `/tenant/patients?storeId=${encodeURIComponent(currentStore.id)}`
    : null;

  return (
    <div data-tenant-console="" {...stylex.props(s.shell)}>
      <TenantConsoleHeader
        homeHref="/tenant"
        patientHref={patientHref}
        userDisplayName={userDisplayName}
        currentStoreName={currentStoreName}
        onLogout={onLogout}
        isLoggingOut={isLoggingOut}
      />
      <div {...stylex.props(s.body)}>
        {mode === "management" ? (
          <TenantConsoleSidebar adminTier={adminTier} navId="tenant-management-nav" />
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
  const pathname = usePathname();
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [logoutFallbackUser, setLogoutFallbackUser] = useState<AuthUser | null>(null);
  const [logoutFallbackLanding, setLogoutFallbackLanding] = useState<TenantStoresLanding | null>(
    null,
  );
  const [activeStoreId, setActiveStoreId] = useState<string | null>(null);

  const currentUserQuery = useCurrentAuthUser({
    enabled: !isLoggingOut && !sessionExpired,
    staleTime: Number.POSITIVE_INFINITY,
  });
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
    staleTime: TENANT_LANDING_STALE_TIME,
  });

  const staffAccessQuery = useAppQuery({
    queryKey: ["auth", "access", "me", user?.id ?? ""],
    queryFn: ({ signal }) => fetchMyAccess(signal),
    enabled: canFetchLanding,
    retry: false,
    staleTime: Number.POSITIVE_INFINITY,
  });
  const canOpenTraining = !staffAccessQuery.error && Boolean(staffAccessQuery.data?.staff_id);
  const displayUser = user ?? (isLoggingOut ? logoutFallbackUser : null);
  const displayLanding = landingQuery.data ?? (isLoggingOut ? logoutFallbackLanding : undefined);

  useEffect(() => {
    const landing = displayLanding;
    if (!landing) return;
    setActiveStoreId((currentStoreId) => {
      const routeStoreId = pathname.match(/^\/tenant\/stores\/([^/]+)$/)?.[1];
      const routeStore = routeStoreId
        ? landing.stores.find((store) => store.id === decodeURIComponent(routeStoreId))
        : undefined;
      if (routeStore) return routeStore.id;
      if (currentStoreId && landing.stores.some((store) => store.id === currentStoreId)) {
        return currentStoreId;
      }
      return null;
    });
  }, [displayLanding, pathname]);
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

  const adminTier: TenantAdminTier = displayLanding?.admin_tier ?? "store_user";
  const hasAccessibleStores = Boolean(displayLanding && displayLanding.stores.length > 0);

  const contextValue = useMemo(
    () =>
      displayUser
        ? {
            currentUser: displayUser,
            adminTier,
            hasAccessibleStores,
            canOpenTraining,
            activeStoreId,
            isLoggingOut,
            onLogout: handleLogout,
            onSelectStore: setActiveStoreId,
            handleSessionExpired,
          }
        : null,
    [
      adminTier,
      activeStoreId,
      canOpenTraining,
      displayUser,
      handleLogout,
      handleSessionExpired,
      hasAccessibleStores,
      isLoggingOut,
    ],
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

  return (
    <TenantConsoleContext.Provider value={contextValue}>
      <TenantConsoleChrome
        adminTier={adminTier}
        accessibleStores={displayLanding?.stores ?? []}
        activeStoreId={activeStoreId}
        onLogout={handleLogout}
        isLoggingOut={isLoggingOut}
        pathname={pathname}
        userDisplayName={displayUser.display_name}
      >
        {logoutMutation.errorMessage && (
          <Alert
            tone="error"
            role="alert"
            onDismiss={handleDismissLogoutError}
            dismissLabel="ログアウトエラーを閉じる"
          >
            {logoutMutation.errorMessage}
          </Alert>
        )}
        {children}
      </TenantConsoleChrome>
    </TenantConsoleContext.Provider>
  );
}
