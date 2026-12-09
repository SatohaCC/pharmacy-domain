import { z } from "zod";
import { defineOpenApiSchema } from "@/shared/lib/api/zodResponse";

export const affiliationTypeSchema = z.enum(["vendor", "tenant"]);
export type AffiliationType = z.infer<typeof affiliationTypeSchema>;

export const authRoleSchema = z.enum([
  "vendor_admin",
  "vendor_member",
  "tenant_admin",
  "tenant_viewer",
]);
export type AuthRole = z.infer<typeof authRoleSchema>;

export const vendorAssignableRoleSchema = z.enum(["vendor_admin", "vendor_member"]);
export type VendorAssignableRole = z.infer<typeof vendorAssignableRoleSchema>;

export const authUserStatusSchema = z.enum(["active", "disabled"]);
export type AuthUserStatus = z.infer<typeof authUserStatusSchema>;

export const authUserSchema = defineOpenApiSchema<"AuthUserResponse">()(
  z.object({
    id: z.string().min(1),
    email: z.string().email().nullable(),
    login_id: z.string().nullable().optional(),
    display_name: z.string().min(1),
    affiliation_type: affiliationTypeSchema,
    tenant_id: z.string().nullable(),
    roles: z.array(authRoleSchema),
    status: authUserStatusSchema,
    created_at: z.string(),
    updated_at: z.string(),
    valid_until: z.string().nullable().optional(),
    must_change_password: z.boolean().optional(),
  }),
);
export type AuthUser = z.infer<typeof authUserSchema>;

export const authSessionSchema = defineOpenApiSchema<"AuthSessionResponse">()(
  z.object({
    user: authUserSchema,
    access_token_expires_in_seconds: z.number().int().positive(),
    refresh_token_expires_in_seconds: z.number().int().positive(),
  }),
);
export type AuthSession = z.infer<typeof authSessionSchema>;

export const authUserListSchema = defineOpenApiSchema<"AuthUserListResponse">()(
  z.object({
    items: z.array(authUserSchema),
    total: z.number().int().nonnegative(),
  }),
);
export type AuthUserList = z.infer<typeof authUserListSchema>;
