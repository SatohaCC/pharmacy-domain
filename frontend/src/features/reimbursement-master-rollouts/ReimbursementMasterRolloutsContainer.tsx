"use client";

import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { ReimbursementMasterRolloutsWorkspace } from "./ReimbursementMasterRolloutsWorkspace";
import {
  useMarkStoreMasterApplicationApplied,
  useMarkStoreMasterApplicationFailed,
  useRegisterReimbursementMasterRollout,
  useReimbursementMasterRollouts,
  useRetryStoreMasterApplication,
} from "./useReimbursementMasterRollouts";

/** 算定用マスタ配信画面のコンテナ。 */
export function ReimbursementMasterRolloutsContainer() {
  const auth = useScopeAuthGuard("vendor");
  const rolloutsQuery = useReimbursementMasterRollouts(auth.ready);
  const registerMutation = useRegisterReimbursementMasterRollout();
  const appliedMutation = useMarkStoreMasterApplicationApplied();
  const failedMutation = useMarkStoreMasterApplicationFailed();
  const retryMutation = useRetryStoreMasterApplication();

  const mutationError =
    registerMutation.error instanceof Error
      ? registerMutation.error.message
      : appliedMutation.error instanceof Error
        ? appliedMutation.error.message
        : failedMutation.error instanceof Error
          ? failedMutation.error.message
          : retryMutation.error instanceof Error
            ? retryMutation.error.message
            : null;
  const listError = rolloutsQuery.error instanceof Error ? rolloutsQuery.error.message : null;
  // mutation エラーと一覧取得エラーが同時に発生しても一覧エラーを隠さず、重複文言は除いて結合する。
  const error = Array.from(new Set([mutationError, listError].filter(Boolean))).join(" / ") || null;
  const isWorking =
    registerMutation.isPending ||
    appliedMutation.isPending ||
    failedMutation.isPending ||
    retryMutation.isPending;

  function resetMutations() {
    registerMutation.reset();
    appliedMutation.reset();
    failedMutation.reset();
    retryMutation.reset();
  }

  if (!auth.ready) {
    return <Spinner size="lg" label="認証状態を確認中…" showLabel />;
  }

  if (rolloutsQuery.isLoading) {
    return <Spinner size="lg" label="算定用マスタ配信を読み込み中…" showLabel />;
  }

  return (
    <ReimbursementMasterRolloutsWorkspace
      rollouts={rolloutsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      onRegister={(input) => {
        resetMutations();
        registerMutation.mutate(input);
      }}
      onApplied={(input) => {
        resetMutations();
        appliedMutation.mutate(input);
      }}
      onFailed={(input) => {
        resetMutations();
        failedMutation.mutate(input);
      }}
      onRetry={(input) => {
        resetMutations();
        retryMutation.mutate(input);
      }}
    />
  );
}
