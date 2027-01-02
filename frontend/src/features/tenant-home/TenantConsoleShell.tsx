"use client";

import * as stylex from "@stylexjs/stylex";
import { usePathname, useRouter } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { isAuthenticationError, subscribeAuthFailure } from "@/features/auth/api";
import type { AuthUser } from "@/features/auth/schemas";
import { type TenantAdminTier, TenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { recordDraft } from "@/features/medication-history/api";
import { fetchMyAccess } from "@/features/staff/api";
import { ApiError } from "@/shared/lib/api/apiClient";
import { useAppQuery, useInvalidateAppQueries } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Button } from "@/shared/ui/button/Button";
import { Dialog, DialogCloseButton } from "@/shared/ui/dialog/Dialog";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import {
  type AccessibleStore,
  fetchTenantStoresLanding,
  TENANT_LANDING_STALE_TIME,
  type TenantStoresLanding,
} from "./api";
import { PatientTabBar } from "./PatientTabBar";
import { PatientTabsContext, type PatientTabsContextValue } from "./PatientTabsContext";
import {
  buildPatientDetailTabHref,
  extractPathnameFromHref,
  extractPatientRefFromPathname,
  hasDraftChanges,
  MAX_PATIENT_DETAIL_TABS,
  type OpenPatientTabResult,
  type PatientDetailTabSession,
  type PatientTabDraft,
  removePatientTab,
  upsertPatientTab,
} from "./patientTabs";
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
  compactHeader: boolean;
  wideWorkspace: boolean;
  patientTabs?: ReactNode;
  onLogout: () => void;
  onNavigate?: (pathname: string) => void;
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
  compactHeader,
  wideWorkspace,
  patientTabs,
  onLogout,
  onNavigate,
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
        compact={compactHeader}
        patientTabs={patientTabs}
        onLogout={onLogout}
        onNavigate={onNavigate}
        isLoggingOut={isLoggingOut}
      />
      <div {...stylex.props(s.body)}>
        {mode === "management" ? (
          <TenantConsoleSidebar adminTier={adminTier} navId="tenant-management-nav" />
        ) : null}
        <main
          id="main-content"
          tabIndex={-1}
          data-workspace-density={wideWorkspace ? "wide" : "default"}
          {...stylex.props(s.mainArea, wideWorkspace && s.mainAreaWide)}
        >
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

function formatDraftSaveError(error: unknown): string {
  if (error instanceof ApiError && error.detail) {
    return error.detail;
  }
  if (error instanceof Error && error.message) {
    return error.message;
  }
  return "薬歴の下書きを保存できませんでした。";
}

/**
 * テナントログイン後ルート共通の永続レイアウトシェル。
 * 認証ガード・権限区分取得・セッション失効・ログアウト・患者詳細タブセッションを一元化する。
 */
export function TenantConsoleShell({ children }: TenantConsoleShellProps) {
  const pathname = usePathname();
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const invalidateQueries = useInvalidateAppQueries();
  const invalidateQueriesRef = useRef(invalidateQueries);
  invalidateQueriesRef.current = invalidateQueries;
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [logoutFallbackUser, setLogoutFallbackUser] = useState<AuthUser | null>(null);
  const [logoutFallbackLanding, setLogoutFallbackLanding] = useState<TenantStoresLanding | null>(
    null,
  );
  const [activeStoreId, setActiveStoreId] = useState<string | null>(null);
  // 患者詳細タブは画面セッション内のメモリ上のみで保持し、ストレージへは永続化しない。
  const [openTabs, setOpenTabs] = useState<PatientDetailTabSession[]>([]);
  const [isSavingTabs, setIsSavingTabs] = useState(false);
  const [tabLimitError, setTabLimitError] = useState<string | null>(null);
  const [tabActionError, setTabActionError] = useState<string | null>(null);
  const [pendingStoreSwitch, setPendingStoreSwitch] = useState<{
    storeId: string;
    href: string;
  } | null>(null);
  const [pendingCloseTabRef, setPendingCloseTabRef] = useState<string | null>(null);
  const [closeTabError, setCloseTabError] = useState<string | null>(null);

  const openTabsRef = useRef<PatientDetailTabSession[]>(openTabs);
  openTabsRef.current = openTabs;
  const activeStoreIdRef = useRef<string | null>(activeStoreId);
  activeStoreIdRef.current = activeStoreId;
  const pathnameRef = useRef<string>(pathname);
  pathnameRef.current = pathname;
  const intendedPathnameRef = useRef<string | null>(null);
  const isSavingTabsRef = useRef(false);
  isSavingTabsRef.current = isSavingTabs;

  // ルート遷移が完了したら進行中遷移先の記録を解除する。
  useEffect(() => {
    void pathname;
    intendedPathnameRef.current = null;
  }, [pathname]);

  const markNavigatingTo = useCallback((nextHrefOrPath: string) => {
    const nextPath = extractPathnameFromHref(nextHrefOrPath);
    intendedPathnameRef.current = nextPath === pathnameRef.current ? null : nextPath;
  }, []);

  const getIntendedPathname = useCallback(() => intendedPathnameRef.current, []);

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
      markNavigatingTo("/login");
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

  const handleSessionExpired = useCallback(() => {
    if (isLoggingOutRef.current || sessionExpiredTriggeredRef.current) {
      return;
    }
    sessionExpiredTriggeredRef.current = true;
    setSessionExpired(true);
    clearAuthCache();
    markNavigatingTo("/login");
    router.replace(`/login?next=${encodeURIComponent(getCurrentTenantPath())}`);
  }, [clearAuthCache, markNavigatingTo, router]);

  useEffect(() => {
    return subscribeAuthFailure(() => {
      if (!isLoggingOutRef.current) {
        handleSessionExpired();
      }
    });
  }, [handleSessionExpired]);

  const hasAnyUnsavedDraft = useMemo(
    () => openTabs.some((tab) => hasDraftChanges(tab.draft)),
    [openTabs],
  );

  // 未保存下書きがあるときだけブラウザ標準の離脱・再読込確認を有効化する。
  useEffect(() => {
    if (!hasAnyUnsavedDraft) return;
    function handleBeforeUnload(event: BeforeUnloadEvent) {
      event.preventDefault();
      event.returnValue = "";
    }
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => window.removeEventListener("beforeunload", handleBeforeUnload);
  }, [hasAnyUnsavedDraft]);

  const startLogout = useCallback(() => {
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

  /**
   * 未保存下書きがあるタブだけ既存の下書き保存 API で保存し、
   * 全件成功時は全タブを閉じる。1 件でも失敗した場合は成功・未変更タブだけ閉じ、失敗タブを残して中止する。
   */
  const saveUnsavedTabsAndClose = useCallback(
    async (
      reason: "store_switch" | "logout",
    ): Promise<{ ok: boolean; sessionExpired: boolean }> => {
      if (isSavingTabsRef.current) {
        return { ok: false, sessionExpired: false };
      }
      isSavingTabsRef.current = true;
      setIsSavingTabs(true);
      setTabActionError(null);
      setTabLimitError(null);

      const snapshot = [...openTabsRef.current];
      const failedByRef = new Map<string, string>();
      let savedAny = false;
      let expired = false;

      try {
        for (const tab of snapshot) {
          if (!hasDraftChanges(tab.draft) || !tab.draft) {
            continue;
          }
          const draft = tab.draft;
          try {
            await recordDraft(draft.eventStoreId, draft.eventId, {
              version: draft.version,
              entries: { ...draft.savedEntries, ...draft.draftEntries },
            });
            savedAny = true;
          } catch (error) {
            if (isAuthenticationError(error)) {
              expired = true;
              break;
            }
            failedByRef.set(tab.patientRef, formatDraftSaveError(error));
          }
        }
      } finally {
        isSavingTabsRef.current = false;
        setIsSavingTabs(false);
      }

      if (savedAny) {
        void invalidateQueriesRef.current(["medication-history"]);
      }

      if (expired) {
        handleSessionExpired();
        return { ok: false, sessionExpired: true };
      }

      if (failedByRef.size === 0) {
        openTabsRef.current = [];
        setOpenTabs([]);
        return { ok: true, sessionExpired: false };
      }

      // 失敗したタブのみ下書きとエラー理由を残し、成功タブ・未変更タブは閉じる。
      const remainingTabs = openTabsRef.current
        .filter((tab) => failedByRef.has(tab.patientRef))
        .map((tab) => ({
          ...tab,
          saveError: failedByRef.get(tab.patientRef) ?? "保存に失敗しました。",
        }));
      openTabsRef.current = remainingTabs;
      setOpenTabs(remainingTabs);
      const firstError = failedByRef.values().next().value ?? "";
      const prefix =
        reason === "logout"
          ? "一部の患者の薬歴下書きを保存できなかったため、ログアウトを中止しました。"
          : "一部の患者の薬歴下書きを保存できなかったため、店舗切替を中止しました。";
      setTabActionError(firstError ? `${prefix}（${firstError}）` : prefix);
      // 表示中だったタブが成功・未変更で閉じられた場合は、残存した最初の失敗タブへ誘導する。
      const activeRef = extractPatientRefFromPathname(pathnameRef.current);
      if (activeRef && !failedByRef.has(activeRef) && remainingTabs[0]) {
        const nextHref = buildPatientDetailTabHref(remainingTabs[0]);
        markNavigatingTo(nextHref);
        router.push(nextHref);
      }
      return { ok: false, sessionExpired: false };
    },
    [handleSessionExpired, markNavigatingTo, router],
  );

  const handleLogout = useCallback(() => {
    if (isLoggingOutRef.current || isSavingTabsRef.current) {
      return;
    }
    if (openTabsRef.current.length > 0) {
      void (async () => {
        const result = await saveUnsavedTabsAndClose("logout");
        if (!result.ok) {
          return;
        }
        startLogout();
      })();
      return;
    }
    startLogout();
  }, [saveUnsavedTabsAndClose, startLogout]);

  const handleDismissLogoutError = useCallback(() => {
    logoutResetRef.current();
  }, []);

  const handleRequestStoreSwitch = useCallback((targetStoreId: string, targetHref: string) => {
    if (isSavingTabsRef.current) {
      return false;
    }
    const currentStoreId = activeStoreIdRef.current ?? openTabsRef.current[0]?.storeId ?? null;
    if (openTabsRef.current.length > 0 && currentStoreId !== targetStoreId) {
      setPendingStoreSwitch({ storeId: targetStoreId, href: targetHref });
      return false;
    }
    setActiveStoreId(targetStoreId);
    return true;
  }, []);

  const handleConfirmStoreSwitch = useCallback(() => {
    const target = pendingStoreSwitch;
    if (!target || isSavingTabsRef.current) return;
    void (async () => {
      const result = await saveUnsavedTabsAndClose("store_switch");
      setPendingStoreSwitch(null);
      if (!result.ok) {
        return;
      }
      setActiveStoreId(target.storeId);
      markNavigatingTo(target.href);
      router.push(target.href);
    })();
  }, [markNavigatingTo, pendingStoreSwitch, router, saveUnsavedTabsAndClose]);

  const closeTabImmediately = useCallback(
    (patientRef: string) => {
      const current = openTabsRef.current;
      const closing = current.find((tab) => tab.patientRef === patientRef);
      const nextTabs = removePatientTab(current, patientRef);
      openTabsRef.current = nextTabs;
      setOpenTabs(nextTabs);
      if (nextTabs.length < MAX_PATIENT_DETAIL_TABS) {
        setTabLimitError(null);
      }
      if (nextTabs.length === 0) {
        setTabActionError(null);
      }
      const activeRef = extractPatientRefFromPathname(pathnameRef.current);
      if (closing && activeRef === patientRef) {
        const nextTab = nextTabs[0];
        if (nextTab) {
          const nextHref = buildPatientDetailTabHref(nextTab);
          markNavigatingTo(nextHref);
          router.push(nextHref);
        } else {
          const listHref = `/tenant/patients?storeId=${encodeURIComponent(closing.storeId)}`;
          markNavigatingTo(listHref);
          router.push(listHref);
        }
      }
    },
    [markNavigatingTo, router],
  );

  const openTab = useCallback(
    (input: { patientRef: string; storeId: string; label: string }): OpenPatientTabResult => {
      const result = upsertPatientTab(openTabsRef.current, input);
      if (!result.ok) {
        if (result.reason === "limit") {
          setTabLimitError(`患者詳細タブは同時に${MAX_PATIENT_DETAIL_TABS}人までしか開けません。`);
        }
        return result;
      }
      openTabsRef.current = result.tabs;
      setOpenTabs(result.tabs);
      setTabLimitError(null);
      return {
        ok: true,
        href: buildPatientDetailTabHref(result.tab),
        reused: result.reused,
      };
    },
    [],
  );

  const registerOrSyncTab = useCallback(
    (input: {
      patientRef: string;
      storeId: string;
      label: string;
      receptionId: string | null;
    }): OpenPatientTabResult => {
      const result = upsertPatientTab(openTabsRef.current, input);
      if (!result.ok) {
        if (result.reason === "limit") {
          setTabLimitError(`患者詳細タブは同時に${MAX_PATIENT_DETAIL_TABS}人までしか開けません。`);
        }
        return result;
      }
      const current = openTabsRef.current;
      const existing = current.find((tab) => tab.patientRef === input.patientRef);
      const changed =
        !existing ||
        existing.storeId !== result.tab.storeId ||
        existing.label !== result.tab.label ||
        existing.receptionId !== result.tab.receptionId;
      if (changed) {
        openTabsRef.current = result.tabs;
        setOpenTabs(result.tabs);
      }
      return {
        ok: true,
        href: buildPatientDetailTabHref(result.tab),
        reused: result.reused,
      };
    },
    [],
  );

  const syncTabMeta = useCallback(
    (input: { patientRef: string; storeId: string; label: string; receptionId: string | null }) => {
      setOpenTabs((current) => {
        const index = current.findIndex((tab) => tab.patientRef === input.patientRef);
        if (index === -1) return current;
        const existing = current[index] as PatientDetailTabSession;
        const nextLabel = input.label || existing.label;
        if (
          existing.storeId === input.storeId &&
          existing.label === nextLabel &&
          existing.receptionId === input.receptionId
        ) {
          return current;
        }
        const next = [...current];
        next[index] = {
          ...existing,
          storeId: input.storeId,
          label: nextLabel,
          receptionId: input.receptionId,
        };
        openTabsRef.current = next;
        return next;
      });
    },
    [],
  );

  const setTabDraft = useCallback((patientRef: string, draft: PatientTabDraft | null) => {
    setOpenTabs((current) => {
      const index = current.findIndex((tab) => tab.patientRef === patientRef);
      if (index === -1) return current;
      const next = [...current];
      const existing = next[index] as PatientDetailTabSession;
      next[index] = {
        ...existing,
        draft,
        saveError: hasDraftChanges(draft) ? existing.saveError : null,
      };
      openTabsRef.current = next;
      return next;
    });
  }, []);

  const markTabDraftSaved = useCallback(
    (
      patientRef: string,
      eventId: string,
      nextVersion: number,
      savedEntries: Record<string, string>,
    ) => {
      setOpenTabs((current) => {
        const index = current.findIndex((tab) => tab.patientRef === patientRef);
        if (index === -1) return current;
        const next = [...current];
        const existing = next[index] as PatientDetailTabSession;
        if (!existing.draft || existing.draft.eventId !== eventId) return current;
        next[index] = {
          ...existing,
          draft: {
            ...existing.draft,
            version: nextVersion,
            savedEntries: { ...savedEntries },
            draftEntries: { ...savedEntries },
          },
          saveError: null,
        };
        openTabsRef.current = next;
        return next;
      });
    },
    [],
  );

  const setTabActiveDetailTab = useCallback((patientRef: string, activeDetailTab: string) => {
    setOpenTabs((current) => {
      const index = current.findIndex((tab) => tab.patientRef === patientRef);
      if (index === -1) return current;
      const existing = current[index] as PatientDetailTabSession;
      if (existing.activeDetailTab === activeDetailTab) return current;
      const next = [...current];
      next[index] = { ...existing, activeDetailTab };
      openTabsRef.current = next;
      return next;
    });
  }, []);

  const setTabReceptionId = useCallback((patientRef: string, receptionId: string | null) => {
    setOpenTabs((current) => {
      const index = current.findIndex((tab) => tab.patientRef === patientRef);
      if (index === -1) return current;
      const existing = current[index] as PatientDetailTabSession;
      if (existing.receptionId === receptionId) return current;
      const next = [...current];
      next[index] = { ...existing, receptionId };
      openTabsRef.current = next;
      return next;
    });
  }, []);

  const requestCloseTab = useCallback(
    (patientRef: string) => {
      if (isSavingTabsRef.current) return;
      const target = openTabsRef.current.find((tab) => tab.patientRef === patientRef);
      if (!target) return;
      if (hasDraftChanges(target.draft)) {
        setCloseTabError(null);
        setPendingCloseTabRef(patientRef);
        return;
      }
      closeTabImmediately(patientRef);
    },
    [closeTabImmediately],
  );

  const handleSaveAndCloseTab = useCallback(() => {
    const patientRef = pendingCloseTabRef;
    if (!patientRef || isSavingTabsRef.current) return;
    const target = openTabsRef.current.find((tab) => tab.patientRef === patientRef);
    if (!target?.draft || !hasDraftChanges(target.draft)) {
      setPendingCloseTabRef(null);
      closeTabImmediately(patientRef);
      return;
    }
    const draft = target.draft;
    isSavingTabsRef.current = true;
    setIsSavingTabs(true);
    setCloseTabError(null);
    void (async () => {
      try {
        await recordDraft(draft.eventStoreId, draft.eventId, {
          version: draft.version,
          entries: { ...draft.savedEntries, ...draft.draftEntries },
        });
        void invalidateQueriesRef.current(["medication-history"]);
        setPendingCloseTabRef(null);
        setCloseTabError(null);
        closeTabImmediately(patientRef);
      } catch (error) {
        if (isAuthenticationError(error)) {
          setPendingCloseTabRef(null);
          handleSessionExpired();
          return;
        }
        const message = formatDraftSaveError(error);
        setCloseTabError(message);
        setOpenTabs((current) => {
          const index = current.findIndex((tab) => tab.patientRef === patientRef);
          if (index === -1) return current;
          const next = [...current];
          const existing = next[index] as PatientDetailTabSession;
          next[index] = { ...existing, saveError: message };
          openTabsRef.current = next;
          return next;
        });
      } finally {
        isSavingTabsRef.current = false;
        setIsSavingTabs(false);
      }
    })();
  }, [closeTabImmediately, handleSessionExpired, pendingCloseTabRef]);

  const hasTab = useCallback(
    (patientRef: string) => openTabsRef.current.some((tab) => tab.patientRef === patientRef),
    [],
  );
  const getTab = useCallback(
    (patientRef: string) => openTabsRef.current.find((tab) => tab.patientRef === patientRef),
    [],
  );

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
            onRequestStoreSwitch: handleRequestStoreSwitch,
            handleSessionExpired,
          }
        : null,
    [
      adminTier,
      activeStoreId,
      canOpenTraining,
      displayUser,
      handleLogout,
      handleRequestStoreSwitch,
      handleSessionExpired,
      hasAccessibleStores,
      isLoggingOut,
    ],
  );

  const clearTabLimitError = useCallback(() => setTabLimitError(null), []);
  const clearTabActionError = useCallback(() => setTabActionError(null), []);

  const patientTabsContextValue = useMemo<PatientTabsContextValue>(
    () => ({
      tabs: openTabs,
      hasAnyUnsavedDraft,
      isSavingTabs,
      tabLimitError,
      clearTabLimitError,
      tabActionError,
      clearTabActionError,
      openTab,
      registerOrSyncTab,
      syncTabMeta,
      setTabDraft,
      markTabDraftSaved,
      setTabActiveDetailTab,
      setTabReceptionId,
      requestCloseTab,
      hasTab,
      getTab,
      markNavigatingTo,
      getIntendedPathname,
    }),
    [
      clearTabActionError,
      clearTabLimitError,
      getIntendedPathname,
      getTab,
      hasAnyUnsavedDraft,
      hasTab,
      isSavingTabs,
      markNavigatingTo,
      markTabDraftSaved,
      openTab,
      openTabs,
      registerOrSyncTab,
      syncTabMeta,
      requestCloseTab,
      setTabActiveDetailTab,
      setTabDraft,
      setTabReceptionId,
      tabActionError,
      tabLimitError,
    ],
  );

  const activePatientRef = extractPatientRefFromPathname(pathname);
  const patientTabsElement = useMemo(() => {
    if (openTabs.length === 0) {
      return null;
    }
    return (
      <PatientTabBar
        tabs={openTabs}
        activePatientRef={activePatientRef}
        isSavingTabs={isSavingTabs}
        onCloseTab={requestCloseTab}
        onNavigate={markNavigatingTo}
      />
    );
  }, [activePatientRef, isSavingTabs, markNavigatingTo, openTabs, requestCloseTab]);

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

  const isPatientArea = pathname === "/tenant/patients" || pathname.startsWith("/tenant/patients/");
  const pendingCloseTab = pendingCloseTabRef
    ? openTabs.find((tab) => tab.patientRef === pendingCloseTabRef)
    : undefined;

  return (
    <TenantConsoleContext.Provider value={contextValue}>
      <PatientTabsContext.Provider value={patientTabsContextValue}>
        <TenantConsoleChrome
          adminTier={adminTier}
          accessibleStores={displayLanding?.stores ?? []}
          activeStoreId={activeStoreId}
          compactHeader={isPatientArea}
          wideWorkspace={activePatientRef !== null}
          patientTabs={patientTabsElement}
          onLogout={handleLogout}
          onNavigate={markNavigatingTo}
          isLoggingOut={isLoggingOut || isSavingTabs}
          pathname={pathname}
          userDisplayName={displayUser.display_name}
        >
          {tabLimitError && (
            <Alert
              tone="warning"
              role="alert"
              onDismiss={() => setTabLimitError(null)}
              dismissLabel="タブ上限の通知を閉じる"
            >
              {tabLimitError}
            </Alert>
          )}
          {tabActionError && (
            <Alert
              tone="error"
              role="alert"
              onDismiss={() => setTabActionError(null)}
              dismissLabel="保存エラーを閉じる"
            >
              {tabActionError}
            </Alert>
          )}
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

        <Dialog
          title="店舗を切り替えますか？"
          description="開いている患者詳細タブを閉じます。未保存の薬歴下書きがあるタブは保存してから閉じ、保存に失敗したタブが残る場合は切替を中止します。"
          open={pendingStoreSwitch !== null}
          onOpenChange={(open) => {
            if (!open && !isSavingTabs) {
              setPendingStoreSwitch(null);
            }
          }}
          closeLabel="ダイアログを閉じる"
          actions={
            <>
              <DialogCloseButton variant="text" disabled={isSavingTabs}>
                キャンセル
              </DialogCloseButton>
              <Button disabled={isSavingTabs} onClick={handleConfirmStoreSwitch}>
                {isSavingTabs ? "保存中…" : "続行して切り替える"}
              </Button>
            </>
          }
        />

        <Dialog
          title="未保存の薬歴があります"
          description={
            pendingCloseTab
              ? `${pendingCloseTab.label}の薬歴下書きに未保存の変更があります。操作を選択してください。`
              : "未保存の変更があります。操作を選択してください。"
          }
          open={pendingCloseTabRef !== null}
          onOpenChange={(open) => {
            if (!open && !isSavingTabs) {
              setPendingCloseTabRef(null);
              setCloseTabError(null);
            }
          }}
          closeLabel="ダイアログを閉じる"
          actions={
            <>
              <DialogCloseButton variant="text" disabled={isSavingTabs}>
                キャンセル
              </DialogCloseButton>
              <Button
                variant="outlined"
                disabled={isSavingTabs}
                onClick={() => {
                  const targetRef = pendingCloseTabRef;
                  setPendingCloseTabRef(null);
                  setCloseTabError(null);
                  if (targetRef) closeTabImmediately(targetRef);
                }}
              >
                破棄して閉じる
              </Button>
              <Button disabled={isSavingTabs} onClick={handleSaveAndCloseTab}>
                {isSavingTabs ? "保存中…" : "保存して閉じる"}
              </Button>
            </>
          }
        >
          {closeTabError && (
            <Alert tone="error" role="alert">
              {closeTabError}
            </Alert>
          )}
        </Dialog>
      </PatientTabsContext.Provider>
    </TenantConsoleContext.Provider>
  );
}
