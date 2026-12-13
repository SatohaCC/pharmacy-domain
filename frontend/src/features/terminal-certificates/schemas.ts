import { z } from "zod";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

const terminalCertificateStatusSchema = z.enum(["active", "revoked"]);

export const terminalCertificateSchema = defineOpenApiSchema<"TerminalCertificateResponse">()(
  z.object({
    id: z.string().min(1),
    tenant_id: z.string().min(1),
    terminal_label: z.string().min(1),
    fingerprint: z.string().min(1),
    serial: z.string().min(1),
    issuer: z.string().nullable().optional(),
    subject: z.string().nullable().optional(),
    valid_from: z.string(),
    valid_to: z.string(),
    status: terminalCertificateStatusSchema,
    issued_at: z.string(),
    issued_by: z.string().nullable().optional(),
    revoked_at: z.string().nullable().optional(),
    revoked_by: z.string().nullable().optional(),
    revocation_reason: z.string().nullable().optional(),
    replaced_by_certificate_id: z.string().nullable().optional(),
    notes: z.string().nullable().optional(),
  }),
);
export type TerminalCertificate = z.infer<typeof terminalCertificateSchema>;

export const terminalCertificateListSchema =
  defineOpenApiSchema<"TerminalCertificateListResponse">()(
    z.object({
      items: z.array(terminalCertificateSchema),
      total: z.number().int().nonnegative(),
    }),
  );
export type TerminalCertificateList = z.infer<typeof terminalCertificateListSchema>;

/** 証明書の操作対象スコープ（法人管理画面・ベンダー管理画面）。 */
export type TerminalCertificateScope = "tenant" | "vendor";
