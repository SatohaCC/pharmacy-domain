"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { memo, type ReactNode, useState } from "react";
import { Badge } from "@/shared/ui/badge/Badge";
import { extractPathnameFromHref, isPlainPrimaryClick } from "./patientTabs";
import { tenantConsoleHeaderStyles as s } from "./TenantConsoleHeader.styles";

export interface TenantConsoleHeaderProps {
  homeHref: string;
  patientHref: string | null;
  userDisplayName: string;
  currentStoreName: string | null;
  compact?: boolean;
  patientTabs?: ReactNode;
  onLogout?: () => void;
  onNavigate?: (pathname: string) => void;
  isLoggingOut?: boolean;
}

/** テナント共通ヘッダー。ルート情報ではなく表示内容だけを Props で受け取る。 */
export const TenantConsoleHeader = memo(function TenantConsoleHeaderView({
  homeHref,
  patientHref,
  userDisplayName,
  currentStoreName,
  compact = false,
  patientTabs,
  onLogout,
  onNavigate,
  isLoggingOut,
}: TenantConsoleHeaderProps) {
  const [accountOpen, setAccountOpen] = useState(false);
  return (
    <header
      data-header-density={compact ? "compact" : "default"}
      {...stylex.props(s.header, compact && s.headerCompact)}
    >
      <div {...stylex.props(s.headerRow)}>
        <div {...stylex.props(s.headerLeft)}>
          <Link
            href={homeHref}
            onClick={(event) => {
              if (isPlainPrimaryClick(event)) {
                onNavigate?.(extractPathnameFromHref(homeHref));
              }
            }}
            {...stylex.props(s.navLink)}
          >
            トップページ
          </Link>
          {patientHref ? (
            <Link
              href={patientHref}
              onClick={(event) => {
                if (isPlainPrimaryClick(event)) {
                  onNavigate?.(extractPathnameFromHref(patientHref));
                }
              }}
              {...stylex.props(s.navLink)}
            >
              患者一覧
            </Link>
          ) : (
            <span aria-disabled="true" {...stylex.props(s.navLinkDisabled)}>
              患者一覧
            </span>
          )}
          {patientTabs && (
            <>
              <span aria-hidden="true" {...stylex.props(s.tabsDivider)} />
              {patientTabs}
            </>
          )}
        </div>
        <div {...stylex.props(s.headerRight)}>
          <div {...stylex.props(s.accountContainer)}>
            <button
              type="button"
              aria-expanded={accountOpen}
              onClick={() => setAccountOpen(!accountOpen)}
              {...stylex.props(s.accountTrigger)}
            >
              {userDisplayName}
            </button>
            {accountOpen && (
              <div {...stylex.props(s.accountMenu)}>
                <button
                  type="button"
                  onClick={onLogout}
                  disabled={isLoggingOut}
                  {...stylex.props(s.accountMenuItem)}
                >
                  {isLoggingOut ? "ログアウト中…" : "ログアウト"}
                </button>
              </div>
            )}
          </div>
          <Badge tone="neutral">
            {currentStoreName ? `ログイン店舗: ${currentStoreName}` : "店舗未選択"}
          </Badge>
        </div>
      </div>
    </header>
  );
});
