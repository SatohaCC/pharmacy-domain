import { z } from "zod";
import { authApiRequest } from "@/features/auth/api";
import { defineOpenApiSchema, parseZodResponse } from "@/shared/lib/api/zodResponse";
import { useAppMutation } from "@/shared/lib/query/useAppMutation";
import { useAppQuery } from "@/shared/lib/query/useAppQuery";

const brand = defineOpenApiSchema<"CorporationStoreBrandItem">()(
  z.object({ id: z.string(), corporation_id: z.string(), name: z.string() }),
);
const brands = z.array(brand);

const catalogKey = (userId: string, corporationId: string) =>
  ["auth", "corporation-store-brands", userId, corporationId] as const;

export function useCorporationStoreBrands(userId: string, corporationId: string) {
  return useAppQuery({
    queryKey: catalogKey(userId, corporationId),
    enabled: Boolean(corporationId),
    queryFn: ({ signal }) =>
      authApiRequest("/api/corporations/{corporation_id}/store-brands", {
        method: "get",
        params: { corporation_id: corporationId },
        signal,
        parse: (data) => parseZodResponse(brands, data),
      }),
    retry: false,
  });
}

export function useRegisterCorporationStoreBrand(userId: string, corporationId: string) {
  return useAppMutation({
    mutationFn: (name: string) =>
      authApiRequest("/api/corporations/{corporation_id}/store-brands", {
        method: "post",
        params: { corporation_id: corporationId },
        body: { name },
        parse: (data) => parseZodResponse(brand, data),
      }),
    invalidateKeys: [catalogKey(userId, corporationId)],
  });
}
