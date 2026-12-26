import type { Metadata } from "next";
import { Suspense } from "react";
import { MedicationHistoryContainer } from "@/features/medication-history/MedicationHistoryContainer";
import { TenantRouteFrame } from "@/features/tenant-home/TenantRouteFrame";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "薬歴業務",
  description:
    "同一テナントの薬歴を閲覧し、下書き・確定・確定後の追記訂正・NSIPS差分確認・関連・店舗間引継ぎを行います。",
};

export default function TenantMedicationHistoryPage() {
  return (
    <TenantRouteFrame title="薬歴業務">
      <Suspense fallback={<Spinner size="lg" label="薬歴業務を読み込み中…" showLabel />}>
        <MedicationHistoryContainer />
      </Suspense>
    </TenantRouteFrame>
  );
}
