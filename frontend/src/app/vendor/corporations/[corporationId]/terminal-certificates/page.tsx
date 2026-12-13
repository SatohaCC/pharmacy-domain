import type { Metadata } from "next";
import { VendorTerminalCertificatesContainer } from "@/features/terminal-certificates/VendorTerminalCertificatesContainer";

export const metadata: Metadata = {
  title: "端末証明書管理",
  description: "対象法人の端末クライアント証明書の発行・更新・失効と切替履歴の確認を行います。",
};

export default async function VendorTerminalCertificatesPage({
  params,
}: {
  params: Promise<{ corporationId: string }>;
}) {
  const { corporationId } = await params;
  return (
    <main id="main-content" tabIndex={-1}>
      <VendorTerminalCertificatesContainer corporationId={corporationId} />
    </main>
  );
}
