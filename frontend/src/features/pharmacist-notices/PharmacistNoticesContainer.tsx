"use client";

import { useState } from "react";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { PharmacistNoticesWorkspace } from "./PharmacistNoticesWorkspace";
import {
  useDraftPharmacistNotice,
  usePharmacistNotices,
  useTransitionPharmacistNotice,
} from "./usePharmacistNotices";

/** 薬剤師異動届出追跡画面のコンテナ。 */
export function PharmacistNoticesContainer() {
  const auth = useScopeAuthGuard("tenant");
  const [storeId, setStoreId] = useState("");
  const [staffId, setStaffId] = useState("");
  const noticesQuery = usePharmacistNotices(storeId.trim(), staffId.trim(), auth.ready);
  const draftMutation = useDraftPharmacistNotice();
  const transitionMutation = useTransitionPharmacistNotice();

  const mutationError =
    draftMutation.error instanceof Error
      ? draftMutation.error.message
      : transitionMutation.error instanceof Error
        ? transitionMutation.error.message
        : null;
  const listError = noticesQuery.error instanceof Error ? noticesQuery.error.message : null;
  // mutation エラーと一覧取得エラーが同時に発生しても一覧エラーを隠さず、重複文言は除いて結合する。
  const error = Array.from(new Set([mutationError, listError].filter(Boolean))).join(" / ") || null;
  const isWorking = draftMutation.isPending || transitionMutation.isPending;

  function resetMutations() {
    draftMutation.reset();
    transitionMutation.reset();
  }

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  return (
    <PharmacistNoticesWorkspace
      storeId={storeId}
      staffId={staffId}
      notices={noticesQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      isLoadingList={noticesQuery.isLoading}
      onStoreIdChange={setStoreId}
      onStaffIdChange={setStaffId}
      onDraft={(input) => {
        resetMutations();
        draftMutation.mutate(input);
      }}
      onTransition={(noticeId, action, body) => {
        resetMutations();
        transitionMutation.mutate({ noticeId, action, body });
      }}
    />
  );
}
