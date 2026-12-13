import type { Metadata } from "next";
import { Suspense } from "react";
import { DataSuccessionContainer } from "@/features/data-successions/DataSuccessionContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "データ承継",
  description: "自法人のデータ承継の下書き・承認・実行と照合結果を確認します。",
};

export default function TenantDataSuccessionsPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="データ承継を読み込み中…" showLabel />}>
        <DataSuccessionContainer scope="tenant" />
      </Suspense>
    </main>
  );
}
