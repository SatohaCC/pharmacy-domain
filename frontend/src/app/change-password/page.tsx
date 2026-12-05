import type { Metadata } from "next";
import { Suspense } from "react";
import { ForcePasswordChangeContainer } from "@/features/auth/ForcePasswordChangeContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "初回パスワードの変更",
};

export default function ForcePasswordChangePage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="画面を読み込み中…" showLabel />}>
        <ForcePasswordChangeContainer />
      </Suspense>
    </main>
  );
}
