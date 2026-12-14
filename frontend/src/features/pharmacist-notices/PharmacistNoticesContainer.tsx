"use client";

import { useState } from "react";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import { PharmacistNoticesWorkspace } from "./PharmacistNoticesWorkspace";
import {
  useDraftPharmacistNotice,
  usePharmacistNotices,
  useTransitionPharmacistNotice,
} from "./usePharmacistNotices";

/** 薬剤師異動届出追跡画面のコンテナ。 */
export function PharmacistNoticesContainer() {
  const [storeId, setStoreId] = useState("");
  const [staffId, setStaffId] = useState("");
  const noticesQuery = usePharmacistNotices(storeId.trim(), staffId.trim(), true);
  const draftMutation = useDraftPharmacistNotice();
  const transitionMutation = useTransitionPharmacistNotice();

  const error =
    draftMutation.error instanceof Error
      ? draftMutation.error.message
      : transitionMutation.error instanceof Error
        ? transitionMutation.error.message
        : null;
  const isWorking = draftMutation.isPending || transitionMutation.isPending;

  if (noticesQuery.isLoading) {
    return <Spinner size="lg" label="薬剤師異動届出を読み込み中…" showLabel />;
  }

  return (
    <PharmacistNoticesWorkspace
      storeId={storeId}
      staffId={staffId}
      notices={noticesQuery.data?.items ?? []}
      actionError={error}
      isWorking={isWorking}
      onStoreIdChange={setStoreId}
      onStaffIdChange={setStaffId}
      onDraft={(input) => draftMutation.mutate(input)}
      onTransition={(noticeId, action, body) =>
        transitionMutation.mutate({ noticeId, action, body })
      }
    />
  );
}
