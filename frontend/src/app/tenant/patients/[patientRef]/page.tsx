import type { Metadata } from "next";
import { Suspense } from "react";
import { PatientDetailContainer } from "@/features/medication-history/patient-detail/PatientDetailContainer";
import { TenantRouteFrame } from "@/features/tenant-home/TenantRouteFrame";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = { title: "患者詳細" };

export default async function TenantPatientDetailPage({
  params,
}: {
  params: Promise<{ patientRef: string }>;
}) {
  const { patientRef } = await params;
  return (
    <TenantRouteFrame title="患者詳細">
      <Suspense fallback={<Spinner size="lg" label="患者詳細を読み込み中…" showLabel />}>
        <PatientDetailContainer patientRef={patientRef} />
      </Suspense>
    </TenantRouteFrame>
  );
}
