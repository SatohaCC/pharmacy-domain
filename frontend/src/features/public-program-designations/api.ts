import { authApiRequest } from "@/features/auth/api";
import { parseZodResponse } from "@/shared/lib/api/zodResponse";
import {
  type PublicProgramDesignation,
  type PublicProgramDesignationList,
  publicProgramDesignationListSchema,
  publicProgramDesignationSchema,
} from "./schemas";

export interface RegisterPublicProgramDesignationInput {
  kind: string;
  number: string;
  authority: string;
  valid_from: string;
  valid_to: string | null;
  confirmed: boolean;
  predecessor_id?: string | null;
  evidence?: string | null;
}

export interface UpdatePublicProgramDesignationInput {
  number: string;
  authority: string;
  valid_from: string;
  valid_to: string | null;
  confirmed: boolean;
  evidence?: string | null;
}

const parseDesignation = (data: unknown) => parseZodResponse(publicProgramDesignationSchema, data);

/** 店舗の公費負担医療・労災・介護指定を制度別に登録する。 */
export function registerPublicProgramDesignation(
  storeId: string,
  input: RegisterPublicProgramDesignationInput,
): Promise<PublicProgramDesignation> {
  return authApiRequest("/api/tenant/stores/{store_id}/public-program-designations", {
    method: "post",
    params: { store_id: storeId },
    body: input,
    parse: parseDesignation,
  });
}

/** 担当店舗の店舗管理者が店舗の公費指定を制度別に登録する。 */
export function registerPublicProgramDesignationAsStoreAdmin(
  storeId: string,
  input: RegisterPublicProgramDesignationInput,
): Promise<PublicProgramDesignation> {
  return authApiRequest("/api/tenant/stores/{store_id}/public-program-designations/store-admin", {
    method: "post",
    params: { store_id: storeId },
    body: input,
    parse: parseDesignation,
  });
}

/** 店舗の公費指定を改訂として追記する。 */
export function updatePublicProgramDesignation(
  storeId: string,
  designationId: string,
  input: UpdatePublicProgramDesignationInput,
): Promise<PublicProgramDesignation> {
  return authApiRequest(
    "/api/tenant/stores/{store_id}/public-program-designations/{designation_id}",
    {
      method: "patch",
      params: { store_id: storeId, designation_id: designationId },
      body: input,
      parse: parseDesignation,
    },
  );
}

/** 担当店舗の店舗管理者が店舗の公費指定を改訂する。 */
export function updatePublicProgramDesignationAsStoreAdmin(
  storeId: string,
  designationId: string,
  input: UpdatePublicProgramDesignationInput,
): Promise<PublicProgramDesignation> {
  return authApiRequest(
    "/api/tenant/stores/{store_id}/public-program-designations/store-admin/{designation_id}",
    {
      method: "patch",
      params: { store_id: storeId, designation_id: designationId },
      body: input,
      parse: parseDesignation,
    },
  );
}

/** 店舗の公費指定を取得する。基準日を指定すると有効な確認済み指定だけを返す。 */
export function fetchPublicProgramDesignations(
  storeId: string,
  filter: { as_of?: string; kind?: string } = {},
  signal?: AbortSignal,
): Promise<PublicProgramDesignationList> {
  return authApiRequest("/api/tenant/stores/{store_id}/public-program-designations", {
    method: "get",
    params: { store_id: storeId },
    query: {
      as_of: filter.as_of || undefined,
      kind: filter.kind || undefined,
    },
    signal,
    parse: (data: unknown) => parseZodResponse(publicProgramDesignationListSchema, data),
  });
}
