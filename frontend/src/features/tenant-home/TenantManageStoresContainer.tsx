"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { fetchTenantStoresLanding, STORE_STATUS_LABELS, TENANT_LANDING_STALE_TIME } from "./api";
import { isPlainPrimaryClick } from "./patientTabs";
import { tenantHomeStyles as s } from "./TenantHome.styles";
import { TenantManagementShell } from "./TenantManagementShell";
import { TenantPageFrame } from "./TenantPageFrame";

/** 法人・店舗管理コンソールの「店舗管理」一覧コンテナ。 */
export function TenantManageStoresContainer() {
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

  useEffect(() => {
    if (tenantConsole !== null || logout.isPending || isLoggingOut) return;
    if (session.isAuthError || requiresTenantLogin) {
      if (session.isAuthError) clearAuthCache();
      router.replace("/login?next=%2Ftenant%2Fmanage%2Fstores");
      return;
    }
    if (requiresPasswordChange) {
      router.replace("/change-password?next=%2Ftenant%2Fmanage%2Fstores");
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

  const FallbackTag = tenantConsole ? "div" : "main";
  const fallbackLandmarkProps = tenantConsole ? {} : { id: "main-content", tabIndex: -1 };

  if (requiresTenantLogin || !user || landingQuery.isLoading) {
    return (
      <FallbackTag {...fallbackLandmarkProps} {...stylex.props(s.page)}>
        <Spinner size="lg" label="店舗管理情報を読み込み中…" showLabel />
      </FallbackTag>
    );
  }

  if (landingQuery.errorMessage || !landingQuery.data) {
    return (
      <FallbackTag {...fallbackLandmarkProps} {...stylex.props(s.page)}>
        <Alert tone="error">
          {landingQuery.errorMessage ?? "店舗情報を取得できませんでした。"}
        </Alert>
      </FallbackTag>
    );
  }

  const landing = landingQuery.data;
  const isViewer = landing.is_corporation_viewer || landing.admin_tier === "corporation_viewer";
  const isCorpAdmin = landing.is_corporation_admin;
  const isStoreAdmin = landing.admin_tier === "store_admin";

  if (!isCorpAdmin && !isViewer && !isStoreAdmin) {
    const deniedContent = (
      <>
        <Alert tone="info">店舗管理には法人管理者または店舗管理者権限が必要です。</Alert>
        <Link href="/tenant/stores" {...stylex.props(s.navLink)}>
          業務画面へ戻る
        </Link>
      </>
    );
    if (tenantConsole !== null) {
      return <TenantPageFrame title="店舗管理">{deniedContent}</TenantPageFrame>;
    }
    return (
      <main id="main-content" tabIndex={-1} {...stylex.props(s.page)}>
        {deniedContent}
      </main>
    );
  }

  const breadcrumbs =
    isCorpAdmin || isViewer
      ? [{ label: "管理ホーム", href: "/tenant" }, { label: "店舗管理" }]
      : [{ label: "店舗管理" }];

  return (
    <TenantManagementShell
      title="店舗管理"
      user={user}
      adminTier={landing.admin_tier}
      activeSection="stores"
      breadcrumbs={breadcrumbs}
      isLoggingOut={isLoggingOut || logout.isPending}
      onLogout={() => {
        if (tenantConsole) {
          tenantConsole.onLogout();
          return;
        }
        setLocalIsLoggingOut(true);
        logout.mutate(undefined, { onError: () => setLocalIsLoggingOut(false) });
      }}
    >
      {logout.errorMessage && <Alert tone="error">{logout.errorMessage}</Alert>}
      {isViewer && (
        <Alert tone="info">
          法人一般者（閲覧専用）として閲覧しています。店舗設定やユーザー権限の変更は行えません。
        </Alert>
      )}
      <section aria-labelledby="manage-stores-heading" {...stylex.props(s.section)}>
        <h2 id="manage-stores-heading">管理対象店舗一覧</h2>
        {landing.stores.length === 0 ? (
          <Alert tone="info">表示できる店舗はありません。</Alert>
        ) : (
          <ul {...stylex.props(s.list)}>
            {landing.stores.map((store) => {
              const editable =
                store.access_mode === "full" &&
                (isCorpAdmin || (isStoreAdmin && store.is_store_admin));
              return (
                <li key={store.id} {...stylex.props(s.card)}>
                  <div {...stylex.props(s.cardInfo)}>
                    <strong>{store.pharmacy_name ?? store.name}</strong>
                    <div {...stylex.props(s.badgeRow)}>
                      <Badge tone={store.access_mode === "full" ? "success" : "neutral"}>
                        {STORE_STATUS_LABELS[store.business_status]}
                      </Badge>
                      {isViewer && <Badge tone="neutral">閲覧専用</Badge>}
                      {isStoreAdmin && !isCorpAdmin && (
                        <Badge tone={editable ? "success" : "neutral"}>
                          {editable ? "管理対象（編集可）" : "管理対象外（閲覧のみ）"}
                        </Badge>
                      )}
                    </div>
                  </div>
                  {isCorpAdmin || isViewer || store.is_store_admin ? (
                    <Link href={`/tenant/manage/stores/${encodeURIComponent(store.id)}`}>
                      店舗管理を開く
                    </Link>
                  ) : (
                    <Link
                      href={`/tenant/stores/${encodeURIComponent(store.id)}`}
                      onClick={(event) => {
                        if (!isPlainPrimaryClick(event)) return;
                        const href = `/tenant/stores/${encodeURIComponent(store.id)}`;
                        if (tenantConsole?.onRequestStoreSwitch) {
                          const proceed = tenantConsole.onRequestStoreSwitch(store.id, href);
                          if (!proceed) {
                            event.preventDefault();
                            return;
                          }
                        }
                        tenantConsole?.onSelectStore(store.id);
                      }}
                    >
                      業務画面を開く
                    </Link>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </TenantManagementShell>
  );
}
