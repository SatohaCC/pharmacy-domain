"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  fetchPublicProgramDesignations,
  type RegisterPublicProgramDesignationInput,
  registerPublicProgramDesignation,
  type UpdatePublicProgramDesignationInput,
  updatePublicProgramDesignation,
} from "./api";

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
export function useRegisterPublicProgramDesignation() {
  return useAppMutation({
    mutationFn: (input: { storeId: string; body: RegisterPublicProgramDesignationInput }) =>
      registerPublicProgramDesignation(input.storeId, input.body),
    invalidateKeys: [designationKeys.all],
  });
}

/** 店舗の公費指定を改訂として追記する。 */
export function useUpdatePublicProgramDesignation() {
  return useAppMutation({
    mutationFn: (input: {
      storeId: string;
      designationId: string;
      body: UpdatePublicProgramDesignationInput;
    }) => updatePublicProgramDesignation(input.storeId, input.designationId, input.body),
    invalidateKeys: [designationKeys.all],
  });
}
