import type { Metadata } from "next";
import { MyProfessionalDevelopmentContainer } from "@/features/staff/MyProfessionalDevelopmentContainer";

export const metadata: Metadata = { title: "資格更新・研修・地域活動実績" };

export default function TenantProfessionalDevelopmentPage() {
  return <MyProfessionalDevelopmentContainer />;
}
