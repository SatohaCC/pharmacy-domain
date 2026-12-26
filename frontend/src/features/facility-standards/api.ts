import { authApiRequest } from "@/features/auth/api";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
  type ComplianceAssessment,
  type ComplianceAssessmentList,
  complianceAssessmentListSchema,
  complianceAssessmentSchema,
  type ExternalSummary,
  externalSummarySchema,
  type FacilityNotification,
  type FacilityNotificationList,
  notificationListSchema,
  notificationSchema,
} from "./schemas";

export type FacilityStandardsScope = "tenant" | "vendor";
export type FacilityStandardsApiMode = "admin" | "store-admin";

/** 外部実績サマリーを登録する。 */
export function registerExternalSummary(
  input: {
    store_id: string;
    target_period_start: string;
    target_period_end: string;
    source_note: string;
    summary_values: Array<[string, string]>;
  },
  apiMode: FacilityStandardsApiMode = "admin",
): Promise<ExternalSummary> {
  const parse = (data: unknown) => parseZodResponse(externalSummarySchema, data);
  if (apiMode === "store-admin") {
    return authApiRequest("/api/tenant/facility-standards/store-admin/external-summaries", {
      method: "post",
      body: input,
      parse,
    });
  }
  return authApiRequest("/api/tenant/facility-standards/external-summaries", {
    method: "post",
    body: input,
    parse,
  });
}

/** 対象店舗の外部実績サマリーを取得する。 */
export function fetchExternalSummaries(
  storeId: string,
  signal?: AbortSignal,
): Promise<ExternalSummary[]> {
  return authApiRequest("/api/tenant/facility-standards/external-summaries", {
    method: "get",
    query: { store_id: storeId },
    signal,
    parse: (data: unknown) => {
      const items = Array.isArray(data) ? data : [];
      return items.map((item) => parseZodResponse(externalSummarySchema, item));
    },
  });
}

/** 適合性評価を実行する。 */
export function assessCompliance(
  input: {
    store_id: string;
    requirement_version_id: string;
    standard_code?: string;
    assessed_by?: string;
    reasons: string[];
    evidence_refs: string[];
    external_summary_id?: string;
    group_assessment_id?: string;
    verified_evidence_ids: string[];
  },
  apiMode: FacilityStandardsApiMode = "admin",
): Promise<ComplianceAssessment> {
  const parse = (data: unknown) => parseZodResponse(complianceAssessmentSchema, data);
  if (apiMode === "store-admin") {
    return authApiRequest("/api/tenant/facility-standards/store-admin/assessments", {
      method: "post",
      body: input,
      parse,
    });
  }
  return authApiRequest("/api/tenant/facility-standards/assessments", {
    method: "post",
    body: input,
    parse,
  });
}

/** 適合性評価の履歴を取得する。 */
export function fetchAssessments(
  scope: FacilityStandardsScope,
  filter: { store_id?: string; requirement_version_id?: string } = {},
  signal?: AbortSignal,
): Promise<ComplianceAssessmentList> {
  const parse = (data: unknown) => parseZodResponse(complianceAssessmentListSchema, data);
  const query = {
    store_id: filter.store_id || undefined,
    requirement_version_id: filter.requirement_version_id || undefined,
  };
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/facility-standards/assessments", {
      method: "get",
      query,
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/facility-standards/assessments", {
    method: "get",
    query,
    signal,
    parse,
  });
}

/** 行政届出の下書きを作成する。 */
export function draftNotification(
  input: {
    store_id: string;
    requirement_version_id: string;
    kind: string;
    assessment_id?: string;
    evidence_refs: string[];
    applicable_from?: string;
    applicable_to?: string;
  },
  apiMode: FacilityStandardsApiMode = "admin",
): Promise<FacilityNotification> {
  const parse = (data: unknown) => parseZodResponse(notificationSchema, data);
  if (apiMode === "store-admin") {
    return authApiRequest("/api/tenant/facility-standards/store-admin/notifications/drafts", {
      method: "post",
      body: input,
      parse,
    });
  }
  return authApiRequest("/api/tenant/facility-standards/notifications/drafts", {
    method: "post",
    body: input,
    parse,
  });
}

/** 届出の状態遷移（提出・確認・補正・取下げ）を実行する。 */
export function transitionNotification(
  notificationId: string,
  action: "submit" | "confirm" | "correct" | "withdraw",
  body?: { evidence_refs?: string[]; assessment_id?: string },
  apiMode: FacilityStandardsApiMode = "admin",
): Promise<FacilityNotification> {
  const parse = (data: unknown) => parseZodResponse(notificationSchema, data);
  if (apiMode === "store-admin") {
    if (action === "submit") {
      return authApiRequest(
        "/api/tenant/facility-standards/store-admin/notifications/{notification_id}/submit",
        {
          method: "post",
          params: { notification_id: notificationId },
          body: { evidence_refs: body?.evidence_refs, assessment_id: body?.assessment_id },
          parse,
        },
      );
    }
    if (action === "confirm") {
      return authApiRequest(
        "/api/tenant/facility-standards/store-admin/notifications/{notification_id}/confirm",
        { method: "post", params: { notification_id: notificationId }, parse },
      );
    }
    if (action === "correct") {
      return authApiRequest(
        "/api/tenant/facility-standards/store-admin/notifications/{notification_id}/correct",
        { method: "post", params: { notification_id: notificationId }, parse },
      );
    }
    return authApiRequest(
      "/api/tenant/facility-standards/store-admin/notifications/{notification_id}/withdraw",
      { method: "post", params: { notification_id: notificationId }, parse },
    );
  }
  if (action === "submit") {
    return authApiRequest("/api/tenant/facility-standards/notifications/{notification_id}/submit", {
      method: "post",
      params: { notification_id: notificationId },
      body: { evidence_refs: body?.evidence_refs, assessment_id: body?.assessment_id },
      parse,
    });
  }
  if (action === "confirm") {
    return authApiRequest(
      "/api/tenant/facility-standards/notifications/{notification_id}/confirm",
      { method: "post", params: { notification_id: notificationId }, parse },
    );
  }
  if (action === "correct") {
    return authApiRequest(
      "/api/tenant/facility-standards/notifications/{notification_id}/correct",
      { method: "post", params: { notification_id: notificationId }, parse },
    );
  }
  return authApiRequest("/api/tenant/facility-standards/notifications/{notification_id}/withdraw", {
    method: "post",
    params: { notification_id: notificationId },
    parse,
  });
}

/** 行政届出の履歴を取得する。 */
export function fetchNotifications(
  scope: FacilityStandardsScope,
  filter: { store_id?: string; requirement_version_id?: string } = {},
  signal?: AbortSignal,
): Promise<FacilityNotificationList> {
  const parse = (data: unknown) => parseZodResponse(notificationListSchema, data);
  const query = {
    store_id: filter.store_id || undefined,
    requirement_version_id: filter.requirement_version_id || undefined,
  };
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/facility-standards/notifications", {
      method: "get",
      query,
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/facility-standards/notifications", {
    method: "get",
    query,
    signal,
    parse,
  });
}

/** 行政届出1件の最新改訂を取得する。 */
export function fetchNotification(
  scope: FacilityStandardsScope,
  notificationId: string,
  signal?: AbortSignal,
): Promise<FacilityNotification> {
  const parse = (data: unknown) => parseZodResponse(notificationSchema, data);
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/facility-standards/notifications/{notification_id}", {
      method: "get",
      params: { notification_id: notificationId },
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/facility-standards/notifications/{notification_id}", {
    method: "get",
    params: { notification_id: notificationId },
    signal,
    parse,
  });
}
