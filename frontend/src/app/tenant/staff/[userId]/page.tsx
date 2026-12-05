import type { Metadata } from "next";
import { Suspense } from "react";
import { TenantUserDetailContainer } from "@/features/staff/TenantUserDetailContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = { title: "ユーザー詳細" };

export default async function TenantUserDetailPage({
  params,
}: {
  params: Promise<{ userId: string }>;
}) {
  const { userId } = await params;
  return (
    <Suspense
      fallback={
        <main id="main-content" tabIndex={-1}>
          <Spinner size="lg" label="ユーザー詳細を読み込み中…" showLabel />
        </main>
      }
    >
      <TenantUserDetailContainer userId={userId} />
    </Suspense>
  );
}
