"use client";

import { createContext, useContext } from "react";
import type { AuthUser } from "./schemas";

export interface VendorConsoleContextValue {
  currentUser: AuthUser;
  isLoggingOut: boolean;
  onLogout: () => void;
  handleSessionExpired: () => void;
}

/** ベンダーコンソール永続レイアウトから配下ページへ認証セッション状態を共有するコンテキスト。 */
export const VendorConsoleContext = createContext<VendorConsoleContextValue | null>(null);

/** 永続レイアウト配下であればベンダーセッション情報を返し、未マウント時は null を返す。 */
export function useVendorConsoleContext(): VendorConsoleContextValue | null {
  return useContext(VendorConsoleContext);
}
