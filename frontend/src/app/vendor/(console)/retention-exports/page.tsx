import type { Metadata } from "next";
import { Suspense } from "react";
import { VendorPageFrame } from "@/features/auth/VendorPageFrame";
import { RetentionExportContainer } from "@/features/retention-exports/RetentionExportContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "法定保存データ出力",
  description: "解約・廃業時の法定保存データ出力の承認・出力・引渡し・受領・復元確認を行います。",
};

export default function VendorRetentionExportsPage() {
  return (
    <VendorPageFrame title="法定保存データ出力" breadcrumbs={[{ label: "法定保存データ出力" }]}>
      <Suspense fallback={<Spinner size="lg" label="法定保存出力を読み込み中…" showLabel />}>
        <RetentionExportContainer scope="vendor" />
      </Suspense>
    </VendorPageFrame>
  );
}
