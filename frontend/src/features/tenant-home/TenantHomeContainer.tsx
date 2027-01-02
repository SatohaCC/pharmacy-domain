"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { fetchTenantStoresLanding, TENANT_LANDING_STALE_TIME } from "./api";
import { CarePersonalSettingsPanel } from "./CarePersonalSettingsPanel";
import { CareSettingsPanel } from "./CareSettingsPanel";
import { tenantHomeStyles as s } from "./TenantHome.styles";
import { TenantHomeActions } from "./TenantHomeActions";
import { TenantManagementShell } from "./TenantManagementShell";
import { TenantStoreCards } from "./TenantStoreCards";
import { TenantWorkShell } from "./TenantWorkShell";

/** 法人ログイン直後のランディングコンテナ。利用可能な店舗と権限に応じた導線を表示する。 */
export function TenantHomeContainer() {
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const tenantConsole = useTenantConsoleContext();
  const session = useCurrentAuthUser({ enabled: tenantConsole === null });
  const [localIsLoggingOut, setLocalIsLoggingOut] = useState(false);
  const logout = useAuthLogout(() => router.replace("/login"));
  const user = tenantConsole ? tenantConsole.currentUser : session.data;
  const isLoggingOut = tenantConsole ? tenantConsole.isLoggingOut : localIsLoggingOut;
  const requiresTenantLogin =
    tenantConsole === null &&
    (session.isAuthError ||
      Boolean(user && user.affiliation_type !== "tenant") ||
      (!session.isLoading && !session.error && !user));

  const requiresPasswordChange =
    tenantConsole === null &&
    Boolean(user && user.affiliation_type === "tenant" && user.must_change_password);
  const landingQuery = useAppQuery({
    queryKey: ["tenant", "stores", "landing", user?.id ?? ""],
    queryFn: ({ signal }) => fetchTenantStoresLanding(signal),
    enabled:
      !isLoggingOut &&
      Boolean(
        user && user.affiliation_type === "tenant" && user.tenant_id && !user.must_change_password,
      ),
    retry: false,
    staleTime: TENANT_LANDING_STALE_TIME,
  });

  const landing = landingQuery.data;
  const selectedStore = landing?.stores.find((store) => store.id === tenantConsole?.activeStoreId);
  const storeSettingsLink =
    selectedStore?.access_mode === "full" &&
    selectedStore.is_store_admin &&
    selectedStore.permissions.includes("store_settings_manage") ? (
      <Link
        href={`/tenant/stores/${encodeURIComponent(selectedStore.id)}/settings`}
        {...stylex.props(s.primaryLink)}
      >
        選択店舗の設定を開く
      </Link>
    ) : null;
  const isCorpViewer = Boolean(landing?.is_corporation_viewer);
  const isCorpScope = Boolean(landing && (landing.is_corporation_admin || isCorpViewer));
  useEffect(() => {
    if (logout.isPending || isLoggingOut) {
      return;
    }
    if (tenantConsole === null) {
      if (session.isAuthError) {
        clearAuthCache();
        router.replace("/login?next=%2Ftenant");
        return;
      }
      if (requiresTenantLogin) {
        router.replace("/login?next=%2Ftenant");
        return;
      }
      if (requiresPasswordChange) {
        router.replace("/change-password?next=%2Ftenant");
        return;
      }
    }
  }, [
    clearAuthCache,
    isLoggingOut,
    logout.isPending,
    requiresPasswordChange,
    requiresTenantLogin,
    router,
    session.isAuthError,
    tenantConsole,
  ]);

  const handleLogout = () => {
    if (tenantConsole) {
      tenantConsole.onLogout();
      return;
    }
    setLocalIsLoggingOut(true);
    logout.mutate(undefined, { onError: () => setLocalIsLoggingOut(false) });
  };

  if (landing && isCorpScope && user) {
    return (
      <TenantManagementShell
        title="法人ホーム"
        user={user}
        adminTier={landing.admin_tier}
        activeSection="home"
        breadcrumbs={[{ label: "管理ホーム" }]}
        showWorkSwitch={landing.stores.length > 0}
        isLoggingOut={isLoggingOut || logout.isPending}
        onLogout={handleLogout}
      >
        {logout.errorMessage && <Alert tone="error">{logout.errorMessage}</Alert>}
        {isCorpViewer && (
          <Alert tone="info">法人一般者（閲覧専用）として全店舗を閲覧しています。</Alert>
        )}
        <TenantHomeActions
          showLogout={tenantConsole === null}
          adminTier={landing.admin_tier}
          canOpenTraining={tenantConsole?.canOpenTraining ?? false}
          isLoggingOut={isLoggingOut || logout.isPending}
          onLogout={handleLogout}
        />
        {tenantConsole?.logoutErrorMessage && (
          <Alert
            tone="error"
            onDismiss={tenantConsole.onDismissLogoutError}
            dismissLabel="ログアウトエラーを閉じる"
          >
            {tenantConsole.logoutErrorMessage}
          </Alert>
        )}
        <section aria-labelledby="corp-admin-menu-heading" {...stylex.props(s.section)}>
          <h2 id="corp-admin-menu-heading">法人管理メニュー</h2>
          <div {...stylex.props(s.headerActions)}>
            <Link href="/tenant/corporation" {...stylex.props(s.primaryLink)}>
              自法人情報・関係を確認
            </Link>
            <Link href="/tenant/manage/stores" {...stylex.props(s.primaryLink)}>
              店舗管理を開く
            </Link>
            <Link href="/tenant/staff" {...stylex.props(s.primaryLink)}>
              スタッフ・権限管理を開く
            </Link>
            {!isCorpViewer && (
              <Link
                href="/tenant/corporation/terminal-certificates"
                {...stylex.props(s.primaryLink)}
              >
                端末証明書を管理
              </Link>
            )}
          </div>
        </section>
        {!isLoggingOut && isCorpScope && (
          <CareSettingsPanel storeId={null} readOnly={isCorpViewer} />
        )}
        {storeSettingsLink}
        <section aria-labelledby="corp-stores-heading" {...stylex.props(s.section)}>
          <h2 id="corp-stores-heading">利用可能な店舗一覧</h2>
          {landing.stores.length === 0 ? (
            <div {...stylex.props(s.emptyBox)}>
              <p>利用可能な店舗はありません。</p>
              <p>ベンダーによる店舗登録後にここから各店舗へ移動できます。</p>
            </div>
          ) : (
            <TenantStoreCards stores={landing.stores} />
          )}
        </section>
        {!isLoggingOut && !landingQuery.error && <CarePersonalSettingsPanel />}
      </TenantManagementShell>
    );
  }

  return (
    <TenantWorkShell
      title="店舗選択"
      managementHref={landing?.admin_tier === "store_admin" ? "/tenant/manage/stores" : null}
      showLogout={Boolean(user && user.affiliation_type === "tenant")}
      isLoggingOut={isLoggingOut || logout.isPending}
      onLogout={handleLogout}
    >
      {logout.errorMessage && <Alert tone="error">{logout.errorMessage}</Alert>}
      {tenantConsole?.logoutErrorMessage && (
        <Alert
          tone="error"
          onDismiss={tenantConsole.onDismissLogoutError}
          dismissLabel="ログアウトエラーを閉じる"
        >
          {tenantConsole.logoutErrorMessage}
        </Alert>
      )}
      {landing && (
        <TenantHomeActions
          showLogout={tenantConsole === null}
          adminTier={landing.admin_tier}
          canOpenTraining={tenantConsole?.canOpenTraining ?? false}
          isLoggingOut={isLoggingOut || logout.isPending}
          onLogout={handleLogout}
        />
      )}

      {requiresTenantLogin ? (
        <Spinner size="lg" label="ログイン画面に移動中…" showLabel />
      ) : !user ? (
        session.errorMessage ? (
          <Alert tone="error">{session.errorMessage}</Alert>
        ) : (
          <Spinner size="lg" label="認証情報を確認中…" showLabel />
        )
      ) : landingQuery.isLoading ? (
        <Spinner size="lg" label="利用可能な店舗を確認中…" showLabel />
      ) : landingQuery.errorMessage ? (
        <Alert tone="error">{landingQuery.errorMessage}</Alert>
      ) : landing ? (
        landing.stores.length === 0 ? (
          <section aria-label="利用可能店舗なし" {...stylex.props(s.emptyBox)}>
            <Alert tone="info">
              利用可能な店舗がありません（管理者に権限設定を依頼してください）
            </Alert>
          </section>
        ) : (
          <section aria-labelledby="accessible-stores-heading" {...stylex.props(s.section)}>
            <h2 id="accessible-stores-heading">利用可能な店舗一覧</h2>
            <TenantStoreCards stores={landing.stores} />
          </section>
        )
      ) : null}
      {storeSettingsLink}
      {landing && !requiresTenantLogin && !isLoggingOut && !landingQuery.error && (
        <CarePersonalSettingsPanel />
      )}
    </TenantWorkShell>
  );
}
