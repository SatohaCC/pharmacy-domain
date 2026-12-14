"use client";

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
  const rolloutsQuery = useReimbursementMasterRollouts(true);
  const registerMutation = useRegisterReimbursementMasterRollout();
  const appliedMutation = useMarkStoreMasterApplicationApplied();
  const failedMutation = useMarkStoreMasterApplicationFailed();
  const retryMutation = useRetryStoreMasterApplication();

  const error =
    registerMutation.error instanceof Error
      ? registerMutation.error.message
      : appliedMutation.error instanceof Error
        ? appliedMutation.error.message
        : failedMutation.error instanceof Error
          ? failedMutation.error.message
          : retryMutation.error instanceof Error
            ? retryMutation.error.message
            : rolloutsQuery.error instanceof Error
              ? rolloutsQuery.error.message
              : null;
  const isWorking =
    registerMutation.isPending ||
    appliedMutation.isPending ||
    failedMutation.isPending ||
    retryMutation.isPending;

  if (rolloutsQuery.isLoading) {
    return <Spinner size="lg" label="算定用マスタ配信を読み込み中…" showLabel />;
  }

  return (
    <ReimbursementMasterRolloutsWorkspace
      rollouts={rolloutsQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      onRegister={(input) => registerMutation.mutate(input)}
      onApplied={(input) => appliedMutation.mutate(input)}
      onFailed={(input) => failedMutation.mutate(input)}
      onRetry={(input) => retryMutation.mutate(input)}
    />
  );
}
