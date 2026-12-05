"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { fetchTenantStoresLanding } from "./api";
import { tenantHomeStyles as s } from "./TenantHome.styles";
import { TenantStoreCards } from "./TenantStoreCards";
import { TenantWorkShell } from "./TenantWorkShell";

/** 店舗一覧画面コンテナ。1件の場合でも自動遷移せず一覧を表示する。 */
export function TenantStoreListContainer() {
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
  const landingQuery = useAppQuery({
    queryKey: ["tenant", "stores", "list", user?.id ?? ""],
    queryFn: ({ signal }) => fetchTenantStoresLanding(signal),
    enabled: Boolean(
      user && user.affiliation_type === "tenant" && user.tenant_id && !user.must_change_password,
    ),
    retry: false,
  });

  useEffect(() => {
    if (logout.isPending || isLoggingOut) {
      return;
    }
    if (session.isAuthError) {
      clearAuthCache();
      router.replace("/login?next=%2Ftenant%2Fstores");
      return;
    }
    if (requiresTenantLogin) {
      router.replace("/login?next=%2Ftenant%2Fstores");
      return;
    }
    if (requiresPasswordChange) {
      router.replace("/change-password?next=%2Ftenant%2Fstores");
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

  const landing = landingQuery.data;
  const isViewer = Boolean(landing?.is_corporation_viewer);
  const managementHref =
    landing?.is_corporation_admin || isViewer
      ? "/tenant"
      : landing?.admin_tier === "store_admin"
        ? "/tenant/manage/stores"
        : null;

  return (
    <TenantWorkShell
      title="店舗一覧"
      roleBadges={isViewer ? [{ label: "法人一般者（閲覧専用）", tone: "neutral" }] : []}
      managementHref={managementHref}
      showLogout={Boolean(user && user.affiliation_type === "tenant")}
      isLoggingOut={logout.isPending}
      onLogout={() => {
        setIsLoggingOut(true);
        logout.mutate(undefined, { onError: () => setIsLoggingOut(false) });
      }}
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
      ) : landingQuery.isLoading ? (
        <Spinner size="lg" label="店舗一覧を読み込み中…" showLabel />
      ) : landingQuery.errorMessage ? (
        <Alert tone="error">{landingQuery.errorMessage}</Alert>
      ) : landing ? (
        landing.stores.length === 0 ? (
          <section aria-label="利用可能店舗なし" {...stylex.props(s.emptyBox)}>
            <Alert tone="info">
              {landing.is_corporation_admin || landing.is_corporation_viewer
                ? "利用可能な店舗はありません。"
                : "利用可能な店舗がありません（管理者に権限設定を依頼してください）"}
            </Alert>
          </section>
        ) : (
          <section aria-labelledby="store-list-heading" {...stylex.props(s.section)}>
            <h2 id="store-list-heading">利用可能な店舗</h2>
            <TenantStoreCards stores={landing.stores} />
          </section>
        )
      ) : null}
    </TenantWorkShell>
  );
}
