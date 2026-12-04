"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { isAuthenticationError } from "@/features/auth/api";
import { useClearAuthCache } from "@/features/auth/useAuth";

export function useRedirectOnSessionExpiry(...errors: unknown[]) {
  const router = useRouter();
  const clearAuth = useClearAuthCache();
  const expired = errors.some(isAuthenticationError);
  useEffect(() => {
    if (expired) {
      clearAuth();
      router.replace("/vendor/login");
    }
  }, [clearAuth, expired, router]);
  return expired;
}
