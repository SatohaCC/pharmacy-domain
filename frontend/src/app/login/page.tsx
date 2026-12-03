import type { Metadata } from "next";
import { Suspense } from "react";
import { TenantLoginContainer } from "@/features/auth/TenantLoginContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "法人ユーザーログイン",
  description: "薬局法人アカウントでログインします。",
};

export default function TenantLoginPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="画面を読み込み中…" showLabel />}>
        <TenantLoginContainer />
      </Suspense>
    </main>
  );
}
