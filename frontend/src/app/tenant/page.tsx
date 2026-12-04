import type { Metadata } from "next";
import { TenantHomeContainer } from "@/features/tenant-home/TenantHomeContainer";

export const metadata: Metadata = { title: "法人ホーム" };

export default function TenantHomePage() {
  return <TenantHomeContainer />;
}
