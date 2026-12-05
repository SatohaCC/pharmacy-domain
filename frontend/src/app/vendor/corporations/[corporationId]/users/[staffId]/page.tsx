import type { Metadata } from "next";
import { Suspense } from "react";
import { VendorTenantUserDetailContainer } from "@/features/auth/VendorTenantUserDetailContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "法人ユーザー詳細",
  description: "導入法人のユーザー詳細・所属情報を確認します。",
};

export default async function VendorTenantUserDetailPage({
  params,
}: {
  params: Promise<{ corporationId: string; staffId: string }>;
}) {
  const { corporationId, staffId } = await params;
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="ユーザー詳細を読み込み中…" showLabel />}>
        <VendorTenantUserDetailContainer corporationId={corporationId} staffId={staffId} />
      </Suspense>
    </main>
  );
}
