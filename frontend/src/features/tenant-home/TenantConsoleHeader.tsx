"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { memo } from "react";
import { Badge } from "@/shared/ui/badge/Badge";
import { tenantConsoleHeaderStyles as s } from "./TenantConsoleHeader.styles";

export interface TenantConsoleHeaderProps {
  homeHref: string;
  patientHref: string;
  userDisplayName: string;
  currentStoreName: string | null;
}

/** テナント共通ヘッダー。ルート情報ではなく表示内容だけを Props で受け取る。 */
export const TenantConsoleHeader = memo(function TenantConsoleHeaderView({
  homeHref,
  patientHref,
  userDisplayName,
  currentStoreName,
}: TenantConsoleHeaderProps) {
  return (
    <header {...stylex.props(s.header)}>
      <div {...stylex.props(s.headerRow)}>
        <div {...stylex.props(s.headerLeft)}>
          <Link href={homeHref} {...stylex.props(s.navLink)}>
            トップページ
          </Link>
          <Link href={patientHref} {...stylex.props(s.navLink)}>
            患者一覧
          </Link>
        </div>
        <div {...stylex.props(s.headerRight)}>
          <p {...stylex.props(s.userMeta)}>{userDisplayName}</p>
          <Badge tone="neutral">
            {currentStoreName ? `ログイン店舗: ${currentStoreName}` : "店舗未選択"}
          </Badge>
        </div>
      </div>
    </header>
  );
});
