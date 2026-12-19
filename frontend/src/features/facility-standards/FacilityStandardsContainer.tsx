"use client";

import { useState } from "react";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { FacilityStandardsScope } from "./api";
import { FacilityStandardsWorkspace } from "./FacilityStandardsWorkspace";
import {
  useAssessCompliance,
  useAssessments,
  useDraftNotification,
  useExternalSummaries,
  useNotification,
  useNotifications,
  useRegisterExternalSummary,
  useTransitionNotification,
} from "./useFacilityStandards";

/** 施設基準管理画面のコンテナ。vendor スコープでは参照専用（GET のみ）で動作する。 */
export function FacilityStandardsContainer({
  scope = "tenant",
}: {
  scope?: FacilityStandardsScope;
}) {
  const auth = useScopeAuthGuard(scope);
  const readOnly = scope === "vendor";
  const [storeId, setStoreId] = useState("");
  const [selectedNotificationId, setSelectedNotificationId] = useState<string | null>(null);
  const trimmed = storeId.trim();
  const enabled = auth.ready && trimmed.length > 0;
  // 外部実績サマリーはテナント専用 API のため、ベンダー参照時は取得しない。
  const summariesQuery = useExternalSummaries(trimmed, enabled && !readOnly);
  const assessmentsQuery = useAssessments(scope, trimmed, auth.ready);
  const notificationsQuery = useNotifications(scope, trimmed, auth.ready);
  const notificationDetailQuery = useNotification(
    scope,
    selectedNotificationId ?? "",
    readOnly && selectedNotificationId !== null && auth.ready,
  );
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
          : notificationDetailQuery.error instanceof Error
            ? notificationDetailQuery.error.message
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
      readOnly={readOnly}
      selectedNotification={notificationDetailQuery.data ?? null}
      isLoadingNotificationDetail={notificationDetailQuery.isLoading}
      onSelectNotification={readOnly ? setSelectedNotificationId : undefined}
      onStoreIdChange={(value) => {
        setStoreId(value);
        // 店舗を変更したら選択中の届出詳細を残さない（別店舗の詳細が絞り込み下に残るのを防ぐ）。
        setSelectedNotificationId(null);
      }}
      onRegisterSummary={
        readOnly
          ? undefined
          : (input) => {
              resetMutations();
              registerMutation.mutate(input);
            }
      }
      onAssess={
        readOnly
          ? undefined
          : (input) => {
              resetMutations();
              assessMutation.mutate(input);
            }
      }
      onDraft={
        readOnly
          ? undefined
          : (input) => {
              resetMutations();
              draftMutation.mutate(input);
            }
      }
      onTransition={
        readOnly
          ? undefined
          : (notificationId, action) => {
              resetMutations();
              transitionMutation.mutate({ notificationId, action });
            }
      }
    />
  );
}
