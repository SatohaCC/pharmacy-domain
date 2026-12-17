"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { isAuthenticationError } from "@/features/auth/api";
import { useClearAuthCache } from "@/features/auth/useAuth";
import { useVendorConsoleContext } from "@/features/auth/VendorConsoleContext";

export function useRedirectOnSessionExpiry(...errors: unknown[]) {
  const router = useRouter();
  const clearAuth = useClearAuthCache();
  const vendorConsole = useVendorConsoleContext();
  const isLoggingOut = vendorConsole?.isLoggingOut ?? false;
  const expired = !isLoggingOut && errors.some(isAuthenticationError);
  useEffect(() => {
    if (!expired) return;
    if (vendorConsole !== null) {
      vendorConsole.handleSessionExpired();
      return;
    }
    clearAuth();
    router.replace("/vendor/login");
  }, [clearAuth, expired, router, vendorConsole]);
  return expired;
}
