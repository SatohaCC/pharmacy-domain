"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError } from "@/shared/lib/api/apiClient";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { isAuthenticationError } from "./api";
import type { AuthUser } from "./schemas";
import {
  useAuthLogout,
  useClearAuthCache,
  useCreateVendorUser,
  useCurrentAuthUser,
  useDisableVendorUser,
  useResetVendorUserPassword,
  useUpdateVendorUser,
  useVendorUsers,
} from "./useAuth";
import { useVendorConsoleContext } from "./VendorConsoleContext";
import { VendorUsersWorkspace } from "./VendorUsersWorkspace";
import { vendorUsersWorkspaceStyles as s } from "./VendorUsersWorkspace.styles";

/** ベンダーアカウント管理画面のコンテナ。未認証・認証失効時はキャッシュを削除して /vendor/login へ遷移する。 */
export function VendorUsersContainer() {
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const vendorConsole = useVendorConsoleContext();
  const isManagedSession = vendorConsole !== null;
  const currentUserQuery = useCurrentAuthUser({ enabled: !isManagedSession });
  const resolvedUser = vendorConsole?.currentUser ?? currentUserQuery.data;
  const requiresPasswordChange =
    !isManagedSession &&
    Boolean(resolvedUser?.affiliation_type === "vendor" && resolvedUser.must_change_password);
  const isAdmin = Boolean(resolvedUser?.roles.includes("vendor_admin") && !requiresPasswordChange);
  const usersQuery = useVendorUsers(isAdmin);
  const createUserMutation = useCreateVendorUser();
  const updateUserMutation = useUpdateVendorUser();
  const disableUserMutation = useDisableVendorUser();
  const resetPasswordMutation = useResetVendorUserPassword();
  const logoutMutation = useAuthLogout(() => {
    router.replace("/vendor/login");
  });

  const [lastIssuedUser, setLastIssuedUser] = useState<{
    user: AuthUser;
    initialPassword: string;
  } | null>(null);

  const isNonVendorUser =
    !isManagedSession && Boolean(resolvedUser && resolvedUser.affiliation_type !== "vendor");

  const hasChildAuthError =
    isAuthenticationError(usersQuery.error) ||
    isAuthenticationError(createUserMutation.error) ||
    isAuthenticationError(updateUserMutation.error) ||
    isAuthenticationError(disableUserMutation.error) ||
    isAuthenticationError(resetPasswordMutation.error);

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
      router.replace("/change-password?next=%2Fvendor%2Fusers");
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

  const createUserFacingError =
    createUserMutation.error instanceof ApiError ? createUserMutation.error.userFacing : null;

  const manageErrorMessage =
    updateUserMutation.errorMessage ??
    disableUserMutation.errorMessage ??
    resetPasswordMutation.errorMessage;
  const isManagingUser =
    updateUserMutation.isPending ||
    disableUserMutation.isPending ||
    resetPasswordMutation.isPending;

  return (
    <VendorUsersWorkspace
      currentUser={resolvedUser}
      users={usersQuery.data?.items ?? []}
      isLoadingUsers={usersQuery.isLoading}
      usersErrorMessage={usersQuery.errorMessage}
      isCreatingUser={createUserMutation.isPending}
      createErrorMessage={createUserMutation.errorMessage}
      createUserFacingError={createUserFacingError}
      lastIssuedUser={lastIssuedUser}
      isLoggingOut={vendorConsole?.isLoggingOut ?? logoutMutation.isPending}
      manageErrorMessage={manageErrorMessage}
      isManagingUser={isManagingUser}
      onCreateUser={async (input) => {
        try {
          const created = await createUserMutation.mutateAsync(input);
          setLastIssuedUser({ user: created, initialPassword: input.password });
          return true;
        } catch {
          return false;
        }
      }}
      onUpdateUser={async (input) => {
        try {
          return await updateUserMutation.mutateAsync(input);
        } catch {
          return null;
        }
      }}
      onDisableUser={async (userId) => {
        try {
          return await disableUserMutation.mutateAsync(userId);
        } catch {
          return null;
        }
      }}
      onResetUserPassword={async (userId, password) => {
        try {
          return await resetPasswordMutation.mutateAsync({ userId, password });
        } catch {
          return null;
        }
      }}
      onDismissIssuedBanner={() => setLastIssuedUser(null)}
      onLogout={
        vendorConsole?.onLogout ??
        (() => {
          logoutMutation.mutate();
        })
      }
    />
  );
}
