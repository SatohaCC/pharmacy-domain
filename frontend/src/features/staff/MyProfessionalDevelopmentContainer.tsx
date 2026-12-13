"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { TenantWorkShell } from "@/features/tenant-home/TenantWorkShell";
import { Alert } from "@/shared/ui/alert/Alert";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { staffStyles as s } from "./StaffWorkspace.styles";
import { ProfessionalDevelopmentPanel } from "./user-detail/ProfessionalDevelopmentPanel";

/** アカウント本人が自身の資格更新・研修・地域活動実績を登録・参照するコンテナ。 */
export function MyProfessionalDevelopmentContainer() {
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const session = useCurrentAuthUser();
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const logout = useAuthLogout(() => router.replace("/login"));
  const user = session.data;
  const requiresTenantLogin =
    session.isAuthError ||
    Boolean(user && user.affiliation_type !== "tenant") ||
    (!session.isLoading && !session.error && !user);
  const requiresPasswordChange = Boolean(
    user && user.affiliation_type === "tenant" && user.must_change_password,
  );

  useEffect(() => {
    if (logout.isPending || isLoggingOut) {
      return;
    }
    if (session.isAuthError) {
      clearAuthCache();
      router.replace("/login?next=%2Ftenant%2Fprofessional-development");
      return;
    }
    if (requiresTenantLogin) {
      router.replace("/login?next=%2Ftenant%2Fprofessional-development");
      return;
    }
    if (requiresPasswordChange) {
      router.replace("/change-password?next=%2Ftenant%2Fprofessional-development");
    }
  }, [
    clearAuthCache,
    isLoggingOut,
    logout.isPending,
    requiresPasswordChange,
    requiresTenantLogin,
    router,
    session.isAuthError,
  ]);

  const handleLogout = () => {
    setIsLoggingOut(true);
    logout.mutate(undefined, { onError: () => setIsLoggingOut(false) });
  };

  return (
    <TenantWorkShell
      title="自分の資格更新・研修・地域活動実績"
      showStoreSwitch
      showLogout={Boolean(user && user.affiliation_type === "tenant")}
      isLoggingOut={logout.isPending}
      onLogout={handleLogout}
    >
      {logout.errorMessage && <Alert tone="error">{logout.errorMessage}</Alert>}
      {requiresTenantLogin ? (
        <Spinner size="lg" label="ログイン画面に移動中…" showLabel />
      ) : !user ? (
        session.errorMessage ? (
          <Alert tone="error">{session.errorMessage}</Alert>
        ) : (
          <Spinner size="lg" label="認証情報を確認中…" showLabel />
        )
      ) : (
        <section aria-labelledby="my-prof-dev-heading" {...stylex.props(s.page)}>
          <h2 id="my-prof-dev-heading">研修・地域活動・認定資格更新の記録</h2>
          <p>
            自身の研修実績・地域活動実績・認定資格の取得・更新を記録できます。管理者が証憑を確認すると確認済みになります。
          </p>
          <ProfessionalDevelopmentPanel mode="self" />
          <p>
            <Link href="/tenant">ホームへ戻る</Link>
          </p>
        </section>
      )}
    </TenantWorkShell>
  );
}
