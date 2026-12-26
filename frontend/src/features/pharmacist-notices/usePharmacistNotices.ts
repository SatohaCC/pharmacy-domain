"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  draftPharmacistNotice,
  fetchPharmacistNotice,
  fetchPharmacistNotices,
  type PharmacistNoticesApiMode,
  type PharmacistNoticesScope,
  transitionPharmacistNotice,
} from "./api";

const pharmacistNoticeKeys = {
  all: ["pharmacist-notices"] as const,
  notices: (scope: PharmacistNoticesScope, storeId: string, staffId: string) =>
    ["pharmacist-notices", scope, "notices", storeId, staffId] as const,
  notice: (scope: PharmacistNoticesScope, noticeId: string) =>
    ["pharmacist-notices", scope, "notice", noticeId] as const,
};

/** 薬剤師異動届出の履歴を取得する。 */
export function usePharmacistNotices(
  scope: PharmacistNoticesScope,
  storeId: string,
  staffId: string,
  enabled: boolean,
) {
  return useAppQuery({
    queryKey: pharmacistNoticeKeys.notices(scope, storeId, staffId),
    queryFn: ({ signal }) =>
      fetchPharmacistNotices(
        scope,
        {
          store_id: storeId.trim().length > 0 ? storeId : undefined,
          staff_id: staffId.trim().length > 0 ? staffId : undefined,
        },
        signal,
      ),
    enabled,
    retry: false,
  });
}

/** 薬剤師異動届出1件の最新改訂を取得する。 */
export function usePharmacistNotice(
  scope: PharmacistNoticesScope,
  noticeId: string,
  enabled: boolean,
) {
  return useAppQuery({
    queryKey: pharmacistNoticeKeys.notice(scope, noticeId),
    queryFn: ({ signal }) => fetchPharmacistNotice(scope, noticeId, signal),
    enabled: enabled && noticeId.trim().length > 0,
    retry: false,
  });
}

/** 薬剤師異動届出の下書きを作成する。 */
export function useDraftPharmacistNotice(apiMode: PharmacistNoticesApiMode = "admin") {
  return useAppMutation({
    mutationFn: (input: Parameters<typeof draftPharmacistNotice>[0]) =>
      draftPharmacistNotice(input, apiMode),
    invalidateKeys: [pharmacistNoticeKeys.all],
  });
}

/** 届出の状態遷移を実行する。 */
export function useTransitionPharmacistNotice(apiMode: PharmacistNoticesApiMode = "admin") {
  return useAppMutation({
    mutationFn: (input: {
      noticeId: string;
      action: "submit" | "accept" | "return";
      body?: { submission_copy_refs?: string[]; return_reason?: string };
    }) => transitionPharmacistNotice(input.noticeId, input.action, input.body, apiMode),
    invalidateKeys: [pharmacistNoticeKeys.all],
  });
}
