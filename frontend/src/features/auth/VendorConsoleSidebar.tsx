"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ManagementShellNavItem } from "@/shared/components/management-shell/ManagementShell";
import { vendorConsoleShellStyles as s } from "./VendorConsoleShell.styles";
import type { VendorSection } from "./VendorManagementShell";

/** 現在の URL パスからベンダーコンソール左サイドメニューのアクティブ項目を判定する。 */
export function resolveVendorActiveSection(pathname: string | null): VendorSection | undefined {
  if (!pathname) return undefined;
  // /vendor/corporations/relations 配下は /vendor/corporations より先に判定する。
  if (
    pathname === "/vendor/corporations/relations" ||
    pathname.startsWith("/vendor/corporations/relations/")
  ) {
    return "relations";
  }
  if (
    pathname === "/vendor/corporations" ||
    pathname.startsWith("/vendor/corporations/") ||
    pathname === "/vendor/stores" ||
    pathname.startsWith("/vendor/stores/")
  ) {
    return "corporations";
  }
  if (pathname === "/vendor/users" || pathname.startsWith("/vendor/users/")) {
    return "users";
  }
  if (
    pathname === "/vendor/default-job-titles" ||
    pathname.startsWith("/vendor/default-job-titles/")
  ) {
    return "default-job-titles";
  }
  if (
    pathname === "/vendor/facility-standards" ||
    pathname.startsWith("/vendor/facility-standards/")
  ) {
    return "facility-standards";
  }
  if (pathname === "/vendor/periodic-reports" || pathname.startsWith("/vendor/periodic-reports/")) {
    return "periodic-reports";
  }
  if (
    pathname === "/vendor/pharmacist-notices" ||
    pathname.startsWith("/vendor/pharmacist-notices/")
  ) {
    return "pharmacist-notices";
  }
  return undefined;
}

export interface VendorConsoleSidebarProps {
  collapsed: boolean;
  navId: string;
}

/**
 * ベンダーコンソール共通の左サイドメニュー。
 * usePathname() をこのコンポーネントに隔離し、ルート遷移時にヘッダーへ再レンダリングを波及させない。
 */
export function VendorConsoleSidebar({ collapsed, navId }: VendorConsoleSidebarProps) {
  const pathname = usePathname();
  if (collapsed) {
    return null;
  }

  const activeSection = resolveVendorActiveSection(pathname);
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
    {
      id: "facility-standards",
      label: "施設基準",
      href: "/vendor/facility-standards",
      active: activeSection === "facility-standards",
    },
    {
      id: "periodic-reports",
      label: "定期報告",
      href: "/vendor/periodic-reports",
      active: activeSection === "periodic-reports",
    },
    {
      id: "pharmacist-notices",
      label: "薬剤師異動届",
      href: "/vendor/pharmacist-notices",
      active: activeSection === "pharmacist-notices",
    },
  ];

  return (
    <aside {...stylex.props(s.sidebar)}>
      <nav id={navId} aria-label="ベンダーコンソール">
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
