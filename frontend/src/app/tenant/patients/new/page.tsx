import type { Metadata } from "next";
import { Suspense } from "react";
import { PatientDirectoryContainer } from "@/features/medication-history/PatientDirectoryContainer";
import { TenantRouteFrame } from "@/features/tenant-home/TenantRouteFrame";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = { title: "患者登録" };

export default function TenantPatientRegistrationPage() {
  return (
    <TenantRouteFrame title="患者登録">
      <Suspense fallback={<Spinner size="lg" label="患者登録を読み込み中…" showLabel />}>
        <PatientDirectoryContainer mode="register" />
      </Suspense>
    </TenantRouteFrame>
  );
}
