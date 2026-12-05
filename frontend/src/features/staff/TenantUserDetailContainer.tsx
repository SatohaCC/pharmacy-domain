"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { TenantManagementShell } from "@/features/tenant-home/TenantManagementShell";
import type { ManagementShellBreadcrumb } from "@/shared/components/management-shell/ManagementShell";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { fetchAccountAccess, fetchMyAccess } from "./api";
import { staffStyles as s } from "./StaffWorkspace.styles";

/** 法人・店舗管理コンソール用ユーザー詳細骨格画面（#283 で 2ペイン編集UIを接続する前提骨格）。 */
export function TenantUserDetailContainer({ userId }: { userId: string }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const from = searchParams.get("from") ?? "users";
  const storeId = searchParams.get("storeId");
  const storeName = searchParams.get("storeName");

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

  const myAccess = useAppQuery({
    queryKey: ["auth", "access", "me", user?.id ?? ""],
    queryFn: ({ signal }) => fetchMyAccess(signal),
    enabled: Boolean(
      user && user.affiliation_type === "tenant" && user.tenant_id && !user.must_change_password,
    ),
    retry: false,
  });

  const targetAccess = useAppQuery({
    queryKey: ["auth", "access", "account", user?.tenant_id ?? "", userId],
    queryFn: ({ signal }) => fetchAccountAccess(userId, signal),
    enabled: Boolean(myAccess.data && myAccess.data.admin_tier !== "store_user" && !isLoggingOut),
    retry: false,
  });

  useEffect(() => {
    if (logout.isPending || isLoggingOut) return;
    const nextPath = encodeURIComponent(`/tenant/staff/${userId}`);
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
    userId,
  ]);

  if (requiresTenantLogin || !user || myAccess.isLoading) {
    return (
      <main id="main-content" tabIndex={-1} {...stylex.props(s.page)}>
        <Spinner size="lg" label="ユーザー詳細を読み込み中…" showLabel />
      </main>
    );
  }

  if (myAccess.errorMessage || !myAccess.data) {
    return (
      <main id="main-content" tabIndex={-1} {...stylex.props(s.page)}>
        <Alert tone="error">{myAccess.errorMessage ?? "権限情報を取得できませんでした。"}</Alert>
      </main>
    );
  }

  const adminTier = myAccess.data.admin_tier;
  if (adminTier === "store_user") {
    return (
      <main id="main-content" tabIndex={-1} {...stylex.props(s.page)}>
        <Alert tone="info">ユーザー詳細の閲覧には法人管理者または店舗管理者権限が必要です。</Alert>
      </main>
    );
  }

  const target = targetAccess.data;
  const targetName =
    target?.family_name && target?.given_name
      ? `${target.family_name} ${target.given_name}`
      : (target?.login_id ?? "ユーザー詳細");

  const isCorpScope = adminTier === "corporation_admin" || adminTier === "corporation_viewer";
  const breadcrumbs: ManagementShellBreadcrumb[] =
    from === "store" && storeId
      ? [
          ...(isCorpScope ? [{ label: "管理ホーム", href: "/tenant" }] : []),
          { label: "店舗管理", href: "/tenant/manage/stores" },
          {
            label: storeName || "店舗詳細",
            href: `/tenant/manage/stores/${encodeURIComponent(storeId)}`,
          },
          { label: targetName },
        ]
      : [
          ...(isCorpScope ? [{ label: "管理ホーム", href: "/tenant" }] : []),
          { label: "全社ユーザー管理", href: "/tenant/staff" },
          { label: targetName },
        ];

  return (
    <TenantManagementShell
      title={targetName}
      user={user}
      adminTier={adminTier}
      activeSection={from === "store" ? "stores" : "staff"}
      breadcrumbs={breadcrumbs}
      isLoggingOut={logout.isPending}
      onLogout={() => {
        setIsLoggingOut(true);
        logout.mutate(undefined, { onError: () => setIsLoggingOut(false) });
      }}
    >
      {adminTier === "corporation_viewer" && (
        <Alert tone="info">法人一般者（閲覧専用）のため、ユーザー情報の変更は行えません。</Alert>
      )}
      {targetAccess.isLoading && <Spinner label="対象ユーザー情報を読み込み中…" showLabel />}
      {targetAccess.errorMessage && <Alert tone="error">{targetAccess.errorMessage}</Alert>}
      {target && (
        <section aria-labelledby="tenant-user-detail-heading">
          <h2 id="tenant-user-detail-heading">ユーザー基本情報</h2>
          <p>
            氏名: {targetName} / ユーザーID: {target.login_id ?? "未設定"}
          </p>
          <p>
            状態:{" "}
            <Badge tone={target.active ? "success" : "danger"}>
              {target.active ? "利用中" : "利用停止"}
            </Badge>
            {target.job_title_name ? ` / 職種: ${target.job_title_name}` : ""}
          </p>
          {storeId && <p>到達元店舗: {storeName ? `${storeName}（${storeId}）` : storeId}</p>}
          <p>
            {from === "store" && storeId ? (
              <Link href={`/tenant/manage/stores/${encodeURIComponent(storeId)}`}>
                {storeName ? `${storeName}の管理へ戻る` : "店舗管理詳細へ戻る"}
              </Link>
            ) : (
              <Link href="/tenant/staff">全社ユーザー管理へ戻る</Link>
            )}
          </p>
        </section>
      )}
    </TenantManagementShell>
  );
}
