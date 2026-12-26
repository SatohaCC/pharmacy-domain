"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import type { ReactNode } from "react";
import type { AuthUser } from "@/features/auth/schemas";
import {
  type TenantAdminTier,
  useTenantConsoleContext,
} from "@/features/auth/TenantConsoleContext";
import {
  ManagementShell,
  type ManagementShellBadge,
  type ManagementShellBreadcrumb,
} from "@/shared/components/management-shell/ManagementShell";
import { Button } from "@/shared/ui/button/Button";
import { tenantHomeStyles as s } from "./TenantHome.styles";
import { TenantPageFrame } from "./TenantPageFrame";
import { TenantWorkShell } from "./TenantWorkShell";
import { buildTenantManagementNavItems, type TenantManagementSection } from "./tenantNav";

export type { TenantAdminTier } from "@/features/auth/TenantConsoleContext";
export type { TenantManagementSection } from "./tenantNav";

export interface TenantManagementShellProps {
  title: string;
  user: AuthUser;
  adminTier: TenantAdminTier;
  activeSection: TenantManagementSection;
  breadcrumbs?: readonly ManagementShellBreadcrumb[];
  showWorkSwitch?: boolean;
  isLoggingOut: boolean;
  onLogout: () => void;
  children: ReactNode;
}

const EMPTY_BREADCRUMBS: readonly ManagementShellBreadcrumb[] = [];

/** 法人・店舗管理コンソール共通の管理シェル（左サイドメニュー＋パンくず＋業務画面切替）。 */
export function TenantManagementShell({
  title,
  user,
  adminTier,
  activeSection,
  breadcrumbs = EMPTY_BREADCRUMBS,
  showWorkSwitch = true,
  isLoggingOut,
  onLogout,
  children,
}: TenantManagementShellProps) {
  const tenantConsole = useTenantConsoleContext();

  // 永続テナントレイアウト配下ではヘッダー・左サイドバー・main を上位シェルに委譲し、
  // このラッパーではパンくずリスト・h1 見出し・本体のみを描画する。
  if (tenantConsole !== null) {
    return (
      <TenantPageFrame title={title} breadcrumbs={breadcrumbs}>
        {children}
      </TenantPageFrame>
    );
  }

  const isCorpScope = adminTier === "corporation_admin" || adminTier === "corporation_viewer";
  if (adminTier === "store_user") {
    // 店舗一般者には管理サイドバー（および空の nav）を描画せず、業務シェルへフォールバックする。
    return (
      <TenantWorkShell title={title} isLoggingOut={isLoggingOut} onLogout={onLogout}>
        {children}
      </TenantWorkShell>
    );
  }
  const navItems = buildTenantManagementNavItems(adminTier, activeSection);

  const roleBadges: ManagementShellBadge[] =
    adminTier === "corporation_admin"
      ? [{ label: "法人管理者", tone: "success" }]
      : adminTier === "corporation_viewer"
        ? [{ label: "法人一般者（閲覧専用）", tone: "neutral" }]
        : adminTier === "store_admin"
          ? [{ label: "店舗管理者", tone: "neutral" }]
          : [];

  return (
    <div data-tenant-console="">
      <ManagementShell
        title={title}
        scopeLabel={isCorpScope ? "法人管理" : "店舗管理"}
        userDisplayName={user.display_name}
        userSubLabel={user.login_id ?? user.email ?? user.id}
        roleBadges={roleBadges}
        navLabel="法人・店舗管理メニュー"
        navItems={navItems}
        breadcrumbs={breadcrumbs}
        asMain
        renderLink={({ href, className, "aria-current": ariaCurrent, children: linkChildren }) => (
          <Link href={href} className={className} aria-current={ariaCurrent}>
            {linkChildren}
          </Link>
        )}
        headerActions={
          <>
            {showWorkSwitch && (
              <Link href="/tenant/stores" {...stylex.props(s.navLink)}>
                業務画面へ切替
              </Link>
            )}
            <Button type="button" variant="outlined" disabled={isLoggingOut} onClick={onLogout}>
              {isLoggingOut ? "ログアウト中…" : "ログアウト"}
            </Button>
          </>
        }
      >
        {children}
      </ManagementShell>
    </div>
  );
}
