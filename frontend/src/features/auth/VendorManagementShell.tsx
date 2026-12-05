"use client";

import Link from "next/link";
import type { ReactNode } from "react";
import {
  ManagementShell,
  type ManagementShellBreadcrumb,
  type ManagementShellNavItem,
} from "@/shared/components/management-shell/ManagementShell";
import { Button } from "@/shared/ui/button/Button";
import type { AuthUser } from "./schemas";
import { formatAuthRoleLabel } from "./VendorConsoleHeader";

export type VendorSection = "corporations" | "relations" | "users" | "default-job-titles";

export interface VendorManagementShellProps {
  title: string;
  activeSection?: VendorSection;
  breadcrumbs?: readonly ManagementShellBreadcrumb[];
  currentUser: AuthUser;
  isLoggingOut: boolean;
  onLogout: () => void;
  asMain?: boolean;
  children: ReactNode;
}

/** ベンダー管理コンソール共通の管理シェル（左サイドメニュー＋パンくずリスト）。 */
export function VendorManagementShell({
  title,
  activeSection,
  breadcrumbs = [],
  currentUser,
  isLoggingOut,
  onLogout,
  asMain = false,
  children,
}: VendorManagementShellProps) {
  const navItems: readonly ManagementShellNavItem[] = [
    {
      id: "corporations",
      label: "法人管理",
      href: "/vendor/corporations",
      active: activeSection === "corporations",
    },
    {
      id: "relations",
      label: "法人間関係",
      href: "/vendor/corporations/relations",
      active: activeSection === "relations",
    },
    {
      id: "users",
      label: "ベンダー社員管理",
      href: "/vendor/users",
      active: activeSection === "users",
    },
    {
      id: "default-job-titles",
      label: "デフォルト職種・既定権限",
      href: "/vendor/default-job-titles",
      active: activeSection === "default-job-titles",
    },
  ];

  const roleBadges = currentUser.roles.map((role) => ({
    label: formatAuthRoleLabel(role),
    tone: role === "vendor_admin" ? ("success" as const) : ("neutral" as const),
  }));

  return (
    <ManagementShell
      title={title}
      scopeLabel="ベンダー管理"
      userDisplayName={currentUser.display_name}
      userSubLabel={currentUser.email ?? currentUser.login_id ?? currentUser.id}
      roleBadges={roleBadges}
      navLabel="ベンダーコンソール"
      navItems={navItems}
      breadcrumbs={breadcrumbs}
      asMain={asMain}
      renderLink={({ href, className, "aria-current": ariaCurrent, children: linkChildren }) => (
        <Link href={href} className={className} aria-current={ariaCurrent}>
          {linkChildren}
        </Link>
      )}
      headerActions={
        <Button
          type="button"
          variant="outlined"
          size="sm"
          onClick={onLogout}
          disabled={isLoggingOut}
        >
          {isLoggingOut ? "ログアウト中…" : "ログアウト"}
        </Button>
      }
    >
      {children}
    </ManagementShell>
  );
}
