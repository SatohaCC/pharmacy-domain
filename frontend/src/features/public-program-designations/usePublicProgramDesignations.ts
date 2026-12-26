"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  fetchPublicProgramDesignations,
  type RegisterPublicProgramDesignationInput,
  registerPublicProgramDesignation,
  registerPublicProgramDesignationAsStoreAdmin,
  type UpdatePublicProgramDesignationInput,
  updatePublicProgramDesignation,
  updatePublicProgramDesignationAsStoreAdmin,
} from "./api";

/** 公費指定の登録・改訂で使う API 経路。店舗管理者は店舗管理者向け経路を使う。 */
export type PublicProgramDesignationApiMode = "admin" | "store-admin";

const designationKeys = {
  all: ["public-program-designations"] as const,
  designations: (storeId: string, asOf: string) =>
    ["public-program-designations", "designations", storeId, asOf] as const,
};

/** 店舗の公費指定を基準日条件で取得する。 */
export function usePublicProgramDesignations(storeId: string, asOf: string, enabled: boolean) {
  return useAppQuery({
    queryKey: designationKeys.designations(storeId, asOf),
    queryFn: ({ signal }) =>
      fetchPublicProgramDesignations(
        storeId,
        { as_of: asOf.trim().length > 0 ? asOf : undefined },
        signal,
      ),
    enabled: enabled && storeId.trim().length > 0,
    retry: false,
  });
}

/** 店舗の公費指定を制度別に登録する。 */
export function useRegisterPublicProgramDesignation(
  apiMode: PublicProgramDesignationApiMode = "admin",
) {
  return useAppMutation({
    mutationFn: (input: { storeId: string; body: RegisterPublicProgramDesignationInput }) =>
      apiMode === "store-admin"
        ? registerPublicProgramDesignationAsStoreAdmin(input.storeId, input.body)
        : registerPublicProgramDesignation(input.storeId, input.body),
    invalidateKeys: [designationKeys.all],
  });
}

/** 店舗の公費指定を改訂として追記する。 */
export function useUpdatePublicProgramDesignation(
  apiMode: PublicProgramDesignationApiMode = "admin",
) {
  return useAppMutation({
    mutationFn: (input: {
      storeId: string;
      designationId: string;
      body: UpdatePublicProgramDesignationInput;
    }) =>
      apiMode === "store-admin"
        ? updatePublicProgramDesignationAsStoreAdmin(input.storeId, input.designationId, input.body)
        : updatePublicProgramDesignation(input.storeId, input.designationId, input.body),
    invalidateKeys: [designationKeys.all],
  });
}
