import type { Metadata } from "next";
import { Suspense } from "react";
import { ReimbursementMasterRolloutsContainer } from "@/features/reimbursement-master-rollouts/ReimbursementMasterRolloutsContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "算定用マスタ配信",
  description: "算定用マスタを配信し、店舗ごとの適用結果を確認します。",
};

export default function VendorReimbursementMasterRolloutsPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="算定用マスタ配信を読み込み中…" showLabel />}>
        <ReimbursementMasterRolloutsContainer />
      </Suspense>
    </main>
  );
}
