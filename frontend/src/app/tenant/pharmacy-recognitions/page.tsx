import type { Metadata } from "next";
import { Suspense } from "react";
import { PharmacyRecognitionsContainer } from "@/features/pharmacy-recognitions/PharmacyRecognitionsContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "薬局認定登録",
  description:
    "地域連携薬局・専門医療機関連携薬局・健康増進支援薬局等の薬局認定を登録・更新申請・認定確認します。",
};

export default function TenantPharmacyRecognitionsPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="薬局認定を読み込み中…" showLabel />}>
        <PharmacyRecognitionsContainer />
      </Suspense>
    </main>
  );
}
