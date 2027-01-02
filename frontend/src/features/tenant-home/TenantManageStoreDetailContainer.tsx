"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { fetchAccountsAccess } from "@/features/staff/api";
import { StoreAttendanceAndFtePanel } from "@/features/staff/StoreAttendanceAndFtePanel";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { Tabs } from "@/shared/ui/tabs/Tabs";
import { fetchTenantStoreDetail, STORE_STATUS_LABELS } from "./api";
import { CareSettingsPanel } from "./CareSettingsPanel";
import { isPlainPrimaryClick } from "./patientTabs";
import { tenantHomeStyles as s } from "./TenantHome.styles";
import { type TenantAdminTier, TenantManagementShell } from "./TenantManagementShell";
import { TenantPageFrame } from "./TenantPageFrame";

/** 法人・店舗管理コンソールの「店舗管理詳細」（店舗設定 / この店舗のユーザー）コンテナ。 */
export function TenantManageStoreDetailContainer({ storeId }: { storeId: string }) {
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

  const detailQuery = useAppQuery({
    queryKey: ["tenant", "stores", "manage-detail", storeId, user?.id ?? ""],
    queryFn: ({ signal }) => fetchTenantStoreDetail(storeId, signal),
    enabled:
      !isLoggingOut &&
      Boolean(
        user && user.affiliation_type === "tenant" && user.tenant_id && !user.must_change_password,
      ),
    retry: false,
  });

  const detail = detailQuery.data;
  const isViewer = Boolean(detail?.is_corporation_viewer);
  const isCorpAdmin = Boolean(detail?.is_corporation_admin);
  const isStoreAdmin = Boolean(detail?.is_store_admin);
  const canViewUsers = Boolean(detail && (isCorpAdmin || isViewer || isStoreAdmin));

  const accountsQuery = useAppQuery({
    queryKey: ["auth", "access", "accounts", user?.tenant_id ?? "", storeId],
    queryFn: ({ signal }) => fetchAccountsAccess(signal),
    enabled: canViewUsers && !isLoggingOut,
    retry: false,
  });

  useEffect(() => {
    if (tenantConsole !== null || logout.isPending || isLoggingOut) return;
    const nextPath = encodeURIComponent(`/tenant/manage/stores/${storeId}`);
    if (session.isAuthError || requiresTenantLogin) {
      if (session.isAuthError) clearAuthCache();
      router.replace(`/login?next=${nextPath}`);
      return;
    }
    if (requiresPasswordChange) {
      router.replace(`/change-password?next=${nextPath}`);
    }
  }, [
    clearAuthCache,
    isLoggingOut,
    logout.isPending,
    requiresPasswordChange,
    requiresTenantLogin,
    router,
    session.isAuthError,
    storeId,
    tenantConsole,
  ]);

  const FallbackTag = tenantConsole ? "div" : "main";
  const fallbackLandmarkProps = tenantConsole ? {} : { id: "main-content", tabIndex: -1 };

  if (requiresTenantLogin || !user || detailQuery.isLoading) {
    return (
      <FallbackTag {...fallbackLandmarkProps} {...stylex.props(s.page)}>
        <Spinner size="lg" label="店舗管理詳細を読み込み中…" showLabel />
      </FallbackTag>
    );
  }

  if (detailQuery.errorMessage || !detail) {
    return (
      <FallbackTag {...fallbackLandmarkProps} {...stylex.props(s.page)}>
        <Alert tone="error">
          {detailQuery.errorMessage ?? "店舗管理情報を取得できませんでした。"}
        </Alert>
        <Link href="/tenant/manage/stores" {...stylex.props(s.navLink)}>
          店舗管理へ戻る
        </Link>
      </FallbackTag>
    );
  }

  const adminTier: TenantAdminTier = isCorpAdmin
    ? "corporation_admin"
    : isViewer
      ? "corporation_viewer"
      : isStoreAdmin
        ? "store_admin"
        : "store_user";

  if (adminTier === "store_user") {
    const deniedContent = (
      <>
        <Alert tone="info">この店舗の店舗管理権限はありません。</Alert>
        <Link
          href={`/tenant/stores/${encodeURIComponent(storeId)}`}
          onClick={(event) => {
            if (!isPlainPrimaryClick(event)) return;
            const href = `/tenant/stores/${encodeURIComponent(storeId)}`;
            if (tenantConsole?.onRequestStoreSwitch) {
              const proceed = tenantConsole.onRequestStoreSwitch(storeId, href);
              if (!proceed) {
                event.preventDefault();
                return;
              }
            }
            tenantConsole?.onSelectStore(storeId);
          }}
          {...stylex.props(s.navLink)}
        >
          店舗業務画面へ戻る
        </Link>
      </>
    );
    if (tenantConsole !== null) {
      return <TenantPageFrame title="店舗管理詳細">{deniedContent}</TenantPageFrame>;
    }
    return (
      <main id="main-content" tabIndex={-1} {...stylex.props(s.page)}>
        {deniedContent}
      </main>
    );
  }

  const canEditStoreSettings =
    !isViewer &&
    detail.access_mode === "full" &&
    (isCorpAdmin || (isStoreAdmin && detail.permissions.includes("store_settings_manage")));

  const storeUsers = (accountsQuery.data ?? []).filter((account) => {
    if (account.managed_store_ids.includes(storeId)) return true;
    if (account.permissions.some((perm) => perm.store_id === storeId)) return true;
    if (account.affiliated_stores?.some((affiliated) => affiliated.id === storeId)) return true;
    return false;
  });

  const staffOptions = (() => {
    const source = storeUsers.length > 0 ? storeUsers : (accountsQuery.data ?? []);
    const seen = new Set<string>();
    const options: Array<{ staffId: string; displayName: string }> = [];
    for (const account of source) {
      if (!account.staff_id || seen.has(account.staff_id)) continue;
      seen.add(account.staff_id);
      const displayName =
        account.family_name && account.given_name
          ? `${account.family_name} ${account.given_name}`
          : (account.login_id ?? account.user_id);
      options.push({ staffId: account.staff_id, displayName });
    }
    return options;
  })();

  const breadcrumbs =
    isCorpAdmin || isViewer
      ? [
          { label: "管理ホーム", href: "/tenant" },
          { label: "店舗管理", href: "/tenant/manage/stores" },
          { label: detail.name },
        ]
      : [{ label: "店舗管理", href: "/tenant/manage/stores" }, { label: detail.name }];

  return (
    <TenantManagementShell
      title={`${detail.name}（店舗管理）`}
      user={user}
      adminTier={adminTier}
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
      <div {...stylex.props(s.badgeRow)}>
        <Badge tone={detail.access_mode === "full" ? "success" : "neutral"}>
          {STORE_STATUS_LABELS[detail.business_status]}
        </Badge>
        {isViewer && <Badge tone="neutral">閲覧専用</Badge>}
      </div>

      <Tabs
        aria-label="店舗管理セクション"
        defaultValue="settings"
        variant="primary"
        items={[
          {
            value: "settings",
            label: "店舗設定",
            content: (
              <div {...stylex.props(s.section)}>
                {isViewer ? (
                  <>
                    <Alert tone="info">
                      法人一般者（閲覧専用）のため、この店舗の設定変更は行えません。
                    </Alert>
                    <CareSettingsPanel key={storeId} storeId={storeId} readOnly />
                  </>
                ) : !canEditStoreSettings ? (
                  <Alert tone="info">
                    この店舗の設定変更権限がありません（閲覧のみ、または閉店・休止店舗です）。
                  </Alert>
                ) : (
                  <CareSettingsPanel key={storeId} storeId={storeId} />
                )}
              </div>
            ),
          },
          {
            value: "users",
            label: "この店舗のユーザー",
            content: (
              <div {...stylex.props(s.section)}>
                {accountsQuery.isLoading && <Spinner label="ユーザー一覧を読み込み中…" showLabel />}
                {accountsQuery.errorMessage && (
                  <Alert tone="error">{accountsQuery.errorMessage}</Alert>
                )}
                {!accountsQuery.isLoading && storeUsers.length === 0 && (
                  <p>この店舗に所属・権限を持つユーザーはいません。</p>
                )}
                {storeUsers.length > 0 && (
                  <ul {...stylex.props(s.list)}>
                    {storeUsers.map((account) => {
                      const fullName =
                        account.family_name && account.given_name
                          ? `${account.family_name} ${account.given_name}`
                          : (account.login_id ?? account.user_id);
                      return (
                        <li key={account.user_id} {...stylex.props(s.card)}>
                          <div {...stylex.props(s.cardInfo)}>
                            <strong>{fullName}</strong>
                            <span>
                              {account.login_id ? `ID: ${account.login_id}` : ""}
                              {account.job_title_name ? ` / ${account.job_title_name}` : ""}
                            </span>
                          </div>
                          <Link
                            href={`/tenant/staff/${encodeURIComponent(account.user_id)}?from=store&storeId=${encodeURIComponent(storeId)}&storeName=${encodeURIComponent(detail.name)}`}
                          >
                            詳細を開く
                          </Link>
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>
            ),
          },
          ...(isCorpAdmin || isViewer
            ? [
                {
                  value: "attendance",
                  label: "シフト・勤務実績・FTE",
                  content: (
                    <StoreAttendanceAndFtePanel
                      key={storeId}
                      storeId={storeId}
                      storeName={detail.name}
                      readOnly={isViewer}
                      staffOptions={staffOptions}
                    />
                  ),
                },
              ]
            : []),
        ]}
      />
    </TenantManagementShell>
  );
}
