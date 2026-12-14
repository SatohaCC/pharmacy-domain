import { authApiRequest } from "@/features/auth/api";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
  type PharmacyRecognition,
  type PharmacyRecognitionList,
  pharmacyRecognitionListSchema,
  pharmacyRecognitionSchema,
} from "./schemas";

export interface RegisterPharmacyRecognitionInput {
  kind: string;
  authority: string;
  valid_from: string;
  valid_to: string | null;
  status: string;
  predecessor_id?: string | null;
  evidence?: string | null;
}

export interface UpdatePharmacyRecognitionInput {
  authority: string;
  valid_from: string;
  valid_to: string | null;
  status: string;
  evidence?: string | null;
}

export interface ConfirmPharmacyRecognitionInput {
  authority?: string | null;
  valid_from?: string | null;
  valid_to?: string | null;
  evidence?: string | null;
}

const parseRecognition = (data: unknown) => parseZodResponse(pharmacyRecognitionSchema, data);

/** 店舗の薬局認定を認定区分別に登録する。既定は申請中として記録する。 */
export function registerPharmacyRecognition(
  storeId: string,
  input: RegisterPharmacyRecognitionInput,
): Promise<PharmacyRecognition> {
  return authApiRequest("/api/tenant/stores/{store_id}/pharmacy-recognitions", {
    method: "post",
    params: { store_id: storeId },
    body: input,
    parse: parseRecognition,
  });
}

/** 担当店舗の店舗管理者が店舗の薬局認定を登録する。 */
export function registerPharmacyRecognitionAsStoreAdmin(
  storeId: string,
  input: RegisterPharmacyRecognitionInput,
): Promise<PharmacyRecognition> {
  return authApiRequest("/api/tenant/stores/{store_id}/pharmacy-recognitions/store-admin", {
    method: "post",
    params: { store_id: storeId },
    body: input,
    parse: parseRecognition,
  });
}

/** 店舗の薬局認定を改訂として追記する。 */
export function updatePharmacyRecognition(
  storeId: string,
  recognitionId: string,
  input: UpdatePharmacyRecognitionInput,
): Promise<PharmacyRecognition> {
  return authApiRequest("/api/tenant/stores/{store_id}/pharmacy-recognitions/{recognition_id}", {
    method: "patch",
    params: { store_id: storeId, recognition_id: recognitionId },
    body: input,
    parse: parseRecognition,
  });
}

/** 担当店舗の店舗管理者が店舗の薬局認定を改訂する。 */
export function updatePharmacyRecognitionAsStoreAdmin(
  storeId: string,
  recognitionId: string,
  input: UpdatePharmacyRecognitionInput,
): Promise<PharmacyRecognition> {
  return authApiRequest(
    "/api/tenant/stores/{store_id}/pharmacy-recognitions/store-admin/{recognition_id}",
    {
      method: "patch",
      params: { store_id: storeId, recognition_id: recognitionId },
      body: input,
      parse: parseRecognition,
    },
  );
}

/** 更新申請中の薬局認定を認定確認済みへ確定する。 */
export function confirmPharmacyRecognition(
  storeId: string,
  recognitionId: string,
  input: ConfirmPharmacyRecognitionInput = {},
): Promise<PharmacyRecognition> {
  return authApiRequest(
    "/api/tenant/stores/{store_id}/pharmacy-recognitions/{recognition_id}/confirm",
    {
      method: "post",
      params: { store_id: storeId, recognition_id: recognitionId },
      body: input,
      parse: parseRecognition,
    },
  );
}

/** 担当店舗の店舗管理者が申請中の薬局認定を認定確認済みへ確定する。 */
export function confirmPharmacyRecognitionAsStoreAdmin(
  storeId: string,
  recognitionId: string,
  input: ConfirmPharmacyRecognitionInput = {},
): Promise<PharmacyRecognition> {
  return authApiRequest(
    "/api/tenant/stores/{store_id}/pharmacy-recognitions/store-admin/{recognition_id}/confirm",
    {
      method: "post",
      params: { store_id: storeId, recognition_id: recognitionId },
      body: input,
      parse: parseRecognition,
    },
  );
}

/** 店舗の薬局認定を取得する。基準日を指定すると認定確認済みで期間内の有効な認定だけを返す。 */
export function fetchPharmacyRecognitions(
  storeId: string,
  filter: { as_of?: string; kind?: string; status?: string } = {},
  signal?: AbortSignal,
): Promise<PharmacyRecognitionList> {
  return authApiRequest("/api/tenant/stores/{store_id}/pharmacy-recognitions", {
    method: "get",
    params: { store_id: storeId },
    query: {
      as_of: filter.as_of || undefined,
      kind: filter.kind || undefined,
      status: filter.status || undefined,
    },
    signal,
    parse: (data: unknown) => parseZodResponse(pharmacyRecognitionListSchema, data),
  });
}
