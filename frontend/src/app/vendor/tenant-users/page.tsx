import type { Metadata } from "next";
import { Suspense } from "react";
import { VendorTenantUsersContainer } from "@/features/auth/VendorTenantUsersContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "法人ユーザー検索",
  description: "導入法人のユーザーを横断検索し、ユーザー詳細へ遷移します。",
};

export default function VendorTenantUsersPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="法人ユーザー検索を読み込み中…" showLabel />}>
        <VendorTenantUsersContainer />
      </Suspense>
    </main>
  );
}
