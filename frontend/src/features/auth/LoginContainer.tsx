"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { ApiError } from "@/shared/lib/api/apiClient";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { LoginForm } from "./LoginForm";
import { loginFormStyles } from "./LoginForm.styles";
import { useAuthLogin, useCurrentAuthUser } from "./useAuth";

/** ログイン画面のコンテナ。認証済みなら法人管理画面へ遷移する。 */
export function LoginContainer() {
  const router = useRouter();
  const currentUserQuery = useCurrentAuthUser({
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const loginMutation = useAuthLogin((session) => {
    if (session.user.must_change_password) {
      router.replace("/change-password?next=%2Fvendor%2Fcorporations");
      return;
    }
    router.replace("/vendor/corporations");
  });

  const isCheckingSession = currentUserQuery.isFetching || currentUserQuery.isPaused;
  const hasVendorSession =
    !isCheckingSession &&
    !currentUserQuery.error &&
    currentUserQuery.data?.affiliation_type === "vendor" &&
    currentUserQuery.data.roles.some((role) => role === "vendor_admin" || role === "vendor_member");

  useEffect(() => {
    if (hasVendorSession) {
      if (currentUserQuery.data?.must_change_password) {
        router.replace("/change-password?next=%2Fvendor%2Fcorporations");
        return;
      }
      router.replace("/vendor/corporations");
    }
  }, [currentUserQuery.data?.must_change_password, hasVendorSession, router]);

  if (isCheckingSession || hasVendorSession) {
    return (
      <div {...stylex.props(loginFormStyles.shell)}>
        <Spinner
          size="lg"
          label={hasVendorSession ? "法人管理画面に移動中…" : "認証状態を確認中…"}
          showLabel
        />
      </div>
    );
  }

  const userFacingError =
    loginMutation.error instanceof ApiError ? loginMutation.error.userFacing : null;

  return (
    <LoginForm
      isSubmitting={loginMutation.isPending}
      errorMessage={loginMutation.errorMessage}
      userFacingError={userFacingError}
      onSubmit={(values) => {
        loginMutation.mutate({ ...values, scope_type: "vendor" });
      }}
      onNavigateHome={() => router.push("/")}
    />
  );
}
