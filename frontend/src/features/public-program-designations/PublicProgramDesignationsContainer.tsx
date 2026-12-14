"use client";

import { useState } from "react";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { PublicProgramDesignationsWorkspace } from "./PublicProgramDesignationsWorkspace";
import {
  usePublicProgramDesignations,
  useRegisterPublicProgramDesignation,
  useUpdatePublicProgramDesignation,
} from "./usePublicProgramDesignations";

/** 公費負担医療・労災・介護指定画面のコンテナ。 */
export function PublicProgramDesignationsContainer() {
  const [storeId, setStoreId] = useState("");
  const [asOf, setAsOf] = useState("");
  const designationsQuery = usePublicProgramDesignations(storeId.trim(), asOf.trim(), true);
  const registerMutation = useRegisterPublicProgramDesignation();
  const updateMutation = useUpdatePublicProgramDesignation();

  const error =
    registerMutation.error instanceof Error
      ? registerMutation.error.message
      : updateMutation.error instanceof Error
        ? updateMutation.error.message
        : null;
  const isWorking = registerMutation.isPending || updateMutation.isPending;

  if (designationsQuery.isLoading) {
    return <Spinner size="lg" label="公費指定を読み込み中…" showLabel />;
  }

  return (
    <PublicProgramDesignationsWorkspace
      storeId={storeId}
      asOf={asOf}
      designations={designationsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      onStoreIdChange={setStoreId}
      onAsOfChange={setAsOf}
      onRegister={(input) => registerMutation.mutate(input)}
      onUpdate={(input) => updateMutation.mutate(input)}
    />
  );
}
