import type { ReactNode } from "react";
import { VendorConsoleShell } from "@/features/auth/VendorConsoleShell";

/** ベンダーログイン後画面の共通永続レイアウト（ヘッダー非再レンダリング・認証ガード・単一 main）。 */
export default function VendorConsoleLayout({ children }: Readonly<{ children: ReactNode }>) {
  return <VendorConsoleShell>{children}</VendorConsoleShell>;
}
