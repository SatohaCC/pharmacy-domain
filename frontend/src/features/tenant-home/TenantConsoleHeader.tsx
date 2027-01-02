"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { memo, useState } from "react";
import { Badge } from "@/shared/ui/badge/Badge";
import { tenantConsoleHeaderStyles as s } from "./TenantConsoleHeader.styles";

export interface TenantConsoleHeaderProps {
  homeHref: string;
  patientHref: string | null;
  userDisplayName: string;
  currentStoreName: string | null;
  onLogout?: () => void;
  isLoggingOut?: boolean;
}

/** テナント共通ヘッダー。ルート情報ではなく表示内容だけを Props で受け取る。 */
export const TenantConsoleHeader = memo(function TenantConsoleHeaderView({
  homeHref,
  patientHref,
  userDisplayName,
  currentStoreName,
  onLogout,
  isLoggingOut,
}: TenantConsoleHeaderProps) {
  const [accountOpen, setAccountOpen] = useState(false);
  return (
    <header {...stylex.props(s.header)}>
      <div {...stylex.props(s.headerRow)}>
        <div {...stylex.props(s.headerLeft)}>
          <Link href={homeHref} {...stylex.props(s.navLink)}>
            トップページ
          </Link>
          {patientHref ? (
            <Link href={patientHref} {...stylex.props(s.navLink)}>
              患者一覧
            </Link>
          ) : (
            <span aria-disabled="true">患者一覧</span>
          )}
        </div>
        <div {...stylex.props(s.headerRight)}>
          <div>
            <button
              type="button"
              aria-expanded={accountOpen}
              onClick={() => setAccountOpen(!accountOpen)}
            >
              {userDisplayName}
            </button>
            {accountOpen && (
              <button type="button" onClick={onLogout} disabled={isLoggingOut}>
                {isLoggingOut ? "ログアウト中…" : "ログアウト"}
              </button>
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
