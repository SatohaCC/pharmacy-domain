"use client";

import type { ReactNode } from "react";
import {
  type TenantAdminTier,
  useTenantConsoleContext,
} from "@/features/auth/TenantConsoleContext";
import type { ManagementShellBreadcrumb } from "@/shared/components/management-shell/ManagementShell";
import { Alert } from "@/shared/ui/alert/Alert";
import { TenantPageFrame } from "./TenantPageFrame";

export interface TenantRouteFrameProps {
  title: string;
  breadcrumbs?: readonly ManagementShellBreadcrumb[];
  allowedTiers?: readonly TenantAdminTier[];
  deniedMessage?: string;
  children: ReactNode;
}

const DEFAULT_DENIED_MESSAGE = "この画面を利用する権限がありません。";

/**
 * 孤立ルート群へ共通フレームとロール別アクセス制御を適用するラッパー。
 * allowedTiers 指定時は TenantConsoleShell 外（tenantConsole === null）も含め fail-closed で拒否し、
 * children をマウントせず保護 API の取得を抑止する。
 */
export function TenantRouteFrame({
  title,
  breadcrumbs,
  allowedTiers,
  deniedMessage = DEFAULT_DENIED_MESSAGE,
  children,
}: TenantRouteFrameProps) {
  const tenantConsole = useTenantConsoleContext();

  if (allowedTiers && (!tenantConsole || !allowedTiers.includes(tenantConsole.adminTier))) {
    return (
      <TenantPageFrame title={title} breadcrumbs={breadcrumbs}>
        <Alert tone="error" role="alert" title="閲覧・操作権限がありません">
          {deniedMessage}
        </Alert>
      </TenantPageFrame>
    );
  }

  return (
    <TenantPageFrame title={title} breadcrumbs={breadcrumbs}>
      {children}
    </TenantPageFrame>
  );
}
