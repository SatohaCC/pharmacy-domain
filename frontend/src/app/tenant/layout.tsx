import type { ReactNode } from "react";
import { TenantConsoleShell } from "@/features/tenant-home/TenantConsoleShell";

/** テナントログイン後画面の共通永続レイアウト（ヘッダー非再レンダリング・認証ガード・単一 main）。 */
export default function TenantConsoleLayout({ children }: Readonly<{ children: ReactNode }>) {
  return <TenantConsoleShell>{children}</TenantConsoleShell>;
}
