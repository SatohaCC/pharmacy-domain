import type { Metadata } from "next";
import { VendorDefaultJobTitlesContainer } from "@/features/staff/VendorDefaultJobTitlesContainer";

export const metadata: Metadata = {
  title: "デフォルト職種・既定権限",
  description: "新規法人作成時に自動で反映されるデフォルト職種と既定権限を管理します。",
};

/** ベンダー管理のデフォルト職種・既定権限管理ページ。 */
export default function VendorDefaultJobTitlesPage() {
  return <VendorDefaultJobTitlesContainer />;
}
