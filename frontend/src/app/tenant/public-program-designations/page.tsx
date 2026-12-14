import type { Metadata } from "next";
import { Suspense } from "react";
import { PublicProgramDesignationsContainer } from "@/features/public-program-designations/PublicProgramDesignationsContainer";
import { Spinner } from "@/shared/ui/spinner/Spinner";

export const metadata: Metadata = {
  title: "公費負担医療などの指定登録",
  description: "公費負担医療・労災・介護保険の指定を店舗別・制度別に登録・更新します。",
};

export default function TenantPublicProgramDesignationsPage() {
  return (
    <main id="main-content" tabIndex={-1}>
      <Suspense fallback={<Spinner size="lg" label="公費指定を読み込み中…" showLabel />}>
        <PublicProgramDesignationsContainer />
      </Suspense>
    </main>
  );
}
