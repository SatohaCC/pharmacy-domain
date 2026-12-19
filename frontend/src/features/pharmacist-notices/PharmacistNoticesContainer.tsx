"use client";

import { useState } from "react";
import { useScopeAuthGuard } from "@/features/auth/useScopeAuthGuard";
import { Spinner } from "@/shared/ui/spinner/Spinner";
import type { PharmacistNoticesScope } from "./api";
import { PharmacistNoticesWorkspace } from "./PharmacistNoticesWorkspace";
import {
  useDraftPharmacistNotice,
  usePharmacistNotice,
  usePharmacistNotices,
  useTransitionPharmacistNotice,
} from "./usePharmacistNotices";

/** 薬剤師異動届出追跡画面のコンテナ。vendor スコープでは参照専用（GET のみ）で動作する。 */
export function PharmacistNoticesContainer({
  scope = "tenant",
}: {
  scope?: PharmacistNoticesScope;
}) {
  const auth = useScopeAuthGuard(scope);
  const readOnly = scope === "vendor";
  const [storeId, setStoreId] = useState("");
  const [staffId, setStaffId] = useState("");
  const [selectedNoticeId, setSelectedNoticeId] = useState<string | null>(null);
  const noticesQuery = usePharmacistNotices(scope, storeId.trim(), staffId.trim(), auth.ready);
  const noticeDetailQuery = usePharmacistNotice(
    scope,
    selectedNoticeId ?? "",
    readOnly && selectedNoticeId !== null && auth.ready,
  );
  const draftMutation = useDraftPharmacistNotice();
  const transitionMutation = useTransitionPharmacistNotice();

  const mutationError =
    draftMutation.error instanceof Error
      ? draftMutation.error.message
      : transitionMutation.error instanceof Error
        ? transitionMutation.error.message
        : null;
  const listError =
    noticesQuery.error instanceof Error
      ? noticesQuery.error.message
      : noticeDetailQuery.error instanceof Error
        ? noticeDetailQuery.error.message
        : null;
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
      readOnly={readOnly}
      selectedNotice={noticeDetailQuery.data ?? null}
      isLoadingNoticeDetail={noticeDetailQuery.isLoading}
      onSelectNotice={readOnly ? setSelectedNoticeId : undefined}
      onStoreIdChange={(value) => {
        setStoreId(value);
        // 絞り込みを変更したら選択中の届出詳細を残さない（別条件の詳細が残るのを防ぐ）。
        setSelectedNoticeId(null);
      }}
      onStaffIdChange={(value) => {
        setStaffId(value);
        setSelectedNoticeId(null);
      }}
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
          : (noticeId, action, body) => {
              resetMutations();
              transitionMutation.mutate({ noticeId, action, body });
            }
      }
    />
  );
}
