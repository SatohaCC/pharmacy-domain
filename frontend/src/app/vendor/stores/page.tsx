import type { Metadata } from "next";
import { redirect } from "next/navigation";

export const metadata: Metadata = { title: "店舗管理" };

export default function VendorStoresPage() {
  redirect("/vendor/corporations");
}
