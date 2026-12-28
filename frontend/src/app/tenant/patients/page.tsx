import type { Metadata } from "next";
import { Suspense } from "react";
import { PatientDirectoryContainer } from "@/features/medication-history/PatientDirectoryContainer";
import { TenantRouteFrame } from "@/features/tenant-home/TenantRouteFrame";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = { title: "患者一覧" };

export default function TenantPatientsPage() {
  return (
    <TenantRouteFrame title="患者一覧">
      <Suspense fallback={<Spinner size="lg" label="患者一覧を読み込み中…" showLabel />}>
        <PatientDirectoryContainer mode="list" />
      </Suspense>
    </TenantRouteFrame>
  );
}
