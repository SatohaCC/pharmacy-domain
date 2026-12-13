import type { Metadata } from "next";
import { Suspense } from "react";
import { DataSuccessionContainer } from "@/features/data-successions/DataSuccessionContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "データ承継",
  description: "譲渡・合併に伴うデータ承継の下書き・承認・実行と照合結果を確認します。",
};

export default function VendorDataSuccessionsPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="データ承継を読み込み中…" showLabel />}>
        <DataSuccessionContainer scope="vendor" />
      </Suspense>
    </main>
  );
}
