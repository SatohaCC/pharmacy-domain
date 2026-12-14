"use client";

import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";
import {
  type ConfirmPharmacyRecognitionInput,
  confirmPharmacyRecognition,
  confirmPharmacyRecognitionAsStoreAdmin,
  fetchPharmacyRecognitions,
  type RegisterPharmacyRecognitionInput,
  registerPharmacyRecognition,
  registerPharmacyRecognitionAsStoreAdmin,
  type UpdatePharmacyRecognitionInput,
  updatePharmacyRecognition,
  updatePharmacyRecognitionAsStoreAdmin,
} from "./api";

/** 薬局認定の登録・改訂・認定確認で使う API 経路。店舗管理者は店舗管理者向け経路を使う。 */
export type PharmacyRecognitionApiMode = "admin" | "store-admin";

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
export function useRegisterPharmacyRecognition(apiMode: PharmacyRecognitionApiMode = "admin") {
  return useAppMutation({
    mutationFn: (input: { storeId: string; body: RegisterPharmacyRecognitionInput }) =>
      apiMode === "store-admin"
        ? registerPharmacyRecognitionAsStoreAdmin(input.storeId, input.body)
        : registerPharmacyRecognition(input.storeId, input.body),
    invalidateKeys: [recognitionKeys.all],
  });
}

/** 店舗の薬局認定を改訂として追記する。 */
export function useUpdatePharmacyRecognition(apiMode: PharmacyRecognitionApiMode = "admin") {
  return useAppMutation({
    mutationFn: (input: {
      storeId: string;
      recognitionId: string;
      body: UpdatePharmacyRecognitionInput;
    }) =>
      apiMode === "store-admin"
        ? updatePharmacyRecognitionAsStoreAdmin(input.storeId, input.recognitionId, input.body)
        : updatePharmacyRecognition(input.storeId, input.recognitionId, input.body),
    invalidateKeys: [recognitionKeys.all],
  });
}

/** 更新申請中の薬局認定を認定確認済みへ確定する。 */
export function useConfirmPharmacyRecognition(apiMode: PharmacyRecognitionApiMode = "admin") {
  return useAppMutation({
    mutationFn: (input: {
      storeId: string;
      recognitionId: string;
      body: ConfirmPharmacyRecognitionInput;
    }) =>
      apiMode === "store-admin"
        ? confirmPharmacyRecognitionAsStoreAdmin(input.storeId, input.recognitionId, input.body)
        : confirmPharmacyRecognition(input.storeId, input.recognitionId, input.body),
    invalidateKeys: [recognitionKeys.all],
  });
}
