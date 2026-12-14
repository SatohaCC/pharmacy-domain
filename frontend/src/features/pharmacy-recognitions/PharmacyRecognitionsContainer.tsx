"use client";

import { useState } from "react";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { PharmacyRecognitionsWorkspace } from "./PharmacyRecognitionsWorkspace";
import {
  useConfirmPharmacyRecognition,
  usePharmacyRecognitions,
  useRegisterPharmacyRecognition,
  useUpdatePharmacyRecognition,
} from "./usePharmacyRecognitions";

/** 薬局認定画面のコンテナ。 */
export function PharmacyRecognitionsContainer() {
  const [storeId, setStoreId] = useState("");
  const [asOf, setAsOf] = useState("");
  const recognitionsQuery = usePharmacyRecognitions(storeId.trim(), asOf.trim(), true);
  const registerMutation = useRegisterPharmacyRecognition();
  const updateMutation = useUpdatePharmacyRecognition();
  const confirmMutation = useConfirmPharmacyRecognition();

  const error =
    registerMutation.error instanceof Error
      ? registerMutation.error.message
      : updateMutation.error instanceof Error
        ? updateMutation.error.message
        : confirmMutation.error instanceof Error
          ? confirmMutation.error.message
          : null;
  const isWorking =
    registerMutation.isPending || updateMutation.isPending || confirmMutation.isPending;

  if (recognitionsQuery.isLoading) {
    return <Spinner size="lg" label="薬局認定を読み込み中…" showLabel />;
  }

  return (
    <PharmacyRecognitionsWorkspace
      storeId={storeId}
      asOf={asOf}
      recognitions={recognitionsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      onStoreIdChange={setStoreId}
      onAsOfChange={setAsOf}
      onRegister={(input) => registerMutation.mutate(input)}
      onUpdate={(input) => updateMutation.mutate(input)}
      onConfirm={(input) => confirmMutation.mutate(input)}
    />
  );
}
