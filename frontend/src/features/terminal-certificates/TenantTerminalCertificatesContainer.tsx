"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { isAuthenticationError } from "@/features/auth/api";
import { useTenantConsoleContext } from "@/features/auth/TenantConsoleContext";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { vendorUsersWorkspaceStyles as s } from "@/features/auth/VendorUsersWorkspace.styles";
import { TenantManagementShell } from "@/features/tenant-home/TenantManagementShell";
import { Alert } from "@/shared/ui/alert/Alert";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { IssueTerminalCertificatePayload, RenewTerminalCertificatePayload } from "./api";
import { TerminalCertificatesWorkspace } from "./TerminalCertificatesWorkspace";
import {
  useIssueTerminalCertificate,
  useRenewTerminalCertificate,
  useRevokeTerminalCertificate,
  useTerminalCertificates,
} from "./useTerminalCertificates";

/** 法人管理者向け端末証明書管理画面のコンテナ。 */
export function TenantTerminalCertificatesContainer() {
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const tenantConsole = useTenantConsoleContext();
  const currentUserQuery = useCurrentAuthUser({ enabled: tenantConsole === null });
  const user = tenantConsole ? tenantConsole.currentUser : currentUserQuery.data;
  const isLoggingOut = tenantConsole ? tenantConsole.isLoggingOut : false;
  const requiresPasswordChange =
    tenantConsole === null &&
    Boolean(user?.affiliation_type === "tenant" && user.must_change_password);
  const isTenantAdmin =
    !isLoggingOut &&
    Boolean(
      user?.affiliation_type === "tenant" &&
        user.roles.includes("tenant_admin") &&
        !requiresPasswordChange,
    );
  const tenantId = user?.tenant_id ?? "";
  const listQuery = useTerminalCertificates("tenant", tenantId, isTenantAdmin);
  const issueMutation = useIssueTerminalCertificate("tenant", tenantId);
  const renewMutation = useRenewTerminalCertificate("tenant", tenantId);
  const revokeMutation = useRevokeTerminalCertificate("tenant", tenantId);
  const logoutMutation = useAuthLogout(() => {
    router.replace("/login");
  });
  const [notice, setNotice] = useState<string | null>(null);

  const isNonTenantUser =
    tenantConsole === null && Boolean(user && user.affiliation_type !== "tenant");
  const hasSessionAuthError =
    tenantConsole === null &&
    (currentUserQuery.isAuthError ||
      isAuthenticationError(listQuery.error) ||
      isAuthenticationError(issueMutation.error) ||
      isAuthenticationError(renewMutation.error) ||
      isAuthenticationError(revokeMutation.error));

  useEffect(() => {
    if (tenantConsole !== null) {
      return;
    }
    if (hasSessionAuthError) {
      clearAuthCache();
      router.replace("/login");
      return;
    }
    if (isNonTenantUser || (!currentUserQuery.isLoading && !user)) {
      router.replace("/login");
      return;
    }
    if (requiresPasswordChange) {
      router.replace(
        `/change-password?next=${encodeURIComponent("/tenant/corporation/terminal-certificates")}`,
      );
    }
  }, [
    clearAuthCache,
    currentUserQuery.isLoading,
    hasSessionAuthError,
    isNonTenantUser,
    requiresPasswordChange,
    router,
    tenantConsole,
    user,
  ]);

  if (
    (tenantConsole === null && currentUserQuery.isLoading) ||
    hasSessionAuthError ||
    !user ||
    isNonTenantUser ||
    requiresPasswordChange
  ) {
    const FallbackTag = tenantConsole ? "div" : "main";
    const fallbackProps = tenantConsole ? {} : { id: "main-content", tabIndex: -1 };
    return (
      <FallbackTag {...fallbackProps}>
        <div {...stylex.props(s.loadingBox)}>
          <Spinner size="lg" label="認証状態を確認中…" showLabel />
        </div>
      </FallbackTag>
    );
  }

  async function handleIssue(input: IssueTerminalCertificatePayload): Promise<boolean> {
    try {
      const created = await issueMutation.mutateAsync(input);
      setNotice(`「${created.terminal_label}」の証明書を発行しました。`);
      return true;
    } catch {
      return false;
    }
  }

  async function handleRenew(
    certificateId: string,
    input: RenewTerminalCertificatePayload,
  ): Promise<boolean> {
    try {
      const renewed = await renewMutation.mutateAsync({ certificateId, ...input });
      setNotice(`「${renewed.terminal_label}」の証明書を更新しました。`);
      return true;
    } catch {
      return false;
    }
  }

  async function handleRevoke(certificateId: string, reason: string | null): Promise<boolean> {
    try {
      const revoked = await revokeMutation.mutateAsync({ certificateId, reason });
      setNotice(`「${revoked.terminal_label}」の証明書を失効させました。`);
      return true;
    } catch {
      return false;
    }
  }

  return (
    <TenantManagementShell
      title="端末証明書管理"
      user={user}
      adminTier={
        tenantConsole?.adminTier ??
        (user.roles.includes("tenant_admin")
          ? "corporation_admin"
          : user.roles.includes("tenant_viewer")
            ? "corporation_viewer"
            : "store_user")
      }
      activeSection="terminal-certificates"
      breadcrumbs={[
        { label: "自法人情報", href: "/tenant/corporation" },
        { label: "端末証明書管理" },
      ]}
      isLoggingOut={isLoggingOut || logoutMutation.isPending}
      onLogout={() => {
        if (tenantConsole) {
          tenantConsole.onLogout();
          return;
        }
        logoutMutation.mutate();
      }}
    >
      {!isTenantAdmin ? (
        <Alert tone="info" title="法人管理者のみ操作できます">
          端末証明書の発行・更新・失効は、法人管理者（tenant_admin）のみ操作できます。
        </Alert>
      ) : (
        <TerminalCertificatesWorkspace
          certificates={listQuery.data?.items ?? []}
          isLoadingCertificates={listQuery.isLoading}
          certificatesErrorMessage={listQuery.errorMessage}
          isIssuing={issueMutation.isPending}
          issueErrorMessage={issueMutation.errorMessage}
          isRenewing={renewMutation.isPending}
          renewErrorMessage={renewMutation.errorMessage}
          isRevoking={revokeMutation.isPending}
          revokeErrorMessage={revokeMutation.errorMessage}
          notice={notice}
          onDismissNotice={() => setNotice(null)}
          onIssue={handleIssue}
          onRenew={handleRenew}
          onRevoke={handleRevoke}
          onResetRenewError={() => renewMutation.reset()}
          onResetRevokeError={() => revokeMutation.reset()}
        />
      )}
    </TenantManagementShell>
  );
}
