"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import type { ReactNode } from "react";
import type { AuthUser } from "@/features/auth/schemas";
import {
  ManagementShell,
  type ManagementShellBadge,
  type ManagementShellBreadcrumb,
  type ManagementShellNavItem,
} from "@/shared/components/management-shell/ManagementShell";
import { Button } from "@/shared/ui/button/Button";
import { tenantHomeStyles as s } from "./TenantHome.styles";

export type TenantManagementSection = "home" | "corporation" | "stores" | "staff" | "audit";
export type TenantAdminTier =
  "corporation_admin" | "corporation_viewer" | "store_admin" | "store_user";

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
  const isCorpScope = adminTier === "corporation_admin" || adminTier === "corporation_viewer";
  const navItems: ManagementShellNavItem[] = [];
  if (isCorpScope) {
    navItems.push(
      {
        id: "home",
        label: "管理ホーム",
        href: "/tenant",
        active: activeSection === "home",
      },
      {
        id: "corporation",
        label: "自法人情報",
        href: "/tenant/corporation",
        active: activeSection === "corporation",
      },
      {
        id: "audit",
        label: "監査・不審アクセス",
        href: "/tenant/audit",
        active: activeSection === "audit",
      },
    );
  }
  navItems.push(
    {
      id: "stores",
      label: "店舗管理",
      href: "/tenant/manage/stores",
      active: activeSection === "stores",
    },
    {
      id: "staff",
      label: "全社ユーザー管理",
      href: "/tenant/staff",
      active: activeSection === "staff",
    },
  );

  const roleBadges: ManagementShellBadge[] =
    adminTier === "corporation_admin"
      ? [{ label: "法人管理者", tone: "success" }]
      : adminTier === "corporation_viewer"
        ? [{ label: "法人一般者（閲覧専用）", tone: "neutral" }]
        : adminTier === "store_admin"
          ? [{ label: "店舗管理者", tone: "neutral" }]
          : [];

  return (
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
  );
}
