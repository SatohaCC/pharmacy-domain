"use client";

import { useCallback } from "react";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { type AppQueryOptions, useAppQuery } from "@/shared/lib/query/useAppQuery";
import { useRemoveQueries } from "@/shared/lib/query/useRemoveQueries";
import {
  type AuthLoginPayload,
  changeAuthPassword,
  createVendorUser,
  disableVendorUser,
  fetchCurrentAuthUser,
  fetchVendorUsers,
  isAuthenticationError,
  loginAuthUser,
  logoutAuthUser,
  resetVendorUserPassword,
  updateVendorUser,
} from "./api";
import type { AuthSession, VendorAssignableRole } from "./schemas";

const authKeys = {
  all: ["auth"] as const,
  me: ["auth", "me"] as const,
  vendorUsers: ["auth", "vendor-users"] as const,
};

/** 現在ログイン中のユーザー情報を取得する（認証失効時はキャッシュを隠蔽する）。 */
export function useCurrentAuthUser(
  options: Pick<
    AppQueryOptions<unknown>,
    "enabled" | "refetchOnWindowFocus" | "refetchOnReconnect"
  > = {},
) {
  const query = useAppQuery({
    queryKey: authKeys.me,
    queryFn: ({ signal }) => fetchCurrentAuthUser(signal),
    retry: false,
    ...options,
  });
  const isAuthError = isAuthenticationError(query.error);

  return {
    ...query,
    data: isAuthError ? null : query.data,
    isAuthError,
  };
}

/** 認証キャッシュ（auth）をすべて削除するコールバックを返す。 */
export function useClearAuthCache() {
  const removeQueries = useRemoveQueries();
  return useCallback(() => {
    removeQueries(authKeys.all);
  }, [removeQueries]);
}

/** 共通ログインを実行する。 */
export function useAuthLogin(onSuccess?: (session: AuthSession) => void) {
  return useAppMutation({
    mutationFn: (input: AuthLoginPayload) => loginAuthUser(input),
    removeKeys: [authKeys.all],
    onSuccess: (session) => onSuccess?.(session),
  });
}

/** 認証済み自身のパスワードを変更する。 */
export function useChangePassword(onSuccess?: (session: AuthSession) => void) {
  return useAppMutation({
    mutationFn: (input: { current_password: string; new_password: string }) =>
      changeAuthPassword(input),
    removeKeys: [authKeys.all],
    onSuccess: (session) => onSuccess?.(session),
  });
}

/** 共通ログアウトを実行する。 */
export function useAuthLogout(onSuccess?: () => void, onError?: (error: Error) => void) {
  return useAppMutation({
    mutationFn: () => logoutAuthUser(),
    removeKeys: [authKeys.all],
    onSuccess: () => onSuccess?.(),
    onError,
  });
}

/** ベンダーユーザー一覧を取得する（vendor_admin のみ）。 */
export function useVendorUsers(enabled: boolean) {
  return useAppQuery({
    queryKey: authKeys.vendorUsers,
    queryFn: ({ signal }) => fetchVendorUsers(signal),
    enabled,
    retry: false,
  });
}

/** 管理者権限で新しいベンダー社員アカウントを発行する。 */
export function useCreateVendorUser() {
  return useAppMutation({
    mutationFn: (input: {
      email: string;
      display_name: string;
      roles: VendorAssignableRole[];
      password: string;
      valid_until?: string | null;
    }) => createVendorUser(input),
    invalidateKeys: [authKeys.vendorUsers],
  });
}

/** 管理者権限で他ベンダー社員のロール・利用終了日を更新する。 */
export function useUpdateVendorUser() {
  return useAppMutation({
    mutationFn: (input: {
      userId: string;
      roles?: VendorAssignableRole[];
      valid_until?: string | null;
    }) =>
      updateVendorUser(input.userId, {
        ...(input.roles !== undefined ? { roles: input.roles } : {}),
        ...(input.valid_until !== undefined ? { valid_until: input.valid_until } : {}),
      }),
    invalidateKeys: [authKeys.vendorUsers],
  });
}

/** 管理者権限で他ベンダー社員アカウントを無効化する。 */
export function useDisableVendorUser() {
  return useAppMutation({
    mutationFn: (userId: string) => disableVendorUser(userId),
    invalidateKeys: [authKeys.vendorUsers],
  });
}

/** 管理者権限で他ベンダー社員の仮パスワードを再設定する。 */
export function useResetVendorUserPassword() {
  return useAppMutation({
    mutationFn: (input: { userId: string; password: string }) =>
      resetVendorUserPassword(input.userId, input.password),
    invalidateKeys: [authKeys.vendorUsers],
  });
}
