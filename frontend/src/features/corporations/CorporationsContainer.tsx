"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { isAuthenticationError } from "@/features/auth/api";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useVendorConsoleContext } from "@/features/auth/VendorConsoleContext";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { CorporationsWorkspace } from "./CorporationsWorkspace";
import { corporationsWorkspaceStyles as s } from "./CorporationsWorkspace.styles";
import type { CorporationListFilter } from "./schemas";
import { useCorporations } from "./useCorporations";

/** 導入企業（法人・個人開設者）一覧画面のコンテナ。未認証・認証失効時はキャッシュを削除して /vendor/login へ遷移する。 */
export function CorporationsContainer() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const clearAuthCache = useClearAuthCache();
  const vendorConsole = useVendorConsoleContext();
  const isManagedSession = vendorConsole !== null;
  const currentUserQuery = useCurrentAuthUser({ enabled: !isManagedSession });
  const [filter, setFilter] = useState<CorporationListFilter>({});

  const resolvedUser = vendorConsole?.currentUser ?? currentUserQuery.data;
  const requiresPasswordChange =
    !isManagedSession &&
    Boolean(resolvedUser?.affiliation_type === "vendor" && resolvedUser.must_change_password);
  const isVendorUser = isManagedSession
    ? true
    : resolvedUser?.affiliation_type === "vendor" && !requiresPasswordChange;
  const corporationsQuery = useCorporations(filter, Boolean(isVendorUser));
  const logoutMutation = useAuthLogout(() => {
    router.replace("/vendor/login");
  });

  const noticeParam = searchParams.get("notice");
  const notice = noticeParam === "created" || noticeParam === "updated" ? noticeParam : null;

  const isNonVendorUser =
    !isManagedSession && Boolean(resolvedUser && resolvedUser.affiliation_type !== "vendor");
  const hasChildAuthError = isAuthenticationError(corporationsQuery.error);
  const hasSessionAuthError =
    (!isManagedSession && currentUserQuery.isAuthError) || hasChildAuthError;

  useEffect(() => {
    if (isManagedSession) {
      if (!vendorConsole.isLoggingOut && hasChildAuthError) {
        vendorConsole.handleSessionExpired();
      }
      return;
    }
    if (hasSessionAuthError) {
      clearAuthCache();
      router.replace("/vendor/login");
      return;
    }
    if (isNonVendorUser || (!currentUserQuery.isLoading && !currentUserQuery.data)) {
      router.replace("/vendor/login");
      return;
    }
    if (requiresPasswordChange) {
      router.replace("/change-password?next=%2Fvendor%2Fcorporations");
    }
  }, [
    clearAuthCache,
    currentUserQuery.data,
    currentUserQuery.isLoading,
    hasChildAuthError,
    hasSessionAuthError,
    isManagedSession,
    isNonVendorUser,
    requiresPasswordChange,
    router,
    vendorConsole,
  ]);

  if (isManagedSession) {
    if (hasChildAuthError) {
      return (
        <div {...stylex.props(s.loadingBox)}>
          <Spinner size="lg" label="認証状態を確認中…" showLabel />
        </div>
      );
    }
  } else if (
    currentUserQuery.isLoading ||
    hasSessionAuthError ||
    !currentUserQuery.data ||
    isNonVendorUser ||
    requiresPasswordChange
  ) {
    return (
      <div {...stylex.props(s.loadingBox)}>
        <Spinner size="lg" label="認証状態を確認中…" showLabel />
      </div>
    );
  }

  if (!resolvedUser) {
    return null;
  }

  return (
    <CorporationsWorkspace
      currentUser={resolvedUser}
      corporations={corporationsQuery.data?.items ?? []}
      totalCount={corporationsQuery.data?.total ?? 0}
      filter={filter}
      onFilterChange={setFilter}
      isLoadingCorporations={corporationsQuery.isLoading}
      isFetchingCorporations={corporationsQuery.isFetching}
      corporationsErrorMessage={corporationsQuery.errorMessage}
      notice={notice}
      onDismissNotice={() => router.replace("/vendor/corporations", { scroll: false })}
      isLoggingOut={vendorConsole?.isLoggingOut ?? logoutMutation.isPending}
      onLogout={
        vendorConsole?.onLogout ??
        (() => {
          logoutMutation.mutate();
        })
      }
    />
  );
}
