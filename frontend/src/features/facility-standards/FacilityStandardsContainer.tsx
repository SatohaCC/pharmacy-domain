"use client";

import { useState } from "react";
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
  const [storeId, setStoreId] = useState("");
  const trimmed = storeId.trim();
  const enabled = trimmed.length > 0;
  const summariesQuery = useExternalSummaries(trimmed, enabled);
  const assessmentsQuery = useAssessments(trimmed, true);
  const notificationsQuery = useNotifications(trimmed, true);
  const registerMutation = useRegisterExternalSummary();
  const assessMutation = useAssessCompliance();
  const draftMutation = useDraftNotification();
  const transitionMutation = useTransitionNotification();

  const error =
    registerMutation.error instanceof Error
      ? registerMutation.error.message
      : assessMutation.error instanceof Error
        ? assessMutation.error.message
        : draftMutation.error instanceof Error
          ? draftMutation.error.message
          : transitionMutation.error instanceof Error
            ? transitionMutation.error.message
            : null;
  const isWorking =
    registerMutation.isPending ||
    assessMutation.isPending ||
    draftMutation.isPending ||
    transitionMutation.isPending;

  if (summariesQuery.isLoading || assessmentsQuery.isLoading || notificationsQuery.isLoading) {
    return <Spinner size="lg" label="施設基準を読み込み中…" showLabel />;
  }

  return (
    <FacilityStandardsWorkspace
      storeId={storeId}
      summaries={summariesQuery.data ?? []}
      assessments={assessmentsQuery.data?.items ?? []}
      notifications={notificationsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      onStoreIdChange={setStoreId}
      onRegisterSummary={(input) => registerMutation.mutate(input)}
      onAssess={(input) => assessMutation.mutate(input)}
      onDraft={(input) => draftMutation.mutate(input)}
      onTransition={(notificationId, action) =>
        transitionMutation.mutate({ notificationId, action })
      }
    />
  );
}
