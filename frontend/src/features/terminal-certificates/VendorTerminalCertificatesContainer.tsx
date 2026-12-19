"use client";

import * as stylex from "@stylexjs/stylex";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { isAuthenticationError } from "@/features/auth/api";
import { useAuthLogout, useClearAuthCache, useCurrentAuthUser } from "@/features/auth/useAuth";
import { useVendorConsoleContext } from "@/features/auth/VendorConsoleContext";
import { VendorManagementShell } from "@/features/auth/VendorManagementShell";
import { vendorUsersWorkspaceStyles as s } from "@/features/auth/VendorUsersWorkspace.styles";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { IssueTerminalCertificatePayload, RenewTerminalCertificatePayload } from "./api";
import { TerminalCertificatesWorkspace } from "./TerminalCertificatesWorkspace";
import {
  useIssueTerminalCertificate,
  useRenewTerminalCertificate,
  useRevokeTerminalCertificate,
  useTerminalCertificates,
} from "./useTerminalCertificates";

/** ベンダー向け端末証明書管理画面のコンテナ。 */
export function VendorTerminalCertificatesContainer({ corporationId }: { corporationId: string }) {
  const router = useRouter();
  const clearAuthCache = useClearAuthCache();
  const vendorConsole = useVendorConsoleContext();
  const isManagedSession = vendorConsole !== null;
  const currentUserQuery = useCurrentAuthUser({ enabled: !isManagedSession });
  const user = vendorConsole?.currentUser ?? currentUserQuery.data;
  const requiresPasswordChange =
    !isManagedSession && Boolean(user?.affiliation_type === "vendor" && user.must_change_password);
  const isVendorUser = isManagedSession
    ? true
    : user?.affiliation_type === "vendor" && !requiresPasswordChange;
  const listQuery = useTerminalCertificates("vendor", corporationId, isVendorUser);
  const issueMutation = useIssueTerminalCertificate("vendor", corporationId);
  const renewMutation = useRenewTerminalCertificate("vendor", corporationId);
  const revokeMutation = useRevokeTerminalCertificate("vendor", corporationId);
  const logoutMutation = useAuthLogout(() => {
    router.replace("/vendor/login");
  });
  const [notice, setNotice] = useState<string | null>(null);

  const isNonVendorUser = !isManagedSession && Boolean(user && user.affiliation_type !== "vendor");
  const hasChildAuthError =
    isAuthenticationError(listQuery.error) ||
    isAuthenticationError(issueMutation.error) ||
    isAuthenticationError(renewMutation.error) ||
    isAuthenticationError(revokeMutation.error);
  const hasSessionAuthError =
    (!isManagedSession && currentUserQuery.isAuthError) || hasChildAuthError;

  useEffect(() => {
    if (isManagedSession) {
      if (!vendorConsole.isLoggingOut && hasChildAuthError) {
        vendorConsole.handleSessionExpired();
      }
      return;
    }
    if (hasSessionAuthError) {
      clearAuthCache();
      router.replace("/vendor/login");
      return;
    }
    if (isNonVendorUser || (!currentUserQuery.isLoading && !currentUserQuery.data)) {
      router.replace("/vendor/login");
      return;
    }
    if (requiresPasswordChange) {
      const terminalCertificatesPath = `/vendor/corporations/${corporationId}/terminal-certificates`;
      router.replace(`/change-password?next=${encodeURIComponent(terminalCertificatesPath)}`);
    }
  }, [
    clearAuthCache,
    corporationId,
    currentUserQuery.data,
    currentUserQuery.isLoading,
    hasChildAuthError,
    hasSessionAuthError,
    isManagedSession,
    isNonVendorUser,
    requiresPasswordChange,
    router,
    vendorConsole,
  ]);

  if (isManagedSession) {
    if (hasChildAuthError) {
      return (
        <div {...stylex.props(s.loadingBox)}>
          <Spinner size="lg" label="認証状態を確認中…" showLabel />
        </div>
      );
    }
  } else if (
    currentUserQuery.isLoading ||
    hasSessionAuthError ||
    !currentUserQuery.data ||
    isNonVendorUser ||
    requiresPasswordChange
  ) {
    return (
      <div {...stylex.props(s.loadingBox)}>
        <Spinner size="lg" label="認証状態を確認中…" showLabel />
      </div>
    );
  }

  if (!user) {
    return null;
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
    <VendorManagementShell
      title="端末証明書管理"
      activeSection="corporations"
      breadcrumbs={[
        { label: "法人管理", href: "/vendor/corporations" },
        { label: "端末証明書管理" },
      ]}
      currentUser={user}
      isLoggingOut={vendorConsole?.isLoggingOut ?? logoutMutation.isPending}
      onLogout={vendorConsole?.onLogout ?? (() => logoutMutation.mutate())}
    >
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
    </VendorManagementShell>
  );
}
