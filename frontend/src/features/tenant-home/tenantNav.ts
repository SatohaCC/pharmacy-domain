import type { TenantAdminTier } from "@/features/auth/TenantConsoleContext";
import type { ManagementShellNavItem } from "@/shared/components/management-shell/ManagementShell";

export type TenantShellMode = "management" | "work";

export type TenantManagementSection =
  | "home"
  | "corporation"
  | "stores"
  | "staff"
  | "audit"
  | "terminal-certificates"
  | "facility-standards"
  | "periodic-reports"
  | "pharmacist-notices"
  | "pharmacy-recognitions"
  | "public-program-designations"
  | "group-assessments"
  | "data-successions"
  | "retention-exports";

function matchesPathPrefix(pathname: string, prefix: string): boolean {
  return pathname === prefix || pathname.startsWith(`${prefix}/`);
}

/** 現在の URL パスからテナント管理サイドバーのアクティブ項目を判定する。 */
export function resolveTenantActiveSection(
  pathname: string | null,
): TenantManagementSection | undefined {
  if (!pathname) return undefined;
  // /tenant/corporation/terminal-certificates は /tenant/corporation より先に判定する。
  if (matchesPathPrefix(pathname, "/tenant/corporation/terminal-certificates")) {
    return "terminal-certificates";
  }
  if (matchesPathPrefix(pathname, "/tenant/corporation")) {
    return "corporation";
  }
  if (matchesPathPrefix(pathname, "/tenant/manage/stores")) {
    return "stores";
  }
  if (matchesPathPrefix(pathname, "/tenant/staff")) {
    return "staff";
  }
  if (matchesPathPrefix(pathname, "/tenant/audit")) {
    return "audit";
  }
  if (matchesPathPrefix(pathname, "/tenant/facility-standards")) {
    return "facility-standards";
  }
  if (matchesPathPrefix(pathname, "/tenant/periodic-reports")) {
    return "periodic-reports";
  }
  if (matchesPathPrefix(pathname, "/tenant/pharmacist-notices")) {
    return "pharmacist-notices";
  }
  if (matchesPathPrefix(pathname, "/tenant/pharmacy-recognitions")) {
    return "pharmacy-recognitions";
  }
  if (matchesPathPrefix(pathname, "/tenant/public-program-designations")) {
    return "public-program-designations";
  }
  if (matchesPathPrefix(pathname, "/tenant/group-assessments")) {
    return "group-assessments";
  }
  if (matchesPathPrefix(pathname, "/tenant/data-successions")) {
    return "data-successions";
  }
  if (matchesPathPrefix(pathname, "/tenant/retention-exports")) {
    return "retention-exports";
  }
  if (pathname === "/tenant") {
    return "home";
  }
  return undefined;
}

/** 現在の URL パスと権限区分から管理シェル／業務シェルを切り替える。 */
export function resolveTenantShellMode(
  pathname: string | null,
  adminTier: TenantAdminTier,
): TenantShellMode {
  if (adminTier === "store_user") {
    return "work";
  }
  if (!pathname) {
    return adminTier === "store_admin" ? "work" : "management";
  }
  if (
    matchesPathPrefix(pathname, "/tenant/stores") ||
    matchesPathPrefix(pathname, "/tenant/medication-history") ||
    matchesPathPrefix(pathname, "/tenant/patients") ||
    matchesPathPrefix(pathname, "/tenant/professional-development")
  ) {
    return "work";
  }
  if (pathname === "/tenant" && adminTier === "store_admin") {
    return "work";
  }
  return "management";
}

/** 権限区分に応じた左サイドメニュー項目を構築する（法人管理者14 / 法人一般者10 / 店舗管理者7 / 店舗一般者0）。 */
export function buildTenantManagementNavItems(
  adminTier: TenantAdminTier,
  activeSection?: TenantManagementSection,
): readonly ManagementShellNavItem[] {
  if (adminTier === "store_user") {
    return [];
  }

  if (adminTier === "store_admin") {
    return [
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
      {
        id: "facility-standards",
        label: "施設基準",
        href: "/tenant/facility-standards",
        active: activeSection === "facility-standards",
      },
      {
        id: "periodic-reports",
        label: "定期報告",
        href: "/tenant/periodic-reports",
        active: activeSection === "periodic-reports",
      },
      {
        id: "pharmacist-notices",
        label: "薬剤師異動届",
        href: "/tenant/pharmacist-notices",
        active: activeSection === "pharmacist-notices",
      },
      {
        id: "pharmacy-recognitions",
        label: "薬局認定",
        href: "/tenant/pharmacy-recognitions",
        active: activeSection === "pharmacy-recognitions",
      },
      {
        id: "public-program-designations",
        label: "公費指定",
        href: "/tenant/public-program-designations",
        active: activeSection === "public-program-designations",
      },
    ];
  }

  const isCorpAdmin = adminTier === "corporation_admin";
  const items: ManagementShellNavItem[] = [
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
    {
      id: "audit",
      label: "監査・不審アクセス",
      href: "/tenant/audit",
      active: activeSection === "audit",
    },
  ];

  if (isCorpAdmin) {
    items.push({
      id: "terminal-certificates",
      label: "端末証明書管理",
      href: "/tenant/corporation/terminal-certificates",
      active: activeSection === "terminal-certificates",
    });
  }

  items.push(
    {
      id: "facility-standards",
      label: "施設基準",
      href: "/tenant/facility-standards",
      active: activeSection === "facility-standards",
    },
    {
      id: "periodic-reports",
      label: "定期報告",
      href: "/tenant/periodic-reports",
      active: activeSection === "periodic-reports",
    },
    {
      id: "pharmacist-notices",
      label: "薬剤師異動届",
      href: "/tenant/pharmacist-notices",
      active: activeSection === "pharmacist-notices",
    },
    {
      id: "pharmacy-recognitions",
      label: "薬局認定",
      href: "/tenant/pharmacy-recognitions",
      active: activeSection === "pharmacy-recognitions",
    },
    {
      id: "public-program-designations",
      label: "公費指定",
      href: "/tenant/public-program-designations",
      active: activeSection === "public-program-designations",
    },
  );

  if (isCorpAdmin) {
    items.push(
      {
        id: "group-assessments",
        label: "同一グループ判定",
        href: "/tenant/group-assessments",
        active: activeSection === "group-assessments",
      },
      {
        id: "data-successions",
        label: "データ承継",
        href: "/tenant/data-successions",
        active: activeSection === "data-successions",
      },
      {
        id: "retention-exports",
        label: "法定保存出力",
        href: "/tenant/retention-exports",
        active: activeSection === "retention-exports",
      },
    );
  }

  return items;
}
