"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";
import { ApiError } from "@/shared/lib/api/apiClient";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { loginFormStyles } from "./LoginForm.styles";
import { TenantLoginForm } from "./TenantLoginForm";
import { useAuthLogin, useCurrentAuthUser } from "./useAuth";

const DEFAULT_TENANT_REDIRECT = "/tenant";

/** オープンリダイレクトを防ぐため、法人配下の安全な相対パスのみを許可する。 */
export function resolveSafeTenantRedirect(nextParam: string | null): string {
  if (!nextParam) return DEFAULT_TENANT_REDIRECT;
  if (nextParam !== "/tenant" && !nextParam.startsWith("/tenant/")) {
    return DEFAULT_TENANT_REDIRECT;
  }
  if (nextParam.startsWith("//") || nextParam.includes("\\") || nextParam.includes("..")) {
    return DEFAULT_TENANT_REDIRECT;
  }
  for (let i = 0; i < nextParam.length; i += 1) {
    const code = nextParam.charCodeAt(i);
    if (code < 0x20 || code === 0x7f) {
      return DEFAULT_TENANT_REDIRECT;
    }
  }
  return nextParam;
}

/** 法人ログイン画面のコンテナ。認証済み法人セッションがあれば業務画面へ遷移する。 */
export function TenantLoginContainer() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const targetPath = resolveSafeTenantRedirect(searchParams.get("next"));

  const currentUserQuery = useCurrentAuthUser({
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const loginMutation = useAuthLogin((session) => {
    if (session.user.must_change_password) {
      router.replace(`/change-password?next=${encodeURIComponent(targetPath)}`);
      return;
    }
    router.replace(targetPath);
  });

  const isCheckingSession = currentUserQuery.isFetching || currentUserQuery.isPaused;
  const hasTenantSession =
    !isCheckingSession &&
    !currentUserQuery.error &&
    currentUserQuery.data?.affiliation_type === "tenant";

  useEffect(() => {
    if (hasTenantSession) {
      if (currentUserQuery.data?.must_change_password) {
        router.replace(`/change-password?next=${encodeURIComponent(targetPath)}`);
        return;
      }
      router.replace(targetPath);
    }
  }, [currentUserQuery.data?.must_change_password, hasTenantSession, router, targetPath]);

  if (isCheckingSession || hasTenantSession) {
    return (
      <div {...stylex.props(loginFormStyles.shell)}>
        <Spinner
          size="lg"
          label={hasTenantSession ? "法人画面に移動中…" : "認証状態を確認中…"}
          showLabel
        />
      </div>
    );
  }

  const userFacingError =
    loginMutation.error instanceof ApiError ? loginMutation.error.userFacing : null;

  return (
    <TenantLoginForm
      isSubmitting={loginMutation.isPending}
      errorMessage={loginMutation.errorMessage}
      userFacingError={userFacingError}
      onSubmit={(values) => {
        loginMutation.mutate({ ...values, scope_type: "tenant" });
      }}
      onNavigateHome={() => router.push("/")}
    />
  );
}
