"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { fetchTenantStoreDetail, STORE_OPERATION_LABELS, STORE_STATUS_LABELS } from "./api";
import { CarePersonalSettingsPanel } from "./CarePersonalSettingsPanel";
import { CareSettingsPanel } from "./CareSettingsPanel";
import { tenantHomeStyles as s } from "./TenantHome.styles";

/** 店舗詳細画面コンテナ。サーバー側アクセス判定が拒否の場合は保護データを表示しない。 */
export function TenantStoreDetailContainer({ storeId }: { storeId: string }) {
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
  const detailQuery = useAppQuery({
    queryKey: ["tenant", "stores", "detail", storeId, user?.id ?? ""],
    queryFn: ({ signal }) => fetchTenantStoreDetail(storeId, signal),
    enabled: Boolean(
      user && user.affiliation_type === "tenant" && user.tenant_id && !user.must_change_password,
    ),
    retry: false,
  });

  useEffect(() => {
    if (logout.isPending || isLoggingOut) {
      return;
    }
    const nextPath = encodeURIComponent(`/tenant/stores/${storeId}`);
    if (session.isAuthError) {
      clearAuthCache();
      router.replace(`/login?next=${nextPath}`);
      return;
    }
    if (requiresTenantLogin) {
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
  ]);

  const detail = detailQuery.data;

  return (
    <main id="main-content" tabIndex={-1} {...stylex.props(s.page)}>
      <header {...stylex.props(s.header)}>
        <h1>{detail ? detail.name : "店舗画面"}</h1>
        {user && user.affiliation_type === "tenant" && (
          <div {...stylex.props(s.headerActions)}>
            <Link href="/tenant/stores" {...stylex.props(s.navLink)}>
              店舗一覧へ
            </Link>
            {detail &&
              (detail.is_corporation_admin ||
                detail.is_corporation_viewer ||
                detail.is_store_admin) && (
                <Link href="/tenant/staff" {...stylex.props(s.navLink)}>
                  スタッフ・権限管理
                </Link>
              )}
            <Button
              type="button"
              variant="outlined"
              disabled={logout.isPending}
              onClick={() => {
                setIsLoggingOut(true);
                logout.mutate(undefined, { onError: () => setIsLoggingOut(false) });
              }}
            >
              ログアウト
            </Button>
          </div>
        )}
      </header>

      {logout.errorMessage && <Alert tone="error">{logout.errorMessage}</Alert>}

      {requiresTenantLogin ? (
        <Spinner size="lg" label="ログイン画面に移動中…" showLabel />
      ) : !user ? (
        session.errorMessage ? (
          <Alert tone="error">{session.errorMessage}</Alert>
        ) : (
          <Spinner size="lg" label="認証情報を確認中…" showLabel />
        )
      ) : detailQuery.isLoading ? (
        <Spinner size="lg" label="店舗情報を確認中…" showLabel />
      ) : detailQuery.errorMessage ? (
        <section aria-label="アクセス拒否" {...stylex.props(s.emptyBox)}>
          <Alert tone="error">{detailQuery.errorMessage}</Alert>
          <div>
            <Link href="/tenant/stores" {...stylex.props(s.navLink)}>
              店舗一覧へ戻る
            </Link>
          </div>
        </section>
      ) : detail ? (
        <section aria-labelledby="store-status-heading" {...stylex.props(s.section)}>
          <h2 id="store-status-heading">店舗ステータス</h2>
          <div {...stylex.props(s.badgeRow)}>
            <Badge tone={detail.access_mode === "full" ? "success" : "neutral"}>
              {STORE_STATUS_LABELS[detail.business_status]}
            </Badge>
            {detail.access_mode === "read_only" && <Badge tone="neutral">閲覧専用</Badge>}
            {detail.is_corporation_admin && <Badge tone="neutral">法人管理者</Badge>}
            {detail.is_corporation_viewer && <Badge tone="neutral">法人一般者（閲覧専用）</Badge>}
            {detail.is_store_admin && <Badge tone="neutral">店舗管理者</Badge>}
          </div>
          {detail.access_mode === "read_only" && (
            <Alert tone="info">
              この店舗は閉店・休止店舗閲覧オプションにより閲覧専用で表示されています。記載・確定・設定変更などの編集操作は行えません。
            </Alert>
          )}
          <div {...stylex.props(s.card)}>
            <div {...stylex.props(s.cardInfo)}>
              <strong>この店舗での有効操作権限</strong>
              <p>
                {detail.permissions.length > 0
                  ? detail.permissions.map((op) => STORE_OPERATION_LABELS[op] ?? op).join("・")
                  : detail.is_corporation_admin
                    ? detail.can_edit
                      ? "法人管理者として管理可能（業務操作の個別付与なし）"
                      : "閲覧専用（法人管理者であっても編集不可）"
                    : detail.is_corporation_viewer
                      ? "法人一般者（閲覧専用・個別業務操作権限なし）"
                      : "個別業務権限なし（店舗管理者管理対象）"}
              </p>
            </div>
          </div>
        </section>
      ) : null}
      {!requiresTenantLogin &&
        !isLoggingOut &&
        !detailQuery.error &&
        detail?.access_mode === "full" &&
        (detail.is_corporation_admin ||
          (detail.is_store_admin && detail.permissions.includes("store_settings_manage"))) && (
          <CareSettingsPanel key={storeId} storeId={storeId} />
        )}
      {!requiresTenantLogin && !isLoggingOut && user?.affiliation_type === "tenant" && (
        <CarePersonalSettingsPanel />
      )}
    </main>
  );
}
