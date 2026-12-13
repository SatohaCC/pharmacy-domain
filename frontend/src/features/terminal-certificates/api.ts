import { authApiRequest } from "@/features/auth/api";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
  type TerminalCertificate,
  type TerminalCertificateList,
  type TerminalCertificateScope,
  terminalCertificateListSchema,
  terminalCertificateSchema,
} from "./schemas";

export interface IssueTerminalCertificatePayload {
  terminal_label: string;
  fingerprint: string;
  serial: string;
  valid_to: string;
  valid_from?: string | null;
  issuer?: string | null;
  subject?: string | null;
  notes?: string | null;
}

export interface RenewTerminalCertificatePayload {
  fingerprint: string;
  serial: string;
  valid_to: string;
  valid_from?: string | null;
  issuer?: string | null;
  subject?: string | null;
  notes?: string | null;
  revocation_reason?: string | null;
}

/** 指定スコープの端末証明書一覧（失効済みを含む切替履歴）を取得する。 */
export function fetchTerminalCertificates(
  scope: TerminalCertificateScope,
  tenantId?: string,
  signal?: AbortSignal,
): Promise<TerminalCertificateList> {
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/terminal-certificates", {
      method: "get",
      query: { tenant_id: tenantId ?? "" },
      signal,
      parse: (data) => parseZodResponse(terminalCertificateListSchema, data),
    });
  }
  return authApiRequest("/api/tenant/terminal-certificates", {
    method: "get",
    signal,
    parse: (data) => parseZodResponse(terminalCertificateListSchema, data),
  });
}

/** 端末証明書メタデータを台帳登録する。 */
export function issueTerminalCertificate(
  scope: TerminalCertificateScope,
  payload: IssueTerminalCertificatePayload,
  tenantId?: string,
): Promise<TerminalCertificate> {
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/terminal-certificates", {
      method: "post",
      body: { ...payload, tenant_id: tenantId ?? "" },
      parse: (data) => parseZodResponse(terminalCertificateSchema, data),
    });
  }
  return authApiRequest("/api/tenant/terminal-certificates", {
    method: "post",
    body: payload,
    parse: (data) => parseZodResponse(terminalCertificateSchema, data),
  });
}

/** 端末証明書を更新切替する（旧証明書は自動失効する）。 */
export function renewTerminalCertificate(
  scope: TerminalCertificateScope,
  certificateId: string,
  payload: RenewTerminalCertificatePayload,
): Promise<TerminalCertificate> {
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/terminal-certificates/{certificate_id}/renew", {
      method: "post",
      params: { certificate_id: certificateId },
      body: payload,
      parse: (data) => parseZodResponse(terminalCertificateSchema, data),
    });
  }
  return authApiRequest("/api/tenant/terminal-certificates/{certificate_id}/renew", {
    method: "post",
    params: { certificate_id: certificateId },
    body: payload,
    parse: (data) => parseZodResponse(terminalCertificateSchema, data),
  });
}

/** 端末証明書を失効させる。 */
export function revokeTerminalCertificate(
  scope: TerminalCertificateScope,
  certificateId: string,
  reason?: string | null,
): Promise<TerminalCertificate> {
  const body = reason ? { reason } : {};
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/terminal-certificates/{certificate_id}/revoke", {
      method: "post",
      params: { certificate_id: certificateId },
      body,
      parse: (data) => parseZodResponse(terminalCertificateSchema, data),
    });
  }
  return authApiRequest("/api/tenant/terminal-certificates/{certificate_id}/revoke", {
    method: "post",
    params: { certificate_id: certificateId },
    body,
    parse: (data) => parseZodResponse(terminalCertificateSchema, data),
  });
}
