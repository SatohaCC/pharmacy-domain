"use client";

import { useState } from "react";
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

  const mutationError =
    registerMutation.error instanceof Error
      ? registerMutation.error.message
      : updateMutation.error instanceof Error
        ? updateMutation.error.message
        : null;
  const listError =
    designationsQuery.error instanceof Error ? designationsQuery.error.message : null;
  // mutation エラーと一覧取得エラーが同時に発生しても一覧エラーを隠さず、重複文言は除いて結合する。
  const error = Array.from(new Set([mutationError, listError].filter(Boolean))).join(" / ") || null;
  const isWorking = registerMutation.isPending || updateMutation.isPending;

  function resetMutations() {
    registerMutation.reset();
    updateMutation.reset();
  }

  return (
    <PublicProgramDesignationsWorkspace
      storeId={storeId}
      asOf={asOf}
      designations={designationsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      isLoadingList={designationsQuery.isLoading}
      onStoreIdChange={setStoreId}
      onAsOfChange={setAsOf}
      onRegister={(input) => {
        resetMutations();
        registerMutation.mutate(input);
      }}
      onUpdate={(input, options) => {
        resetMutations();
        updateMutation.mutate(input, { onSuccess: options?.onSuccess });
      }}
    />
  );
}
