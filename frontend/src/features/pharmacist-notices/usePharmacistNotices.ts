"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import { draftPharmacistNotice, fetchPharmacistNotices, transitionPharmacistNotice } from "./api";

const pharmacistNoticeKeys = {
  all: ["pharmacist-notices"] as const,
  notices: (storeId: string, staffId: string) =>
    ["pharmacist-notices", "notices", storeId, staffId] as const,
};

/** 薬剤師異動届出の履歴を取得する。 */
export function usePharmacistNotices(storeId: string, staffId: string, enabled: boolean) {
  return useAppQuery({
    queryKey: pharmacistNoticeKeys.notices(storeId, staffId),
    queryFn: ({ signal }) =>
      fetchPharmacistNotices(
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

/** 薬剤師異動届出の下書きを作成する。 */
export function useDraftPharmacistNotice() {
  return useAppMutation({
    mutationFn: draftPharmacistNotice,
    invalidateKeys: [pharmacistNoticeKeys.all],
  });
}

/** 届出の状態遷移を実行する。 */
export function useTransitionPharmacistNotice() {
  return useAppMutation({
    mutationFn: (input: {
      noticeId: string;
      action: "submit" | "accept" | "return";
      body?: { submission_copy_refs?: string[]; return_reason?: string };
    }) => transitionPharmacistNotice(input.noticeId, input.action, input.body),
    invalidateKeys: [pharmacistNoticeKeys.all],
  });
}
