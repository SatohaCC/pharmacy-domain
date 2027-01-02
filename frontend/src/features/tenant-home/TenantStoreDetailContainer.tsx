"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { fetchMyAccess } from "@/features/staff/api";
import { formatBusinessDateInTokyo } from "@/shared/lib/date/businessDate";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import {
  fetchTenantStoreDetail,
  STORE_OPERATION_LABELS,
  STORE_STATUS_LABELS,
  saveTenantStoreVisit,
} from "./api";
import { CarePersonalSettingsPanel } from "./CarePersonalSettingsPanel";
import { CareSettingsPanel } from "./CareSettingsPanel";
import { StoreSettingsPanel } from "./StoreSettingsContainer";
import { tenantHomeStyles as s } from "./TenantHome.styles";
import { TenantWorkShell } from "./TenantWorkShell";

function revealSettings(sectionId: string) {
  const panel = document.getElementById(sectionId)?.querySelector("details");
  if (!panel) return;
  panel.open = true;
  panel.querySelector("summary")?.focus();
}

/** 店舗詳細画面コンテナ（業務シェル）。サーバー側アクセス判定が拒否の場合は保護データを表示しない。 */
export function TenantStoreDetailContainer({ storeId }: { storeId: string }) {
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
    queryKey: ["tenant", "stores", "detail", storeId, user?.id ?? ""],
    queryFn: ({ signal }) => fetchTenantStoreDetail(storeId, signal),
    enabled:
      !isLoggingOut &&
      Boolean(
        user && user.affiliation_type === "tenant" && user.tenant_id && !user.must_change_password,
      ),
    retry: false,
  });

  useEffect(() => {
    if (tenantConsole !== null || logout.isPending || isLoggingOut) {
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
    tenantConsole,
  ]);

  const detail = detailQuery.error ? null : detailQuery.data;
  const isFullAccess = detail?.access_mode === "full" && !detail.is_corporation_viewer;
  const myAccess = useAppQuery({
    queryKey: ["auth", "access", "me", user?.id ?? ""],
    queryFn: ({ signal }) => fetchMyAccess(signal),
    staleTime: Number.POSITIVE_INFINITY,
    enabled: isFullAccess && !isLoggingOut && !requiresTenantLogin && !requiresPasswordChange,
    retry: false,
  });

  const businessDate = formatBusinessDateInTokyo();
  const canChangePersonalSettings =
    isFullAccess &&
    !myAccess.error &&
    myAccess.data?.permissions.some(
      (permission) =>
        permission.operation === "personal_settings_manage" &&
        permission.target_scope === "self" &&
        (!permission.valid_from || permission.valid_from <= businessDate) &&
        (!permission.valid_to || permission.valid_to >= businessDate),
    );
  const canOpenTraining = isFullAccess && !myAccess.error && Boolean(myAccess.data?.staff_id);
  const canChangeStoreSettings =
    isFullAccess &&
    (detail.is_corporation_admin ||
      (detail.is_store_admin && detail.permissions.includes("store_settings_manage")));
  const canOpenStoreManagement =
    detail !== null &&
    detail.business_status !== "closed" &&
    detail.business_status !== "suspended" &&
    (detail.is_corporation_admin || detail.is_corporation_viewer || detail.is_store_admin);
  const visitedStoreId =
    user &&
    !requiresTenantLogin &&
    !requiresPasswordChange &&
    !isLoggingOut &&
    !detailQuery.error &&
    detail &&
    !detail.is_corporation_admin &&
    !detail.is_corporation_viewer
      ? detail.id
      : undefined;
  const visitorId = user?.id;
  useEffect(() => {
    if (visitorId && visitedStoreId === storeId) {
      void saveTenantStoreVisit(storeId).catch(() => {
        // 記録に失敗しても、すでに許可された店舗の閲覧は継続できる。
      });
    }
  }, [storeId, visitedStoreId, visitorId]);

  const managementHref =
    detail?.is_corporation_admin || detail?.is_corporation_viewer
      ? "/tenant"
      : detail?.is_store_admin
        ? `/tenant/manage/stores/${encodeURIComponent(storeId)}`
        : null;

  return (
    <TenantWorkShell
      title={detail ? (detail.pharmacy_name ?? detail.name) : "店舗画面"}
      roleBadges={
        detail?.is_corporation_viewer ? [{ label: "法人一般者（閲覧専用）", tone: "neutral" }] : []
      }
      showStoreSwitch={Boolean(user && user.affiliation_type === "tenant")}
      managementHref={managementHref}
      showLogout={Boolean(user && user.affiliation_type === "tenant")}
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
      {!requiresTenantLogin && !requiresPasswordChange && !isLoggingOut && detail && (
        <section aria-labelledby="store-actions-heading" {...stylex.props(s.section)}>
          <h2 id="store-actions-heading">店舗業務</h2>
          <ul {...stylex.props(s.actionGrid)}>
            {detail.permissions.includes("medication_history_read") && (
              <li {...stylex.props(s.actionCard)}>
                <h3>患者一覧</h3>
                <Link
                  href={`/tenant/patients?storeId=${encodeURIComponent(storeId)}`}
                  {...stylex.props(s.navLink)}
                >
                  患者一覧を開く
                </Link>
              </li>
            )}
            {canOpenTraining && (
              <li {...stylex.props(s.actionCard)}>
                <h3>研修・資格実績</h3>
                <Link href="/tenant/professional-development" {...stylex.props(s.navLink)}>
                  研修・資格実績を開く
                </Link>
              </li>
            )}
            {canOpenStoreManagement && (
              <li {...stylex.props(s.actionCard)}>
                <h3>店舗管理</h3>
                <Link
                  href={`/tenant/manage/stores/${encodeURIComponent(storeId)}`}
                  {...stylex.props(s.navLink)}
                >
                  店舗管理を開く
                </Link>
              </li>
            )}
            {isFullAccess &&
              detail.is_store_admin &&
              detail.permissions.includes("store_settings_manage") && (
                <li {...stylex.props(s.actionCard)}>
                  <h3>店舗設定</h3>
                  <Link
                    href={`/tenant/stores/${encodeURIComponent(storeId)}/settings`}
                    {...stylex.props(s.navLink)}
                  >
                    店舗設定を開く
                  </Link>
                </li>
              )}
            {(canChangeStoreSettings || canChangePersonalSettings) && (
              <li {...stylex.props(s.actionCard)}>
                <h3>設定</h3>
                {canChangeStoreSettings && (
                  <Button
                    type="button"
                    variant="outlined"
                    aria-controls="store-care-settings"
                    onClick={() => revealSettings("store-care-settings")}
                  >
                    店舗の薬歴設定を開く
                  </Button>
                )}
                {canChangePersonalSettings && (
                  <Button
                    type="button"
                    variant="outlined"
                    aria-controls="personal-care-settings"
                    onClick={() => revealSettings("personal-care-settings")}
                  >
                    薬歴の個人設定を開く
                  </Button>
                )}
              </li>
            )}
          </ul>
        </section>
      )}
      {!isLoggingOut && canChangeStoreSettings && (
        <section
          id="store-settings"
          tabIndex={-1}
          aria-labelledby="store-settings-heading"
          {...stylex.props(s.settingsPanel)}
        >
          <h2 id="store-settings-heading">店舗設定</h2>
          <StoreSettingsPanel storeId={storeId} />
        </section>
      )}
      {!isLoggingOut && canChangeStoreSettings && (
        <div id="store-care-settings" tabIndex={-1}>
          <CareSettingsPanel key={storeId} storeId={storeId} />
        </div>
      )}
      {!isLoggingOut && canChangePersonalSettings && (
        <div id="personal-care-settings" tabIndex={-1}>
          <CarePersonalSettingsPanel />
        </div>
      )}
    </TenantWorkShell>
  );
}
