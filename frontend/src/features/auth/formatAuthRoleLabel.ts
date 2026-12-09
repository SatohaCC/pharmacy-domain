import type { AuthRole } from "./schemas";

/** 認証ロールの表示用ラベルを返す。 */
export function formatAuthRoleLabel(role: AuthRole): string {
  switch (role) {
    case "vendor_admin":
      return "管理者";
    case "vendor_member":
      return "一般社員";
    case "tenant_admin":
      return "薬局管理者";
    case "tenant_viewer":
      return "法人一般者（閲覧専用）";
  }
}
