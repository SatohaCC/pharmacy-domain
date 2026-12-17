"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { isAuthenticationError } from "@/features/auth/api";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useVendorConsoleContext } from "@/features/auth/VendorConsoleContext";
import { useCorporations } from "@/features/corporations/useCorporations";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { CorporateRelationsWorkspace } from "./CorporateRelationsWorkspace";
import { corporateRelationsWorkspaceStyles as s } from "./CorporateRelationsWorkspace.styles";
import type { CorporateRelationListFilter } from "./schemas";
import {
  useCorporateRelationHistory,
  useCorporateRelations,
  useCorrectCorporateRelation,
  useEndCorporateRelation,
} from "./useCorporateRelations";

/** 法人間関係管理画面のコンテナ。 */
export function CorporateRelationsContainer() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const clearAuthCache = useClearAuthCache();
  const vendorConsole = useVendorConsoleContext();
  const isManagedSession = vendorConsole !== null;
  const currentUserQuery = useCurrentAuthUser({ enabled: !isManagedSession });
  const [filter, setFilter] = useState<CorporateRelationListFilter>({});
  const [selectedHistoryRelationId, setSelectedHistoryRelationId] = useState<string | null>(null);

  const resolvedUser = vendorConsole?.currentUser ?? currentUserQuery.data;
  const requiresPasswordChange =
    !isManagedSession &&
    Boolean(resolvedUser?.affiliation_type === "vendor" && resolvedUser.must_change_password);
  const isVendorUser = isManagedSession
    ? true
    : resolvedUser?.affiliation_type === "vendor" && !requiresPasswordChange;
  const corporationsQuery = useCorporations({}, Boolean(isVendorUser));
  const relationsQuery = useCorporateRelations(filter, Boolean(isVendorUser));
  const historyQuery = useCorporateRelationHistory(
    selectedHistoryRelationId ?? "",
    Boolean(isVendorUser && selectedHistoryRelationId),
  );
  const correctMutation = useCorrectCorporateRelation();
  const endMutation = useEndCorporateRelation();
  const logoutMutation = useAuthLogout(() => {
    router.replace("/vendor/login");
  });

  const notice = searchParams.get("notice") === "created" ? "created" : null;

  const isNonVendorUser =
    !isManagedSession && Boolean(resolvedUser && resolvedUser.affiliation_type !== "vendor");

  const hasChildAuthError =
    isAuthenticationError(corporationsQuery.error) ||
    isAuthenticationError(relationsQuery.error) ||
    isAuthenticationError(historyQuery.error) ||
    isAuthenticationError(correctMutation.error) ||
    isAuthenticationError(endMutation.error);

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
      router.replace("/change-password?next=%2Fvendor%2Fcorporations%2Frelations");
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
    <CorporateRelationsWorkspace
      currentUser={resolvedUser}
      corporations={corporationsQuery.data?.items ?? []}
      relations={relationsQuery.data?.items ?? []}
      totalCount={relationsQuery.data?.total ?? 0}
      filter={filter}
      onFilterChange={setFilter}
      isLoadingRelations={relationsQuery.isLoading}
      relationsErrorMessage={relationsQuery.errorMessage}
      notice={notice}
      onDismissNotice={() => router.replace("/vendor/corporations/relations", { scroll: false })}
      isCorrecting={correctMutation.isPending}
      correctErrorMessage={correctMutation.errorMessage}
      onCorrectRelation={async (relationId, payload) => {
        try {
          await correctMutation.mutateAsync({ relationId, payload });
          return true;
        } catch {
          return false;
        }
      }}
      isEnding={endMutation.isPending}
      endErrorMessage={endMutation.errorMessage}
      onEndRelation={async (relationId, validTo, evidence) => {
        try {
          await endMutation.mutateAsync({ relationId, validTo, evidence });
          return true;
        } catch {
          return false;
        }
      }}
      selectedHistoryRelationId={selectedHistoryRelationId}
      onSelectHistoryRelation={setSelectedHistoryRelationId}
      revisions={historyQuery.data ?? []}
      isLoadingRevisions={historyQuery.isLoading}
      revisionsErrorMessage={historyQuery.errorMessage}
      isLoggingOut={vendorConsole?.isLoggingOut ?? logoutMutation.isPending}
      onLogout={vendorConsole?.onLogout ?? (() => logoutMutation.mutate())}
    />
  );
}
