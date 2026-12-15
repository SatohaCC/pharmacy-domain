"use client";

import { useState } from "react";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { FacilityStandardsWorkspace } from "./FacilityStandardsWorkspace";
import {
  useAssessCompliance,
  useAssessments,
  useDraftNotification,
  useExternalSummaries,
  useNotifications,
  useRegisterExternalSummary,
  useTransitionNotification,
} from "./useFacilityStandards";

/** 施設基準管理画面のコンテナ。 */
export function FacilityStandardsContainer() {
  const auth = useScopeAuthGuard("tenant");
  const [storeId, setStoreId] = useState("");
  const trimmed = storeId.trim();
  const enabled = auth.ready && trimmed.length > 0;
  const summariesQuery = useExternalSummaries(trimmed, enabled);
  const assessmentsQuery = useAssessments(trimmed, auth.ready);
  const notificationsQuery = useNotifications(trimmed, auth.ready);
  const registerMutation = useRegisterExternalSummary();
  const assessMutation = useAssessCompliance();
  const draftMutation = useDraftNotification();
  const transitionMutation = useTransitionNotification();

  const mutationError =
    registerMutation.error instanceof Error
      ? registerMutation.error.message
      : assessMutation.error instanceof Error
        ? assessMutation.error.message
        : draftMutation.error instanceof Error
          ? draftMutation.error.message
          : transitionMutation.error instanceof Error
            ? transitionMutation.error.message
            : null;
  const listError =
    summariesQuery.error instanceof Error
      ? summariesQuery.error.message
      : assessmentsQuery.error instanceof Error
        ? assessmentsQuery.error.message
        : notificationsQuery.error instanceof Error
          ? notificationsQuery.error.message
          : null;
  // mutation エラーと一覧取得エラーが同時に発生しても一覧エラーを隠さず、重複文言は除いて結合する。
  const error = Array.from(new Set([mutationError, listError].filter(Boolean))).join(" / ") || null;
  const isWorking =
    registerMutation.isPending ||
    assessMutation.isPending ||
    draftMutation.isPending ||
    transitionMutation.isPending;
  const isLoadingList =
    summariesQuery.isLoading || assessmentsQuery.isLoading || notificationsQuery.isLoading;

  function resetMutations() {
    registerMutation.reset();
    assessMutation.reset();
    draftMutation.reset();
    transitionMutation.reset();
  }

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  return (
    <FacilityStandardsWorkspace
      storeId={storeId}
      summaries={summariesQuery.data ?? []}
      assessments={assessmentsQuery.data?.items ?? []}
      notifications={notificationsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      isLoadingList={isLoadingList}
      onStoreIdChange={setStoreId}
      onRegisterSummary={(input) => {
        resetMutations();
        registerMutation.mutate(input);
      }}
      onAssess={(input) => {
        resetMutations();
        assessMutation.mutate(input);
      }}
      onDraft={(input) => {
        resetMutations();
        draftMutation.mutate(input);
      }}
      onTransition={(notificationId, action) => {
        resetMutations();
        transitionMutation.mutate({ notificationId, action });
      }}
    />
  );
}
