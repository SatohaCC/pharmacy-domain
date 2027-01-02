"use client";

import * as stylex from "@stylexjs/stylex";
import Link from "next/link";
import type { TenantAdminTier } from "@/features/auth/TenantConsoleContext";
import { Button } from "@/shared/ui/button/Button";
import { tenantHomeStyles as s } from "./TenantHome.styles";

export function TenantHomeActions({
  adminTier,
  canOpenTraining,
  isLoggingOut,
  onLogout,
}: {
  adminTier: TenantAdminTier;
  canOpenTraining: boolean;
  isLoggingOut: boolean;
  onLogout: () => void;
}) {
  const canManageTenant = adminTier !== "store_user";

  return (
    <section aria-label="よく使う機能" {...stylex.props(s.section)}>
      <h2>よく使う機能</h2>
      <div {...stylex.props(s.headerActions)}>
        <Link href="/tenant/medication-history" {...stylex.props(s.primaryLink)}>
          薬歴業務
        </Link>
        {canOpenTraining && (
          <Link href="/tenant/professional-development" {...stylex.props(s.primaryLink)}>
            研修・資格実績
          </Link>
        )}
        <Link href="/tenant/pharmacy-recognitions" {...stylex.props(s.primaryLink)}>
          薬局認定
        </Link>
        {canManageTenant && (
          <Link href="/tenant/manage/stores" {...stylex.props(s.primaryLink)}>
            管理画面
          </Link>
        )}
        <Button type="button" variant="outlined" disabled={isLoggingOut} onClick={onLogout}>
          {isLoggingOut ? "ログアウト中…" : "ログアウト"}
        </Button>
      </div>
    </section>
  );
}
