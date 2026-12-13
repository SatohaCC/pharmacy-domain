"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  fetchTerminalCertificates,
  type IssueTerminalCertificatePayload,
  issueTerminalCertificate,
  type RenewTerminalCertificatePayload,
  renewTerminalCertificate,
  revokeTerminalCertificate,
} from "./api";
import type { TerminalCertificateScope } from "./schemas";

const certificateKeys = {
  all: ["terminal-certificates"] as const,
  list: (scope: TerminalCertificateScope, tenantId: string) =>
    ["terminal-certificates", "list", scope, tenantId] as const,
};

/** 指定スコープ・法人の端末証明書一覧を取得する。 */
export function useTerminalCertificates(
  scope: TerminalCertificateScope,
  tenantId: string,
  enabled: boolean,
) {
  return useAppQuery({
    queryKey: certificateKeys.list(scope, tenantId),
    queryFn: ({ signal }) => fetchTerminalCertificates(scope, tenantId, signal),
    enabled: enabled && tenantId.length > 0,
    retry: false,
  });
}

/** 端末証明書メタデータを台帳登録する。 */
export function useIssueTerminalCertificate(scope: TerminalCertificateScope, tenantId: string) {
  return useAppMutation({
    mutationFn: (payload: IssueTerminalCertificatePayload) =>
      issueTerminalCertificate(scope, payload, tenantId),
    invalidateKeys: [certificateKeys.list(scope, tenantId)],
  });
}

/** 端末証明書を更新切替する。 */
export function useRenewTerminalCertificate(scope: TerminalCertificateScope, tenantId: string) {
  return useAppMutation({
    mutationFn: ({
      certificateId,
      ...payload
    }: { certificateId: string } & RenewTerminalCertificatePayload) =>
      renewTerminalCertificate(scope, certificateId, payload),
    invalidateKeys: [certificateKeys.list(scope, tenantId)],
  });
}

/** 端末証明書を失効させる。 */
export function useRevokeTerminalCertificate(scope: TerminalCertificateScope, tenantId: string) {
  return useAppMutation({
    mutationFn: (input: { certificateId: string; reason?: string | null }) =>
      revokeTerminalCertificate(scope, input.certificateId, input.reason ?? null),
    invalidateKeys: [certificateKeys.list(scope, tenantId)],
  });
}
