import { authApiRequest } from "@/features/auth/api";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
  type PharmacistNotice,
  type PharmacistNoticeList,
  pharmacistNoticeListSchema,
  pharmacistNoticeSchema,
} from "./schemas";

export type PharmacistNoticesScope = "tenant" | "vendor";
export type PharmacistNoticesApiMode = "admin" | "store-admin";

/** 薬剤師異動届出の下書きを作成する。 */
export function draftPharmacistNotice(
  input: {
    staff_id: string;
    store_id: string;
    movement_kind: string;
    recipient_kind: string;
    recipient: string;
    effective_date: string;
    submission_deadline: string;
    submission_copy_refs: string[];
  },
  apiMode: PharmacistNoticesApiMode = "admin",
): Promise<PharmacistNotice> {
  const parse = (data: unknown) => parseZodResponse(pharmacistNoticeSchema, data);
  if (apiMode === "store-admin") {
    return authApiRequest("/api/tenant/pharmacist-notices/store-admin/drafts", {
      method: "post",
      body: input,
      parse,
    });
  }
  return authApiRequest("/api/tenant/pharmacist-notices/drafts", {
    method: "post",
    body: input,
    parse,
  });
}

/** 届出の状態遷移（提出・受理・差戻し）を実行する。 */
export function transitionPharmacistNotice(
  noticeId: string,
  action: "submit" | "accept" | "return",
  body?: { submission_copy_refs?: string[]; return_reason?: string },
  apiMode: PharmacistNoticesApiMode = "admin",
): Promise<PharmacistNotice> {
  const parse = (data: unknown) => parseZodResponse(pharmacistNoticeSchema, data);
  if (apiMode === "store-admin") {
    if (action === "submit") {
      return authApiRequest("/api/tenant/pharmacist-notices/store-admin/{notice_id}/submit", {
        method: "post",
        params: { notice_id: noticeId },
        body: { submission_copy_refs: body?.submission_copy_refs },
        parse,
      });
    }
    if (action === "accept") {
      return authApiRequest("/api/tenant/pharmacist-notices/store-admin/{notice_id}/accept", {
        method: "post",
        params: { notice_id: noticeId },
        parse,
      });
    }
    return authApiRequest("/api/tenant/pharmacist-notices/store-admin/{notice_id}/return", {
      method: "post",
      params: { notice_id: noticeId },
      body: { return_reason: body?.return_reason ?? "" },
      parse,
    });
  }
  if (action === "submit") {
    return authApiRequest("/api/tenant/pharmacist-notices/{notice_id}/submit", {
      method: "post",
      params: { notice_id: noticeId },
      body: { submission_copy_refs: body?.submission_copy_refs },
      parse,
    });
  }
  if (action === "accept") {
    return authApiRequest("/api/tenant/pharmacist-notices/{notice_id}/accept", {
      method: "post",
      params: { notice_id: noticeId },
      parse,
    });
  }
  return authApiRequest("/api/tenant/pharmacist-notices/{notice_id}/return", {
    method: "post",
    params: { notice_id: noticeId },
    body: { return_reason: body?.return_reason ?? "" },
    parse,
  });
}

/** 届出状態による絞り込み値（API の列挙値に合わせる）。 */
export type PharmacistNoticeStatusFilter = "accepted" | "preparing" | "returned" | "submitted";

/** 薬剤師異動届出の履歴を取得する。 */
export function fetchPharmacistNotices(
  scope: PharmacistNoticesScope,
  filter: { store_id?: string; staff_id?: string; status?: PharmacistNoticeStatusFilter } = {},
  signal?: AbortSignal,
): Promise<PharmacistNoticeList> {
  const parse = (data: unknown) => parseZodResponse(pharmacistNoticeListSchema, data);
  const query = {
    store_id: filter.store_id || undefined,
    staff_id: filter.staff_id || undefined,
    status: filter.status || undefined,
  };
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/pharmacist-notices", {
      method: "get",
      query,
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/pharmacist-notices", {
    method: "get",
    query,
    signal,
    parse,
  });
}

/** 薬剤師異動届出1件の最新改訂を取得する。 */
export function fetchPharmacistNotice(
  scope: PharmacistNoticesScope,
  noticeId: string,
  signal?: AbortSignal,
): Promise<PharmacistNotice> {
  const parse = (data: unknown) => parseZodResponse(pharmacistNoticeSchema, data);
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/pharmacist-notices/{notice_id}", {
      method: "get",
      params: { notice_id: noticeId },
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/pharmacist-notices/{notice_id}", {
    method: "get",
    params: { notice_id: noticeId },
    signal,
    parse,
  });
}
