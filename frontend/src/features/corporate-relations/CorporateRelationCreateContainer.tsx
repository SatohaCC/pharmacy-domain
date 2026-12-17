"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { isAuthenticationError } from "@/features/auth/api";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useVendorConsoleContext } from "@/features/auth/VendorConsoleContext";
import { useCorporations } from "@/features/corporations/useCorporations";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { CorporateRelationCreatePage } from "./CorporateRelationCreatePage";
import { corporateRelationsWorkspaceStyles as s } from "./CorporateRelationsWorkspace.styles";
import { useRegisterCorporateRelation } from "./useCorporateRelations";

/** 新規法人間関係登録画面のコンテナ。 */
export function CorporateRelationCreateContainer() {
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const vendorConsole = useVendorConsoleContext();
  const isManagedSession = vendorConsole !== null;
  const currentUserQuery = useCurrentAuthUser({ enabled: !isManagedSession });

  const resolvedUser = vendorConsole?.currentUser ?? currentUserQuery.data;
  const requiresPasswordChange =
    !isManagedSession &&
    Boolean(resolvedUser?.affiliation_type === "vendor" && resolvedUser.must_change_password);
  const isVendorUser = isManagedSession
    ? true
    : resolvedUser?.affiliation_type === "vendor" && !requiresPasswordChange;
  const corporationsQuery = useCorporations({}, Boolean(isVendorUser));
  const registerMutation = useRegisterCorporateRelation();
  const logoutMutation = useAuthLogout(() => {
    router.replace("/vendor/login");
  });

  const isNonVendorUser =
    !isManagedSession && Boolean(resolvedUser && resolvedUser.affiliation_type !== "vendor");

  const hasChildAuthError =
    isAuthenticationError(corporationsQuery.error) || isAuthenticationError(registerMutation.error);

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
      router.replace("/change-password?next=%2Fvendor%2Fcorporations%2Frelations%2Fnew");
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
    <CorporateRelationCreatePage
      currentUser={resolvedUser}
      corporations={corporationsQuery.data?.items ?? []}
      isRegistering={registerMutation.isPending}
      registerErrorMessage={registerMutation.errorMessage}
      onRegisterRelation={async (input) => {
        try {
          await registerMutation.mutateAsync(input);
          router.push("/vendor/corporations/relations?notice=created");
          return true;
        } catch {
          return false;
        }
      }}
      isLoggingOut={vendorConsole?.isLoggingOut ?? logoutMutation.isPending}
      onLogout={vendorConsole?.onLogout ?? (() => logoutMutation.mutate())}
    />
  );
}
