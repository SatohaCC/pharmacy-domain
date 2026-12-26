import { authApiRequest } from "@/features/auth/api";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
  type MedicalSafetyInspection,
  type MedicalSafetyInspectionList,
  medicalSafetyInspectionListSchema,
  medicalSafetyInspectionSchema,
  type PeriodicReport,
  type PeriodicReportList,
  periodicReportListSchema,
  periodicReportSchema,
} from "./schemas";

export type PeriodicReportsScope = "tenant" | "vendor";
export type PeriodicReportsApiMode = "admin" | "store-admin";

/** 定期行政報告の下書きを作成する。 */
export function draftPeriodicReport(
  input: {
    store_id: string;
    kind: string;
    target_period_start: string;
    target_period_end: string;
    submission_deadline: string;
    recipient: string;
    submission_copy_refs: string[];
  },
  apiMode: PeriodicReportsApiMode = "admin",
): Promise<PeriodicReport> {
  const parse = (data: unknown) => parseZodResponse(periodicReportSchema, data);
  if (apiMode === "store-admin") {
    return authApiRequest("/api/tenant/periodic-reports/store-admin/reports/drafts", {
      method: "post",
      body: input,
      parse,
    });
  }
  return authApiRequest("/api/tenant/periodic-reports/reports/drafts", {
    method: "post",
    body: input,
    parse,
  });
}

/** 報告の状態遷移（提出・受理・差戻し）を実行する。 */
export function transitionPeriodicReport(
  reportId: string,
  action: "submit" | "accept" | "return",
  body?: { submission_copy_refs?: string[]; return_reason?: string },
  apiMode: PeriodicReportsApiMode = "admin",
): Promise<PeriodicReport> {
  const parse = (data: unknown) => parseZodResponse(periodicReportSchema, data);
  if (apiMode === "store-admin") {
    if (action === "submit") {
      return authApiRequest("/api/tenant/periodic-reports/store-admin/reports/{report_id}/submit", {
        method: "post",
        params: { report_id: reportId },
        body: { submission_copy_refs: body?.submission_copy_refs },
        parse,
      });
    }
    if (action === "accept") {
      return authApiRequest("/api/tenant/periodic-reports/store-admin/reports/{report_id}/accept", {
        method: "post",
        params: { report_id: reportId },
        parse,
      });
    }
    return authApiRequest("/api/tenant/periodic-reports/store-admin/reports/{report_id}/return", {
      method: "post",
      params: { report_id: reportId },
      body: { return_reason: body?.return_reason ?? "" },
      parse,
    });
  }
  if (action === "submit") {
    return authApiRequest("/api/tenant/periodic-reports/reports/{report_id}/submit", {
      method: "post",
      params: { report_id: reportId },
      body: { submission_copy_refs: body?.submission_copy_refs },
      parse,
    });
  }
  if (action === "accept") {
    return authApiRequest("/api/tenant/periodic-reports/reports/{report_id}/accept", {
      method: "post",
      params: { report_id: reportId },
      parse,
    });
  }
  return authApiRequest("/api/tenant/periodic-reports/reports/{report_id}/return", {
    method: "post",
    params: { report_id: reportId },
    body: { return_reason: body?.return_reason ?? "" },
    parse,
  });
}

/** 定期行政報告の履歴を取得する。 */
export function fetchPeriodicReports(
  scope: PeriodicReportsScope,
  filter: { store_id?: string; kind?: string; status?: string } = {},
  signal?: AbortSignal,
): Promise<PeriodicReportList> {
  const parse = (data: unknown) => parseZodResponse(periodicReportListSchema, data);
  const query = {
    store_id: filter.store_id || undefined,
    kind: filter.kind || undefined,
    status: filter.status || undefined,
  };
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/periodic-reports/reports", {
      method: "get",
      query,
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/periodic-reports/reports", {
    method: "get",
    query,
    signal,
    parse,
  });
}

/** 定期行政報告1件の最新改訂を取得する。 */
export function fetchPeriodicReport(
  scope: PeriodicReportsScope,
  reportId: string,
  signal?: AbortSignal,
): Promise<PeriodicReport> {
  const parse = (data: unknown) => parseZodResponse(periodicReportSchema, data);
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/periodic-reports/reports/{report_id}", {
      method: "get",
      params: { report_id: reportId },
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/periodic-reports/reports/{report_id}", {
    method: "get",
    params: { report_id: reportId },
    signal,
    parse,
  });
}

/** 医療安全点検結果を記録する。 */
export function recordInspection(
  input: {
    store_id: string;
    target_period_start: string;
    target_period_end: string;
    guideline_ref: string;
    items: Array<{ item_code: string; item_name: string; result: string; note?: string }>;
    procedure_refs: string[];
    findings: string[];
  },
  apiMode: PeriodicReportsApiMode = "admin",
): Promise<MedicalSafetyInspection> {
  const parse = (data: unknown) => parseZodResponse(medicalSafetyInspectionSchema, data);
  if (apiMode === "store-admin") {
    return authApiRequest("/api/tenant/periodic-reports/store-admin/inspections", {
      method: "post",
      body: input,
      parse,
    });
  }
  return authApiRequest("/api/tenant/periodic-reports/inspections", {
    method: "post",
    body: input,
    parse,
  });
}

/** 医療安全点検の履歴を取得する。 */
export function fetchInspections(
  scope: PeriodicReportsScope,
  filter: { store_id?: string } = {},
  signal?: AbortSignal,
): Promise<MedicalSafetyInspectionList> {
  const parse = (data: unknown) => parseZodResponse(medicalSafetyInspectionListSchema, data);
  const query = { store_id: filter.store_id || undefined };
  if (scope === "vendor") {
    return authApiRequest("/api/vendor/periodic-reports/inspections", {
      method: "get",
      query,
      signal,
      parse,
    });
  }
  return authApiRequest("/api/tenant/periodic-reports/inspections", {
    method: "get",
    query,
    signal,
    parse,
  });
}
