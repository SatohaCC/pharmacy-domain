"use client";

import { useState } from "react";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { DataSuccessionScope } from "./api";
import { DataSuccessionWorkspace } from "./DataSuccessionWorkspace";
import {
  useApproveSuccession,
  useExecuteSuccession,
  useInitiateSuccession,
  useRecordSuccessionCopy,
  useRetroactiveCheck,
  useSuccession,
  useSuccessions,
} from "./useDataSuccessions";

/** データ承継画面のコンテナ。 */
export function DataSuccessionContainer({ scope }: { scope: DataSuccessionScope }) {
  const listQuery = useSuccessions(scope, {}, true);
  const initiateMutation = useInitiateSuccession(scope);
  const approveMutation = useApproveSuccession(scope);
  const executeMutation = useExecuteSuccession(scope);
  const copyMutation = useRecordSuccessionCopy(scope);
  const [retroactiveKey, setRetroactiveKey] = useState<{
    successionId: string;
    recordDate: string;
  } | null>(null);
  const retroactiveQuery = useRetroactiveCheck(
    scope,
    retroactiveKey?.successionId ?? "",
    retroactiveKey?.recordDate ?? "",
    true,
    retroactiveKey !== null,
  );
  const retroactiveTargetQuery = useSuccession(
    scope,
    retroactiveKey?.successionId ?? "",
    retroactiveKey !== null,
  );

  if (listQuery.isLoading) {
    return <Spinner size="lg" label="データ承継を読み込み中…" showLabel />;
  }

  const firstError = [initiateMutation, approveMutation, executeMutation, copyMutation].find(
    (mutation) => mutation.error instanceof Error,
  );
  const isWorking =
    initiateMutation.isPending ||
    approveMutation.isPending ||
    executeMutation.isPending ||
    copyMutation.isPending;

  return (
    <DataSuccessionWorkspace
      successions={listQuery.data?.items ?? []}
      isLoading={false}
      operationError={firstError?.error instanceof Error ? firstError.error.message : null}
      retroactiveAllowed={retroactiveQuery.data ? retroactiveQuery.data.allowed : null}
      retroactiveError={
        retroactiveQuery.error instanceof Error ? retroactiveQuery.error.message : null
      }
      retroactiveSuccession={retroactiveTargetQuery.data ?? null}
      isWorking={isWorking}
      onInitiate={(input) => initiateMutation.mutate(input)}
      onApprove={(successionId) => approveMutation.mutate({ successionId })}
      onExecute={(successionId, idempotencyKey) =>
        executeMutation.mutate({ successionId, idempotencyKey })
      }
      onRecordCopy={(successionId, sourceStoreId, targetStoreId) =>
        copyMutation.mutate({ successionId, sourceStoreId, targetStoreId })
      }
      onCheckRetroactive={(successionId, recordDate, confirmed) => {
        if (confirmed) {
          setRetroactiveKey({ successionId, recordDate });
        }
      }}
    />
  );
}
