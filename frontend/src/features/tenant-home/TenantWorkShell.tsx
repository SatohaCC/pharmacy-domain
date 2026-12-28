"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import type { ReactNode } from "react";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { WorkShell, type WorkShellBadge } from "@/shared/components/work-shell/WorkShell";
import { Button } from "@/shared/ui/button/Button";
import { tenantHomeStyles as s } from "./TenantHome.styles";
import { TenantPageFrame } from "./TenantPageFrame";

export interface TenantWorkShellProps {
  title: string;
  roleBadges?: readonly WorkShellBadge[];
  showStoreSwitch?: boolean;
  managementHref?: string | null;
  showLogout?: boolean;
  isLoggingOut: boolean;
  onLogout: () => void;
  children: ReactNode;
}

const EMPTY_ROLE_BADGES: readonly WorkShellBadge[] = [];

/** 薬歴・店舗選択用の業務シェル（スリムヘッダーのみ・サイドメニューなし）。 */
export function TenantWorkShell({
  title,
  roleBadges = EMPTY_ROLE_BADGES,
  showStoreSwitch = false,
  managementHref = null,
  showLogout = true,
  isLoggingOut,
  onLogout,
  children,
}: TenantWorkShellProps) {
  const tenantConsole = useTenantConsoleContext();

  // 永続テナントレイアウト配下ではスリムヘッダー・main を上位シェルに委譲し、
  // このラッパーでは h1 見出しと本体のみを描画する。
  if (tenantConsole !== null) {
    return <TenantPageFrame title={title}>{children}</TenantPageFrame>;
  }

  return (
    <div data-tenant-console="">
      <WorkShell
        title={title}
        roleBadges={roleBadges}
        asMain
        headerActions={
          <>
            {showStoreSwitch && (
              <Link href="/tenant/stores" {...stylex.props(s.navLink)}>
                店舗一覧へ
              </Link>
            )}
            <Link href="/tenant/medication-history" {...stylex.props(s.navLink)}>
              薬歴業務
            </Link>
            <Link href="/tenant/patients" {...stylex.props(s.navLink)}>
              患者一覧
            </Link>
            <Link href="/tenant/professional-development" {...stylex.props(s.navLink)}>
              研修・資格実績
            </Link>
            {managementHref && (
              <Link href={managementHref} {...stylex.props(s.navLink)}>
                管理画面へ切替
              </Link>
            )}
            {showLogout && (
              <Button type="button" variant="outlined" disabled={isLoggingOut} onClick={onLogout}>
                {isLoggingOut ? "ログアウト中…" : "ログアウト"}
              </Button>
            )}
          </>
        }
      >
        {children}
      </WorkShell>
    </div>
  );
}
