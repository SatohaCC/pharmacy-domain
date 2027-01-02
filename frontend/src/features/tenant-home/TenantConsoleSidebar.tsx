"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState } from "react";
import type { TenantAdminTier } from "@/features/auth/TenantConsoleContext";
import { Button } from "@/shared/ui/button/Button";
import { tenantConsoleShellStyles as s } from "./TenantConsoleShell.styles";
import { buildTenantManagementNavItems, resolveTenantActiveSection } from "./tenantNav";

export interface TenantConsoleSidebarProps {
  adminTier: TenantAdminTier;
  navId: string;
}

/**
 * テナント管理コンソール共通の左サイドメニュー。
 * usePathname() をこのコンポーネントに隔離し、ルート遷移時にヘッダーへ再レンダリングを波及させない。
 */
export function TenantConsoleSidebar({ adminTier, navId }: TenantConsoleSidebarProps) {
  const [collapsed, setCollapsed] = useState(false);
  const pathname = usePathname();
  const activeSection = resolveTenantActiveSection(pathname);
  const navItems = buildTenantManagementNavItems(adminTier, activeSection);
  if (navItems.length === 0) {
    return null;
  }

  return (
    <aside {...stylex.props(s.sidebar, collapsed && s.sidebarCollapsed)}>
      <Button
        type="button"
        variant="outlined"
        size="sm"
        aria-expanded={!collapsed}
        aria-controls={collapsed ? undefined : navId}
        aria-label={collapsed ? "サイドメニューを開く" : "サイドメニューを閉じる"}
        onClick={() => setCollapsed((current) => !current)}
      >
        {collapsed ? "メニューを開く" : "メニューを閉じる"}
      </Button>
      {!collapsed && (
        <nav id={navId} aria-label="法人・店舗管理メニュー">
          <ul {...stylex.props(s.navList)}>
            {navItems.map((item) => (
              <li key={item.id}>
                <Link
                  href={item.href}
                  aria-current={item.active ? "page" : undefined}
                  {...stylex.props(s.navLink, item.active && s.navLinkActive)}
                >
                  {item.label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      )}
    </aside>
  );
}
