import type { Metadata } from "next";
import { TenantTerminalCertificatesContainer } from "@/features/terminal-certificates/TenantTerminalCertificatesContainer";

export const metadata: Metadata = {
  title: "端末証明書管理",
  description: "自法人の端末クライアント証明書の発行・更新・失効と切替履歴の確認を行います。",
};

export default function TenantTerminalCertificatesPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <TenantTerminalCertificatesContainer />
    </main>
  );
}
