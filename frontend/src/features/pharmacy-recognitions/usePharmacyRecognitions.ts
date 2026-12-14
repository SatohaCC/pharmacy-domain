"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  type ConfirmPharmacyRecognitionInput,
  confirmPharmacyRecognition,
  fetchPharmacyRecognitions,
  type RegisterPharmacyRecognitionInput,
  registerPharmacyRecognition,
  type UpdatePharmacyRecognitionInput,
  updatePharmacyRecognition,
} from "./api";

const recognitionKeys = {
  all: ["pharmacy-recognitions"] as const,
  recognitions: (storeId: string, asOf: string) =>
    ["pharmacy-recognitions", "recognitions", storeId, asOf] as const,
};

/** 店舗の薬局認定を基準日条件で取得する。基準日なしでは申請中を含む最新改訂を返す。 */
export function usePharmacyRecognitions(storeId: string, asOf: string, enabled: boolean) {
  return useAppQuery({
    queryKey: recognitionKeys.recognitions(storeId, asOf),
    queryFn: ({ signal }) =>
      fetchPharmacyRecognitions(
        storeId,
        { as_of: asOf.trim().length > 0 ? asOf : undefined },
        signal,
      ),
    enabled: enabled && storeId.trim().length > 0,
    retry: false,
  });
}

/** 店舗の薬局認定を認定区分別に登録する。 */
export function useRegisterPharmacyRecognition() {
  return useAppMutation({
    mutationFn: (input: { storeId: string; body: RegisterPharmacyRecognitionInput }) =>
      registerPharmacyRecognition(input.storeId, input.body),
    invalidateKeys: [recognitionKeys.all],
  });
}

/** 店舗の薬局認定を改訂として追記する。 */
export function useUpdatePharmacyRecognition() {
  return useAppMutation({
    mutationFn: (input: {
      storeId: string;
      recognitionId: string;
      body: UpdatePharmacyRecognitionInput;
    }) => updatePharmacyRecognition(input.storeId, input.recognitionId, input.body),
    invalidateKeys: [recognitionKeys.all],
  });
}

/** 更新申請中の薬局認定を認定確認済みへ確定する。 */
export function useConfirmPharmacyRecognition() {
  return useAppMutation({
    mutationFn: (input: {
      storeId: string;
      recognitionId: string;
      body: ConfirmPharmacyRecognitionInput;
    }) => confirmPharmacyRecognition(input.storeId, input.recognitionId, input.body),
    invalidateKeys: [recognitionKeys.all],
  });
}
