"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { memo } from "react";
import type { ManagementShellBadge } from "@/shared/components/management-shell/ManagementShell";
import { Alert } from "@/shared/ui/alert/Alert";
import { Badge } from "@/shared/ui/badge/Badge";
import { Button } from "@/shared/ui/button/Button";
import { vendorConsoleHeaderStyles as s } from "./VendorConsoleHeader.styles";

export interface VendorConsoleHeaderProps {
  userDisplayName: string;
  userSubLabel: string;
  roleBadges: readonly ManagementShellBadge[];
  isLoggingOut: boolean;
  logoutErrorMessage: string | null;
  onDismissLogoutError: () => void;
  onLogout: () => void;
  sidebarCollapsed: boolean;
  navId: string;
  onToggleSidebar: () => void;
}

/**
 * ベンダーコンソール専用の常駐ヘッダー。
 * ページ固有タイトル・pathname・children を受け取らず memo 化することで、画面遷移や他画面操作時に再レンダリングさせない。
 */
export const VendorConsoleHeader = memo(function VendorConsoleHeaderView({
  userDisplayName,
  userSubLabel,
  roleBadges,
  isLoggingOut,
  logoutErrorMessage,
  onDismissLogoutError,
  onLogout,
  sidebarCollapsed,
  navId,
  onToggleSidebar,
}: VendorConsoleHeaderProps) {
  return (
    <header {...stylex.props(s.header)}>
      <div {...stylex.props(s.headerRow)}>
        <div {...stylex.props(s.headerLeft)}>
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
            <span {...stylex.props(s.vendorBadge)}>ベンダー管理</span>
            <Link href="/vendor/corporations" {...stylex.props(s.consoleTitle)}>
              システムベンダーコンソール
            </Link>
          </div>
        </div>

        <div {...stylex.props(s.headerRight)}>
          {roleBadges.length > 0 && (
            <div {...stylex.props(s.roleBadges)}>
              {roleBadges.map((badge) => (
                <Badge key={badge.label} tone={badge.tone ?? "neutral"}>
                  {badge.label}
                </Badge>
              ))}
            </div>
          )}
          <p {...stylex.props(s.userMeta)}>
            ログイン中: {userDisplayName}
            {userSubLabel ? `（${userSubLabel}）` : ""}
          </p>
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
