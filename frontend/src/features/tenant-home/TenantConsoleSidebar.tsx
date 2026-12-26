"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { TenantAdminTier } from "@/features/auth/TenantConsoleContext";
import { tenantConsoleShellStyles as s } from "./TenantConsoleShell.styles";
import { buildTenantManagementNavItems, resolveTenantActiveSection } from "./tenantNav";

export interface TenantConsoleSidebarProps {
  adminTier: TenantAdminTier;
  collapsed: boolean;
  navId: string;
}

/**
 * テナント管理コンソール共通の左サイドメニュー。
 * usePathname() をこのコンポーネントに隔離し、ルート遷移時にヘッダーへ再レンダリングを波及させない。
 */
export function TenantConsoleSidebar({ adminTier, collapsed, navId }: TenantConsoleSidebarProps) {
  const pathname = usePathname();
  if (collapsed) {
    return null;
  }

  const activeSection = resolveTenantActiveSection(pathname);
  const navItems = buildTenantManagementNavItems(adminTier, activeSection);
  if (navItems.length === 0) {
    return null;
  }

  return (
    <aside {...stylex.props(s.sidebar)}>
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
    </aside>
  );
}
