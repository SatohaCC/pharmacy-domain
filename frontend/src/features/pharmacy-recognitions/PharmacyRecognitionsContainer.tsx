"use client";

import { useState } from "react";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { fetchMyAccess } from "@/features/staff/api";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { PharmacyRecognitionsWorkspace } from "./PharmacyRecognitionsWorkspace";
import {
  type PharmacyRecognitionApiMode,
  useConfirmPharmacyRecognition,
  usePharmacyRecognitions,
  useRegisterPharmacyRecognition,
  useUpdatePharmacyRecognition,
} from "./usePharmacyRecognitions";

/** 薬局認定画面のコンテナ。店舗管理者は店舗管理者向け API 経路で操作する。 */
export function PharmacyRecognitionsContainer() {
  const auth = useScopeAuthGuard("tenant");
  const [storeId, setStoreId] = useState("");
  const [asOf, setAsOf] = useState("");
  const user = auth.user;
  const myAccess = useAppQuery({
    queryKey: ["auth", "access", "me", user?.id ?? ""],
    queryFn: ({ signal }) => fetchMyAccess(signal),
    enabled: Boolean(auth.ready && user?.tenant_id),
    retry: false,
  });
  const apiMode: PharmacyRecognitionApiMode =
    myAccess.data && !myAccess.data.is_corporation_admin ? "store-admin" : "admin";
  const recognitionsQuery = usePharmacyRecognitions(storeId.trim(), asOf.trim(), auth.ready);
  const registerMutation = useRegisterPharmacyRecognition(apiMode);
  const updateMutation = useUpdatePharmacyRecognition(apiMode);
  const confirmMutation = useConfirmPharmacyRecognition(apiMode);

  const mutationError =
    registerMutation.error instanceof Error
      ? registerMutation.error.message
      : updateMutation.error instanceof Error
        ? updateMutation.error.message
        : confirmMutation.error instanceof Error
          ? confirmMutation.error.message
          : null;
  const listError =
    recognitionsQuery.error instanceof Error ? recognitionsQuery.error.message : null;
  // mutation エラーと一覧取得エラーが同時に発生しても一覧エラーを隠さず、重複文言は除いて結合する。
  const error = Array.from(new Set([mutationError, listError].filter(Boolean))).join(" / ") || null;
  const isWorking =
    registerMutation.isPending || updateMutation.isPending || confirmMutation.isPending;

  function resetMutations() {
    registerMutation.reset();
    updateMutation.reset();
    confirmMutation.reset();
  }

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  return (
    <PharmacyRecognitionsWorkspace
      storeId={storeId}
      asOf={asOf}
      recognitions={recognitionsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      isLoadingList={recognitionsQuery.isLoading}
      onStoreIdChange={setStoreId}
      onAsOfChange={setAsOf}
      onRegister={(input) => {
        resetMutations();
        registerMutation.mutate(input);
      }}
      onUpdate={(input) => {
        resetMutations();
        updateMutation.mutate(input);
      }}
      onConfirm={(input) => {
        resetMutations();
        confirmMutation.mutate(input);
      }}
    />
  );
}
