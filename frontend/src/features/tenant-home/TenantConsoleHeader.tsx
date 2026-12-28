"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { memo } from "react";
import type { TenantAdminTier } from "@/features/auth/TenantConsoleContext";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { tenantConsoleHeaderStyles as s } from "./TenantConsoleHeader.styles";
import type { TenantShellMode } from "./tenantNav";

export interface TenantConsoleHeaderProps {
  mode: TenantShellMode;
  adminTier: TenantAdminTier;
  canOpenTraining: boolean;
  hasAccessibleStores: boolean;
  userDisplayName: string;
  userSubLabel: string;
  isLoggingOut: boolean;
  logoutErrorMessage: string | null;
  onDismissLogoutError: () => void;
  onLogout: () => void;
  sidebarCollapsed: boolean;
  navId: string;
  onToggleSidebar: () => void;
}

function renderRoleBadge(adminTier: TenantAdminTier) {
  switch (adminTier) {
    case "corporation_admin":
      return <Badge tone="success">法人管理者</Badge>;
    case "corporation_viewer":
      return <Badge tone="neutral">法人一般者（閲覧専用）</Badge>;
    case "store_admin":
      return <Badge tone="neutral">店舗管理者</Badge>;
    case "store_user":
      return null;
  }
}

/**
 * テナント永続レイアウト専用の常駐ヘッダー。
 * ページ固有タイトル・pathname・children を受け取らず memo 化することで、画面遷移や他画面操作時に再レンダリングさせない。
 */
export const TenantConsoleHeader = memo(function TenantConsoleHeaderView({
  mode,
  adminTier,
  canOpenTraining,
  hasAccessibleStores,
  userDisplayName,
  userSubLabel,
  isLoggingOut,
  logoutErrorMessage,
  onDismissLogoutError,
  onLogout,
  sidebarCollapsed,
  navId,
  onToggleSidebar,
}: TenantConsoleHeaderProps) {
  const isCorpScope = adminTier === "corporation_admin" || adminTier === "corporation_viewer";
  const managementHomeHref = isCorpScope ? "/tenant" : "/tenant/manage/stores";
  const canOpenManagement = adminTier !== "store_user";
  const roleBadge = renderRoleBadge(adminTier);

  return (
    <header {...stylex.props(s.header)}>
      <div {...stylex.props(s.headerRow)}>
        <div {...stylex.props(s.headerLeft)}>
          {mode === "management" ? (
            <>
              <Button
                type="button"
                variant="outlined"
                size="sm"
                aria-expanded={!sidebarCollapsed}
                aria-controls={sidebarCollapsed ? undefined : navId}
                aria-label={sidebarCollapsed ? "サイドメニューを開く" : "サイドメニューを閉じる"}
                onClick={onToggleSidebar}
              >
                {sidebarCollapsed ? "メニューを開く" : "メニューを閉じる"}
              </Button>
              <div {...stylex.props(s.identityGroup)}>
                <span {...stylex.props(s.scopeBadge)}>{isCorpScope ? "法人管理" : "店舗管理"}</span>
                <Link href={managementHomeHref} {...stylex.props(s.consoleTitle)}>
                  {isCorpScope ? "法人管理コンソール" : "店舗管理コンソール"}
                </Link>
              </div>
            </>
          ) : (
            <div {...stylex.props(s.identityGroup)}>
              <span {...stylex.props(s.scopeBadge)}>薬局業務</span>
              <Link href="/tenant/stores" {...stylex.props(s.consoleTitle)}>
                店舗ワークスペース
              </Link>
            </div>
          )}
        </div>

        <div {...stylex.props(s.headerRight)}>
          {roleBadge ? <div {...stylex.props(s.roleBadges)}>{roleBadge}</div> : null}
          <p {...stylex.props(s.userMeta)}>
            ログイン中: {userDisplayName}
            {userSubLabel ? `（${userSubLabel}）` : ""}
          </p>
          {mode === "management" ? (
            hasAccessibleStores ? (
              <Link href="/tenant/stores" {...stylex.props(s.navLink)}>
                業務画面へ切替
              </Link>
            ) : null
          ) : (
            <>
              <Link href="/tenant/stores" {...stylex.props(s.navLink)}>
                店舗一覧へ
              </Link>
              <Link href="/tenant/medication-history" {...stylex.props(s.navLink)}>
                薬歴業務
              </Link>
              <Link href="/tenant/patients" {...stylex.props(s.navLink)}>
                患者一覧
              </Link>
              {canOpenTraining ? (
                <Link href="/tenant/professional-development" {...stylex.props(s.navLink)}>
                  研修・資格実績
                </Link>
              ) : null}
              {canOpenManagement ? (
                <Link href={managementHomeHref} {...stylex.props(s.navLink)}>
                  管理画面へ切替
                </Link>
              ) : null}
            </>
          )}
          <Button
            type="button"
            variant="outlined"
            size="sm"
            onClick={onLogout}
            disabled={isLoggingOut}
          >
            {isLoggingOut ? "ログアウト中…" : "ログアウト"}
          </Button>
        </div>
      </div>

      {logoutErrorMessage ? (
        <Alert
          tone="error"
          role="alert"
          onDismiss={onDismissLogoutError}
          dismissLabel="ログアウトエラーを閉じる"
        >
          {logoutErrorMessage}
        </Alert>
      ) : null}
    </header>
  );
});
