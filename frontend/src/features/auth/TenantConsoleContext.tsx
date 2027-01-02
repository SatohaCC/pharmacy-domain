"use client";

import { createContext, useContext } from "react";
import type { AuthUser } from "./schemas";

export type TenantAdminTier =
  "corporation_admin" | "corporation_viewer" | "store_admin" | "store_user";

export interface TenantConsoleContextValue {
  currentUser: AuthUser;
  adminTier: TenantAdminTier;
  hasAccessibleStores: boolean;
  canOpenTraining: boolean;
  activeStoreId: string | null;
  isLoggingOut: boolean;
  logoutErrorMessage?: string | null;
  onLogout: () => void;
  onSelectStore: (storeId: string) => void;
  onDismissLogoutError?: () => void;
  handleSessionExpired: () => void;
}

/** テナント永続レイアウトから配下ページへ認証セッション・権限区分を共有するコンテキスト。 */
export const TenantConsoleContext = createContext<TenantConsoleContextValue | null>(null);

/** 永続レイアウト配下であればテナントセッション情報を返し、未マウント時は null を返す。 */
export function useTenantConsoleContext(): TenantConsoleContextValue | null {
  return useContext(TenantConsoleContext);
}
