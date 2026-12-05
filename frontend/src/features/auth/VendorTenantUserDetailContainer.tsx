"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect } from "react";
import { fetchCorporationAt } from "@/features/corporations/api";
import { fetchVendorTenantUsers } from "@/features/staff/api";
import type { ManagementShellBreadcrumb } from "@/shared/components/management-shell/ManagementShell";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { useAuthLogout, useCurrentAuthUser } from "./useAuth";
import { vendorConsoleLayoutStyles as layout } from "./VendorConsoleLayout.styles";
import { VendorManagementShell } from "./VendorManagementShell";

/** ベンダー管理コンソール用ユーザー詳細骨格画面（3ルートからの到達経路別パンくず対応）。 */
export function VendorTenantUserDetailContainer({
  corporationId,
  staffId,
}: {
  corporationId: string;
  staffId: string;
}) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const from = searchParams.get("from") ?? "corporation";
  const storeId = searchParams.get("storeId");
  const storeName = searchParams.get("storeName");

  const session = useCurrentAuthUser();
  const logout = useAuthLogout(() => router.replace("/vendor/login"));
  const user = session.data;
  const isNonVendorUser = Boolean(user && user.affiliation_type !== "vendor");
  const requiresPasswordChange = Boolean(
    user?.affiliation_type === "vendor" && user.must_change_password,
  );
  const requiresLogin = session.isAuthError || (!session.isLoading && !session.error && !user);

  useEffect(() => {
    if (logout.isPending) return;
    if (requiresLogin || isNonVendorUser) {
      router.replace("/vendor/login");
      return;
    }
    if (requiresPasswordChange) {
      router.replace("/change-password?next=%2Fvendor%2Fcorporations");
    }
  }, [isNonVendorUser, logout.isPending, requiresLogin, requiresPasswordChange, router]);

  const corpQuery = useAppQuery({
    queryKey: ["vendor", "corporation", corporationId],
    queryFn: ({ signal }) => fetchCorporationAt(corporationId, {}, signal),
    enabled: Boolean(user && user.affiliation_type === "vendor" && !user.must_change_password),
    retry: false,
  });

  const usersQuery = useAppQuery({
    queryKey: ["vendor", "tenant-users", corporationId, staffId],
    queryFn: ({ signal }) => fetchVendorTenantUsers({ corporation_id: corporationId }, signal),
    enabled: Boolean(user && user.affiliation_type === "vendor" && !user.must_change_password),
    retry: false,
  });

  if (session.isLoading || requiresLogin || isNonVendorUser || requiresPasswordChange) {
    return (
      <div {...stylex.props(layout.page)}>
        <div {...stylex.props(layout.container)}>
          <Spinner size="lg" label="認証状態を確認中…" showLabel />
        </div>
      </div>
    );
  }

  if (session.error || !user) {
    return (
      <div {...stylex.props(layout.page)}>
        <div {...stylex.props(layout.container)}>
          <Alert tone="error">{session.errorMessage ?? "認証情報を取得できませんでした。"}</Alert>
        </div>
      </div>
    );
  }

  const target = usersQuery.data?.find((item) => item.staff_id === staffId) ?? null;
  const corpName = corpQuery.data?.name ?? target?.corporation_name ?? corporationId;
  const staffName = target ? `${target.family_name} ${target.given_name}` : "ユーザー詳細";

  const breadcrumbs: ManagementShellBreadcrumb[] =
    from === "search"
      ? [{ label: "法人ユーザー検索", href: "/vendor/tenant-users" }, { label: staffName }]
      : from === "store" && storeId
        ? [
            { label: "法人一覧", href: "/vendor/corporations" },
            {
              label: corpName,
              href: `/vendor/corporations/${encodeURIComponent(corporationId)}/edit`,
            },
            {
              label: storeName || "店舗詳細",
              href: `/vendor/stores/${encodeURIComponent(storeId)}/edit`,
            },
            { label: staffName },
          ]
        : [
            { label: "法人一覧", href: "/vendor/corporations" },
            {
              label: corpName,
              href: `/vendor/corporations/${encodeURIComponent(corporationId)}/edit`,
            },
            { label: staffName },
          ];

  return (
    <div data-vendor-console="">
      <VendorManagementShell
        title={staffName}
        activeSection={from === "search" ? "tenant-users" : "corporations"}
        breadcrumbs={breadcrumbs}
        currentUser={user}
        isLoggingOut={logout.isPending}
        onLogout={() => logout.mutate()}
      >
        <section aria-labelledby="vendor-user-detail-heading" {...stylex.props(layout.panel)}>
          <h2 id="vendor-user-detail-heading" {...stylex.props(layout.panelHeading)}>
            ユーザー概要
          </h2>
          {usersQuery.isLoading && <Spinner label="ユーザー情報を読み込み中…" showLabel />}
          {usersQuery.errorMessage && <Alert tone="error">{usersQuery.errorMessage}</Alert>}
          {!usersQuery.isLoading && !usersQuery.errorMessage && !target && (
            <Alert tone="error">対象のユーザーが見つかりませんでした。</Alert>
          )}
          {target && (
            <div>
              <p>
                氏名: {target.family_name} {target.given_name}
              </p>
              <p>ユーザーID: {target.login_id ?? "未設定"}</p>
              <p>
                所属法人: {target.corporation_name}（{target.corporation_key}）
              </p>
              <p>
                状態:{" "}
                <Badge tone={target.active ? "success" : "danger"}>
                  {target.active ? "有効" : "停止"}
                </Badge>
                {target.valid_until ? `（有効期限: ${target.valid_until}）` : ""}
              </p>
              {storeId && <p>到達元店舗: {storeName ? `${storeName}（${storeId}）` : storeId}</p>}
              <p>
                <Link href={`/vendor/corporations/${encodeURIComponent(corporationId)}/edit`}>
                  法人詳細へ戻る
                </Link>
              </p>
            </div>
          )}
        </section>
      </VendorManagementShell>
    </div>
  );
}
