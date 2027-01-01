"use client";

import { useCallback, useEffect, useState } from "react";
import { flushSync } from "react-dom";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import {
  type AppQueryOptions,
  useAppQuery,
  useInvalidateAppQueries,
} from "@/shared/lib/query/useAppQuery";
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

const sensitiveMedicationHistoryKey = ["medication-history"] as const;
const tenantLandingKey = ["tenant", "stores", "landing"] as const;
export const AUTH_SESSION_CHANGED_KEY = "auth_session_changed_at";

function readAuthSessionRevision(): string {
  try {
    return globalThis.localStorage?.getItem(AUTH_SESSION_CHANGED_KEY) ?? "";
  } catch {
    return "";
  }
}

function notifyAuthSessionChanged(): void {
  try {
    globalThis.localStorage?.setItem(AUTH_SESSION_CHANGED_KEY, `${Date.now()}-${Math.random()}`);
  } catch {
    // localStorage が使えない環境では同一タブ内のキャッシュ削除だけを行う。
  }
}

/** 現在ログイン中のユーザー情報を取得する（認証失効時はキャッシュを隠蔽する）。 */
export function useCurrentAuthUser(
  options: Pick<
    AppQueryOptions<unknown>,
    "enabled" | "refetchOnWindowFocus" | "refetchOnReconnect" | "staleTime"
  > = {},
) {
  const removeQueries = useRemoveQueries();
  const invalidateQueries = useInvalidateAppQueries();
  const query = useAppQuery({
    queryKey: authKeys.me,
    queryFn: ({ signal }) => fetchCurrentAuthUser(signal),
    retry: false,
    staleTime: options.staleTime,
    // 認証主体の再取得はフォーカス復帰・再接続では行わず、明示的な無効化（別タブ切替・認証操作）に限定する。
    // TenantConsoleShell の再取得中ガードが意図せず全画面化しないようにする。
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    ...options,
  });
  useEffect(() => {
    const handleSessionChange = (event: StorageEvent) => {
      if (event.key !== AUTH_SESSION_CHANGED_KEY) return;
      void invalidateQueries(authKeys.me);
      removeQueries(sensitiveMedicationHistoryKey);
      removeQueries(tenantLandingKey);
    };
    window.addEventListener("storage", handleSessionChange);
    return () => window.removeEventListener("storage", handleSessionChange);
  }, [invalidateQueries, removeQueries]);
  const isAuthError = isAuthenticationError(query.error);

  return {
    ...query,
    data: isAuthError ? null : query.data,
    isAuthError,
  };
}

/** 別タブで認証主体・権限が切り替わったときにクエリキーを分離する版番号。 */
export function useAuthSessionRevision(): string {
  const [revision, setRevision] = useState(readAuthSessionRevision);
  useEffect(() => {
    const handleSessionChange = (event: StorageEvent) => {
      if (event.key !== AUTH_SESSION_CHANGED_KEY) return;
      // アカウント切替後の描画で旧主体の患者情報が残らないよう、版番号を同期で反映する。
      flushSync(() => setRevision(event.newValue ?? ""));
    };
    window.addEventListener("storage", handleSessionChange);
    return () => window.removeEventListener("storage", handleSessionChange);
  }, []);
  return revision;
}

/** 認証キャッシュ（auth）をすべて削除するコールバックを返す。 */
export function useClearAuthCache() {
  const removeQueries = useRemoveQueries();
  return useCallback(() => {
    removeQueries(authKeys.all);
    removeQueries(sensitiveMedicationHistoryKey);
    removeQueries(tenantLandingKey);
  }, [removeQueries]);
}

/** 共通ログインを実行する。 */
export function useAuthLogin(onSuccess?: (session: AuthSession) => void) {
  return useAppMutation({
    mutationFn: (input: AuthLoginPayload) => loginAuthUser(input),
    removeKeys: [authKeys.all, sensitiveMedicationHistoryKey, tenantLandingKey],
    onSuccess: (session) => {
      notifyAuthSessionChanged();
      onSuccess?.(session);
    },
  });
}

/** 認証済み自身のパスワードを変更する。 */
export function useChangePassword(onSuccess?: (session: AuthSession) => void) {
  return useAppMutation({
    mutationFn: (input: { current_password: string; new_password: string }) =>
      changeAuthPassword(input),
    removeKeys: [authKeys.all, sensitiveMedicationHistoryKey, tenantLandingKey],
    onSuccess: (session) => {
      notifyAuthSessionChanged();
      onSuccess?.(session);
    },
  });
}

/** 共通ログアウトを実行する。 */
export function useAuthLogout(onSuccess?: () => void, onError?: (error: Error) => void) {
  return useAppMutation({
    mutationFn: () => logoutAuthUser(),
    removeKeys: [authKeys.all, sensitiveMedicationHistoryKey, tenantLandingKey],
    onSuccess: () => {
      notifyAuthSessionChanged();
      onSuccess?.();
    },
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
