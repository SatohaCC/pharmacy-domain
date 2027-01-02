/**
 * このファイルは `pnpm gen:api-types` により自動生成されます。直接編集しないでください。
 */

export interface paths {
  "/api/auth/change-password": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["ChangePasswordRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["AuthSessionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/auth/login": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["AuthLoginRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["AuthSessionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/auth/logout": {
    post: {
      responses: {
        204: {
          content?: never;
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/auth/me": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["AuthUserResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/auth/refresh": {
    post: {
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["AuthSessionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/corporate-relations": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          corporation_id?: string | null;
          recorded_as_of?: string | null;
          relation_type?: "parent_child" | "affiliate" | "fc_vc" | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CorporateRelationListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["CorporateRelationCreateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["CorporateRelationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/corporate-relations/{relation_id}": {
    get: {
      parameters: {
        query: {
          recorded_as_of?: string | null;
        };
        path: {
          relation_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CorporateRelationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    patch: {
      parameters: {
        path: {
          relation_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CorporateRelationCorrectionRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CorporateRelationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/corporate-relations/{relation_id}/end": {
    post: {
      parameters: {
        path: {
          relation_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CorporateRelationEndRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CorporateRelationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/corporate-relations/{relation_id}/history": {
    get: {
      parameters: {
        path: {
          relation_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["CorporateRelationRevisionResponse"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/corporations": {
    get: {
      parameters: {
        query: {
          category?: "corporation" | "individual" | null;
          q?: string | null;
          status?: "active" | "dissolved" | "merged_out" | null;
          usage_status?: "not_started" | "active" | "suspended" | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CorporationListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["CorporationCreateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["CorporationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/corporations/{corporation_id}": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          recorded_as_of?: string | null;
        };
        path: {
          corporation_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CorporationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    patch: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CorporationUpdateRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CorporationResponse"];
          };
        };
        400: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/corporations/{corporation_id}/history": {
    get: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["CorporationHistoryResponse"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    patch: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CorporationHistoryCorrectionRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CorporationHistoryResponse"];
          };
        };
        400: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/corporations/{corporation_id}/merge": {
    post: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CorporationMergerRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CorporationResponse"];
          };
        };
        400: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/corporations/{corporation_id}/status": {
    patch: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CorporationStatusChangeRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CorporationResponse"];
          };
        };
        400: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/corporations/{corporation_id}/store-brands": {
    get: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["CorporationStoreBrandItem"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CorporationStoreBrandRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["CorporationStoreBrandItem"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
  };
  "/api/corporations/{corporation_id}/usage-status": {
    patch: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CorporationUsageStatusChangeRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CorporationResponse"];
          };
        };
        400: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/health": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["HealthResponse"];
          };
        };
      };
    };
  };
  "/api/stores": {
    get: {
      parameters: {
        query: {
          business_status?: "preparing" | "preparation_cancelled" | "open" | "suspended" | "closed" | null;
          corporation_id?: string | null;
          q?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreCreateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StoreResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/brands": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StoreBrandAssignmentResponse"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreBrandCreateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StoreBrandAssignmentResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/brands/{assignment_id}/end": {
    post: {
      parameters: {
        path: {
          assignment_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreBrandEndRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreBrandAssignmentResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/brands/{assignment_id}/history": {
    get: {
      parameters: {
        path: {
          assignment_id: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StoreBrandAssignmentResponse"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/brands/switch": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreBrandSwitchRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StoreBrandAssignmentResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/business-status": {
    patch: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreBusinessStatusChangeRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/closed-view-option": {
    get: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreClosedViewOptionView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    put: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SetClosedViewOptionRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreClosedViewOptionView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/corporation": {
    patch: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreCorporationTransferRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/corporations": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StoreCorporationPeriodResponse"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/history": {
    get: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StoreHistoryResponse"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/history/updates": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RecordPendingDesignation"] | components["schemas"]["CompletePendingDesignation"] | components["schemas"]["RecordStoreLocation"] | components["schemas"]["RelocateStoreLocation"] | components["schemas"]["RecordStoreBrand"] | components["schemas"]["SwitchStoreBrand"] | components["schemas"]["RecordFacilityLicense"] | components["schemas"]["CorrectStoreLocation"] | components["schemas"]["EndStoreBrand"] | components["schemas"]["ConfirmFacilityLicense"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["InsuranceDesignationItem"] | components["schemas"]["StoreLocationResponse"] | components["schemas"]["StoreBrandAssignmentResponse"] | components["schemas"]["FacilityLicenseItem"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/insurance-designations": {
    get: {
      parameters: {
        query: {
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["InsuranceDesignationItem"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["InsuranceDesignationRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["InsuranceDesignationItem"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/insurance-designations/{designation_id}/activate": {
    post: {
      parameters: {
        path: {
          designation_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["DesignationAuditRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["InsuranceDesignationItem"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/insurance-designations/{designation_id}/certificate": {
    patch: {
      parameters: {
        path: {
          designation_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ConfirmCertificateRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["InsuranceDesignationItem"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/licenses": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["FacilityLicenseItem"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["FacilityLicenseRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["FacilityLicenseItem"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/licenses/{license_id}/confirmation": {
    patch: {
      parameters: {
        path: {
          license_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["FacilityLicenseConfirmationRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["FacilityLicenseItem"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/licenses/narcotics-retail/status": {
    get: {
      parameters: {
        query: {
          as_of: string;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NarcoticsRetailLicenseCheck"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/locations": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StoreLocationResponse"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreLocationCreateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StoreLocationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/locations/{location_id}": {
    patch: {
      parameters: {
        path: {
          location_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreLocationUpdateRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreLocationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/locations/{location_id}/history": {
    get: {
      parameters: {
        path: {
          location_id: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StoreLocationResponse"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/locations/relocate": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreLocationRelocateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StoreLocationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/name": {
    patch: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreRenameRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/opening-hours": {
    get: {
      parameters: {
        query: {
          on: string;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreDayHoursResponse"] | null;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/opening-hours/status": {
    get: {
      parameters: {
        query: {
          at: string;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreDayHoursResponse"] | null;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/operations": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreOperationsResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/operations/basic": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreBasicOperationsRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": Array<components["schemas"]["StoreOperationRevisionResponse"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/operations/contact": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreOperationRequest_StoreContactData_"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StoreOperationRevisionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/operations/postings": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreOperationRequest_StorePostingsRequestData_"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StoreOperationRevisionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/operations/schedule": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreOperationRequest_StoreScheduleRequestData_"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StoreOperationRevisionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/settings": {
    patch: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreSettingsRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/snapshot": {
    get: {
      parameters: {
        query: {
          as_of: string;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreOperationalSnapshot"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/stores/{store_id}/system-input-status": {
    patch: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreSystemInputStatusChangeRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/accounts": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["TenantAccountAccessView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/accounts/{user_id}": {
    get: {
      parameters: {
        path: {
          user_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantAccountAccessView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/accounts/{user_id}/corporation-role": {
    put: {
      parameters: {
        path: {
          user_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SetCorporationRoleRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantAccountAccessView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/accounts/{user_id}/job-title": {
    put: {
      parameters: {
        path: {
          user_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SetAccountJobTitleRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantAccountAccessView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/accounts/{user_id}/permissions/grant": {
    post: {
      parameters: {
        path: {
          user_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["DirectPermissionRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantAccountAccessView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/accounts/{user_id}/permissions/revoke": {
    post: {
      parameters: {
        path: {
          user_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["DirectPermissionRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantAccountAccessView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/accounts/{user_id}/permissions/sync": {
    post: {
      parameters: {
        path: {
          user_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SyncAccountPermissionsRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantAccountAccessView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/accounts/{user_id}/store-admins/{store_id}": {
    put: {
      parameters: {
        path: {
          store_id: string;
          user_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantAccountAccessView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    delete: {
      parameters: {
        path: {
          store_id: string;
          user_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantAccountAccessView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/audit-logs": {
    get: {
      parameters: {
        query: {
          limit?: number;
          store_id?: string | null;
          target_user_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["PermissionAuditLogView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/audit-reviews": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["CreateAuditReviewRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["AuditReviewRecordView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/comprehensive-audit-logs": {
    get: {
      parameters: {
        query: {
          actor_user_id?: string | null;
          limit?: number;
          only_anomalies?: boolean;
          operation_type?: components["schemas"]["AuditOperationTypeLiteral"] | null;
          proxy_only?: boolean;
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["ComprehensiveAuditLogView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/delegated-support-sessions": {
    get: {
      parameters: {
        query: {
          limit?: number;
          status?: components["schemas"]["DelegatedSupportStatusLiteral"] | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["DelegatedSupportSessionView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["CreateDelegatedSupportSessionRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["DelegatedSupportSessionView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/delegated-support-sessions/{session_id}/approve": {
    post: {
      parameters: {
        path: {
          session_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["DelegatedSupportSessionView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/delegated-support-sessions/{session_id}/authorize-use": {
    post: {
      parameters: {
        path: {
          session_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["AuthorizeDelegatedSupportUseRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["DelegatedSupportAuthorizationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/delegated-support-sessions/{session_id}/end": {
    post: {
      parameters: {
        path: {
          session_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["DelegatedSupportSessionView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/delegated-support-sessions/{session_id}/revoke": {
    post: {
      parameters: {
        path: {
          session_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["DelegatedSupportSessionView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/delegated-support-sessions/{session_id}/start": {
    post: {
      parameters: {
        path: {
          session_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["DelegatedSupportSessionView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/job-titles": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["JobTitleView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["CreateJobTitleRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["JobTitleView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/job-titles/{job_title_id}": {
    patch: {
      parameters: {
        path: {
          job_title_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["UpdateJobTitleRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["JobTitleView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/job-titles/{job_title_id}/apply-defaults": {
    post: {
      parameters: {
        path: {
          job_title_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ApplyJobTitleDefaultsRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["ApplyJobTitleDefaultsResult"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/me": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantAccountAccessView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/access/suspicious-access": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuspiciousAccessReportView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/corporation": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CorporationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/corporation/relations": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          relation_type?: "parent_child" | "affiliate" | "fc_vc" | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantCorporateRelationListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/data-successions": {
    get: {
      parameters: {
        query: {
          status?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuccessionListResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["SuccessionInitiateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["SuccessionResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/data-successions/{succession_id}": {
    get: {
      parameters: {
        path: {
          succession_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuccessionResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/data-successions/{succession_id}/approve": {
    post: {
      parameters: {
        path: {
          succession_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SuccessionApproveRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuccessionResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/data-successions/{succession_id}/copies": {
    post: {
      parameters: {
        path: {
          succession_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SuccessionCopyRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuccessionResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/data-successions/{succession_id}/execute": {
    post: {
      parameters: {
        path: {
          succession_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SuccessionExecuteRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuccessionResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/data-successions/{succession_id}/retroactive-check": {
    get: {
      parameters: {
        query: {
          confirmed?: boolean;
          record_date: string;
        };
        path: {
          succession_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuccessionRetroactiveCheckResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/assessments": {
    get: {
      parameters: {
        query: {
          requirement_version_id?: string | null;
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["ComplianceAssessmentListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["AssessComplianceRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["ComplianceAssessmentResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/external-summaries": {
    get: {
      parameters: {
        query: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["ExternalSummaryResponse"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterExternalSummaryRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["ExternalSummaryResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/notifications": {
    get: {
      parameters: {
        query: {
          requirement_version_id?: string | null;
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NotificationListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/notifications/{notification_id}": {
    get: {
      parameters: {
        path: {
          notification_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NotificationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/notifications/{notification_id}/confirm": {
    post: {
      parameters: {
        path: {
          notification_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NotificationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/notifications/{notification_id}/correct": {
    post: {
      parameters: {
        path: {
          notification_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NotificationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/notifications/{notification_id}/submit": {
    post: {
      parameters: {
        path: {
          notification_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SubmitNotificationRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NotificationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/notifications/{notification_id}/withdraw": {
    post: {
      parameters: {
        path: {
          notification_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NotificationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/notifications/drafts": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["DraftNotificationRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["NotificationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/store-admin/assessments": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["AssessComplianceRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["ComplianceAssessmentResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/store-admin/external-summaries": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterExternalSummaryRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["ExternalSummaryResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/store-admin/notifications/{notification_id}/confirm": {
    post: {
      parameters: {
        path: {
          notification_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NotificationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/store-admin/notifications/{notification_id}/correct": {
    post: {
      parameters: {
        path: {
          notification_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NotificationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/store-admin/notifications/{notification_id}/submit": {
    post: {
      parameters: {
        path: {
          notification_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SubmitNotificationRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NotificationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/store-admin/notifications/{notification_id}/withdraw": {
    post: {
      parameters: {
        path: {
          notification_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NotificationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/facility-standards/store-admin/notifications/drafts": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["DraftNotificationRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["NotificationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/group-assessments": {
    get: {
      parameters: {
        query: {
          basis_date?: string | null;
          regime_version?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["GroupAssessmentListResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["GroupAssessmentConfirmRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["GroupAssessmentResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/group-assessments/{assessment_id}": {
    get: {
      parameters: {
        path: {
          assessment_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["GroupAssessmentResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/me/professional-development": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          category?: "certification_renewal" | "training" | "community_activity" | null;
          recorded_as_of?: string | null;
          verification_status?: "unverified" | "verified" | "rejected" | null;
          verified_only?: boolean;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["ProfessionalDevelopmentView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["ProfessionalDevelopmentRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["ProfessionalDevelopmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/me/professional-development/{record_id}": {
    put: {
      parameters: {
        path: {
          record_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ProfessionalDevelopmentRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["ProfessionalDevelopmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/patients/list": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["PatientListRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PatientListResultView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/settings/corporation": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SettingsView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    put: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["SettingsRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SettingsView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/settings/event-types": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["EventTypeRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["EventTypeView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/settings/event-types/{event_type_id}/stop": {
    post: {
      parameters: {
        path: {
          event_type_id: string;
        };
      };
      responses: {
        204: {
          content?: never;
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/settings/personal": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PersonalSettingsView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    put: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["PersonalSettingsRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PersonalSettingsView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/settings/personal/footer": {
    put: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["PersonalFooterRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PersonalSettingsView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/settings/stores/{store_id}": {
    get: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SettingsView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    put: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SettingsRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SettingsView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/settings/stores/{store_id}/store-settings": {
    get: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SettingsView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    put: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SettingsRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SettingsView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/daily-events": {
    get: {
      parameters: {
        query: {
          page?: number;
          page_size?: number;
          progress?: "all" | "unstarted" | "draft" | "confirmed" | "reopen_pending";
          target_date?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["DailyCareEventsView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/display-settings": {
    get: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["DisplaySettingsView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/event-links": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["EventLinkRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["EventLinkView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/event-types": {
    get: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["EventTypeView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/events": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["EventRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["EventVersion"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/events/{event_id}/confirm": {
    post: {
      parameters: {
        path: {
          event_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ConfirmRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["EventVersion"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/events/{event_id}/draft": {
    put: {
      parameters: {
        path: {
          event_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["DraftRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["EventVersion"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/events/{event_id}/event-links": {
    get: {
      parameters: {
        path: {
          event_id: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["EventLinkView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/events/{event_id}/nsips-change": {
    post: {
      parameters: {
        path: {
          event_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["NsipsChangeRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NsipsStateView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/events/{event_id}/nsips-recomplete": {
    post: {
      parameters: {
        path: {
          event_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["NsipsRecompleteRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NsipsStateView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/events/{event_id}/revisions": {
    get: {
      parameters: {
        path: {
          event_id: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["RevisionView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          event_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RevisionRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["RevisionView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/events/{event_id}/revisions/{revision_id}/confirm": {
    post: {
      parameters: {
        path: {
          event_id: string;
          revision_id: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RevisionView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/follow-up-handovers": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["FollowUpHandoverRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["FollowUpHandoverView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/nsips-csv-import": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CsvImportRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NsipsCsvImportView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/nsips-import": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["NsipsIngestRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["NsipsIngestResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/nsips-imports/{import_file_id}": {
    get: {
      parameters: {
        path: {
          import_file_id: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NsipsImportFileView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/nsips-imports/{import_file_id}/reprocess": {
    post: {
      parameters: {
        path: {
          import_file_id: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NsipsImportFileView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patient-history": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PatientHistoryRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PatientHistoryView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterPatientRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PatientIdentityView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients/{patient_ref}": {
    get: {
      parameters: {
        query: {
          page?: number;
          page_size?: number;
          reception_ref?: string | null;
        };
        path: {
          patient_ref: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PatientDetailView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients/{patient_ref}/events": {
    post: {
      parameters: {
        path: {
          patient_ref: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PatientEventRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["EventView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients/{patient_ref}/lab-results": {
    get: {
      parameters: {
        query: {
          page?: number;
          page_size?: number;
        };
        path: {
          patient_ref: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["LabResultListView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          patient_ref: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterLabResultRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["LabResultItemView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients/{patient_ref}/lab-results/{series_id}/corrections": {
    post: {
      parameters: {
        path: {
          patient_ref: string;
          series_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CorrectLabResultRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["LabResultItemView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients/{patient_ref}/medication-usage-history": {
    get: {
      parameters: {
        query: {
          page?: number;
          page_size?: number;
        };
        path: {
          patient_ref: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["MedicationUsageHistoryView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients/{patient_ref}/prescription-audits": {
    get: {
      parameters: {
        query: {
          page?: number;
          page_size?: string;
        };
        path: {
          patient_ref: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PrescriptionAuditListView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          patient_ref: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterPrescriptionAuditRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PrescriptionAuditItemView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients/{patient_ref}/prescription-audits/{audit_id}/inquiries": {
    post: {
      parameters: {
        path: {
          audit_id: string;
          patient_ref: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PrescriptionInquiryRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PrescriptionInquiryItemView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients/{patient_ref}/prescription-matrix": {
    get: {
      parameters: {
        query: {
          offset?: number;
        };
        path: {
          patient_ref: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PrescriptionMatrixView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients/{patient_ref}/profile": {
    put: {
      parameters: {
        path: {
          patient_ref: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PatientProfileUpdateRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PatientDetailProfileView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients/{patient_ref}/remaining-medications": {
    get: {
      parameters: {
        query: {
          page?: number;
          page_size?: number;
        };
        path: {
          patient_ref: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RemainingMedicationListView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          patient_ref: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterRemainingMedicationRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["RemainingMedicationItemView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients/filter-by-status": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CareStatusFilterRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["CareStatusFilterResultView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/patients/search": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["PatientSearchRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PatientSearchResultView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/search/by-drug": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["DrugSearchRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["DrugSearchResultView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/medication-history/stores/{store_id}/search/by-text": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["TextSearchRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TextSearchResultView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/periodic-reports/inspections": {
    get: {
      parameters: {
        query: {
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["MedicalSafetyInspectionListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["RecordInspectionRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["MedicalSafetyInspectionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/periodic-reports/reports": {
    get: {
      parameters: {
        query: {
          kind?: string | null;
          status?: string | null;
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PeriodicReportListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/periodic-reports/reports/{report_id}": {
    get: {
      parameters: {
        path: {
          report_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PeriodicReportResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/periodic-reports/reports/{report_id}/accept": {
    post: {
      parameters: {
        path: {
          report_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PeriodicReportResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/periodic-reports/reports/{report_id}/return": {
    post: {
      parameters: {
        path: {
          report_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ReturnPeriodicReportRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PeriodicReportResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/periodic-reports/reports/{report_id}/submit": {
    post: {
      parameters: {
        path: {
          report_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SubmitPeriodicReportRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PeriodicReportResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/periodic-reports/reports/drafts": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["DraftPeriodicReportRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PeriodicReportResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/periodic-reports/store-admin/inspections": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["RecordInspectionRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["MedicalSafetyInspectionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/periodic-reports/store-admin/reports/{report_id}/accept": {
    post: {
      parameters: {
        path: {
          report_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PeriodicReportResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/periodic-reports/store-admin/reports/{report_id}/return": {
    post: {
      parameters: {
        path: {
          report_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ReturnPeriodicReportRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PeriodicReportResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/periodic-reports/store-admin/reports/{report_id}/submit": {
    post: {
      parameters: {
        path: {
          report_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SubmitPeriodicReportRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PeriodicReportResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/periodic-reports/store-admin/reports/drafts": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["DraftPeriodicReportRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PeriodicReportResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/pharmacist-notices": {
    get: {
      parameters: {
        query: {
          movement_kind?: "hire" | "resignation" | "transfer" | "managing_pharmacist_change" | null;
          recipient_kind?: "regional_bureau" | "health_center" | "public_assistance" | "independence_support" | "other" | null;
          staff_id?: string | null;
          status?: "preparing" | "submitted" | "accepted" | "returned" | null;
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacistNoticeListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/pharmacist-notices/{notice_id}": {
    get: {
      parameters: {
        path: {
          notice_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacistNoticeResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/pharmacist-notices/{notice_id}/accept": {
    post: {
      parameters: {
        path: {
          notice_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacistNoticeResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/pharmacist-notices/{notice_id}/return": {
    post: {
      parameters: {
        path: {
          notice_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ReturnPharmacistNoticeRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacistNoticeResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/pharmacist-notices/{notice_id}/submit": {
    post: {
      parameters: {
        path: {
          notice_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SubmitPharmacistNoticeRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacistNoticeResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/pharmacist-notices/drafts": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["DraftPharmacistNoticeRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PharmacistNoticeResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/pharmacist-notices/store-admin/{notice_id}/accept": {
    post: {
      parameters: {
        path: {
          notice_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacistNoticeResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/pharmacist-notices/store-admin/{notice_id}/return": {
    post: {
      parameters: {
        path: {
          notice_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ReturnPharmacistNoticeRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacistNoticeResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/pharmacist-notices/store-admin/{notice_id}/submit": {
    post: {
      parameters: {
        path: {
          notice_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SubmitPharmacistNoticeRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacistNoticeResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/pharmacist-notices/store-admin/drafts": {
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["DraftPharmacistNoticeRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PharmacistNoticeResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/retention-exports": {
    get: {
      parameters: {
        query: {
          status?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportListResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetentionExportCreateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/retention-exports/{export_id}": {
    get: {
      parameters: {
        path: {
          export_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/retention-exports/{export_id}/approve": {
    post: {
      parameters: {
        path: {
          export_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetentionExportApproveRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/retention-exports/{export_id}/export": {
    post: {
      parameters: {
        path: {
          export_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetentionExportOutputRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/retention-exports/{export_id}/handover": {
    post: {
      parameters: {
        path: {
          export_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetentionExportHandoverRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/retention-exports/{export_id}/receive": {
    post: {
      parameters: {
        path: {
          export_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetentionExportReceiveRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/retention-exports/{export_id}/restore": {
    post: {
      parameters: {
        path: {
          export_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetentionExportRestoreRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffView"]>;
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffRegistrationRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StaffView"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}": {
    patch: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffProfileRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffView"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/appointments": {
    get: {
      parameters: {
        query: {
          as_of: string;
          recorded_as_of?: string | null;
        };
        path: {
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffAppointmentView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffAppointmentRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StaffAppointmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/appointments/{appointment_id}": {
    put: {
      parameters: {
        path: {
          appointment_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffAppointmentRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffAppointmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/appointments/assessment": {
    get: {
      parameters: {
        query: {
          as_of: string;
          notification_status: "notified" | "not_notified";
          recorded_as_of?: string | null;
          store_id: string;
        };
        path: {
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["ManagingPharmacistAssessment"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/appointments/history": {
    get: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffAppointmentHistoryView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/deactivate": {
    post: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffView"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/family-pharmacist-assessments": {
    get: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["FamilyPharmacistAssessmentView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["FamilyPharmacistAssessRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["FamilyPharmacistAssessmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/family-pharmacist-assessments/{assessment_id}": {
    get: {
      parameters: {
        path: {
          assessment_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["FamilyPharmacistAssessmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/family-pharmacist-assessments/{assessment_id}/finalize": {
    post: {
      parameters: {
        path: {
          assessment_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["FamilyPharmacistAssessmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/family-pharmacist-assessments/store-admin/{assessment_id}/finalize": {
    post: {
      parameters: {
        path: {
          assessment_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["FamilyPharmacistAssessmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/family-pharmacist-assessments/store-admin/assess": {
    post: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["FamilyPharmacistAssessRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["FamilyPharmacistAssessmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/leave": {
    get: {
      parameters: {
        query: {
          recorded_as_of?: string | null;
        };
        path: {
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffLeaveView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffLeaveRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StaffLeaveView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/leave/{record_id}/return": {
    post: {
      parameters: {
        path: {
          record_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RecordStaffReturnRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffLeaveView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/leave/tenure-basis": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          store_id: string;
        };
        path: {
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenureBasisView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/professional-development": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          category?: "certification_renewal" | "training" | "community_activity" | null;
          recorded_as_of?: string | null;
          verification_status?: "unverified" | "verified" | "rejected" | null;
          verified_only?: boolean;
        };
        path: {
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["ProfessionalDevelopmentView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ProfessionalDevelopmentRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["ProfessionalDevelopmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/professional-development/{record_id}": {
    put: {
      parameters: {
        path: {
          record_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ProfessionalDevelopmentRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["ProfessionalDevelopmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/professional-development/{record_id}/verify": {
    post: {
      parameters: {
        path: {
          record_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["VerifyProfessionalDevelopmentRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["ProfessionalDevelopmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/qualifications": {
    get: {
      parameters: {
        query: {
          as_of: string;
          recorded_as_of?: string | null;
        };
        path: {
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["QualificationView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["QualificationRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["QualificationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/qualifications/{qualification_id}": {
    put: {
      parameters: {
        path: {
          qualification_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["QualificationRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["QualificationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/relations": {
    get: {
      parameters: {
        query: {
          as_of: string;
          recorded_as_of?: string | null;
        };
        path: {
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffRelationView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffContractRequest"] | components["schemas"]["StaffAssignmentRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StaffRelationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/relations/{relation_id}": {
    put: {
      parameters: {
        path: {
          relation_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffContractRequest"] | components["schemas"]["StaffAssignmentRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffRelationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/relations/{relation_id}/cancel": {
    post: {
      parameters: {
        path: {
          relation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffRelationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/relations/{relation_id}/change": {
    post: {
      parameters: {
        path: {
          relation_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffContractRequest"] | components["schemas"]["StaffAssignmentRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StaffRelationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/relations/{relation_id}/end": {
    post: {
      parameters: {
        path: {
          relation_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffRelationEndRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffRelationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/relations/{relation_id}/revisions": {
    get: {
      parameters: {
        path: {
          relation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffRelationView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/relations/history": {
    get: {
      parameters: {
        query: {
          include_cancelled?: boolean;
          kind?: "assignment" | "contract" | null;
          recorded_as_of?: string | null;
        };
        path: {
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffRelationHistoryView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/reset-password": {
    post: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ResetStaffPasswordRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffView"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/work-records": {
    get: {
      parameters: {
        query: {
          recorded_as_of?: string | null;
        };
        path: {
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["WorkRecordView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["WorkRecordRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["WorkRecordView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/work-records/{work_id}": {
    put: {
      parameters: {
        path: {
          staff_id: string;
          work_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CorrectWorkRecordRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["WorkRecordView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/work-records/{work_id}/confirm": {
    post: {
      parameters: {
        path: {
          staff_id: string;
          work_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["WorkRecordView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/work-records/{work_id}/history": {
    get: {
      parameters: {
        path: {
          staff_id: string;
          work_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["WorkRecordView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/{staff_id}/work-records/confirm": {
    post: {
      parameters: {
        path: {
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ConfirmWorkRecordsRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["WorkRecordView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/staff/appointment-stores": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["AppointmentStoreOption"]>;
          };
        };
      };
    };
  };
  "/api/tenant/statutory-posts": {
    get: {
      parameters: {
        query: {
          include_history?: boolean;
          post_type?: components["schemas"]["StatutoryPostTypeLiteral"] | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StatutoryPostAssignmentView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/statutory-posts/{post_type}": {
    put: {
      parameters: {
        path: {
          post_type: "security_officer";
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["AssignStatutoryPostRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StatutoryPostAssignmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    delete: {
      parameters: {
        query: {
          store_id?: string | null;
        };
        path: {
          post_type: "security_officer";
        };
      };
      responses: {
        204: {
          content?: never;
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/statutory-posts/security-officer": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StatutoryPostAssignmentView"] | null;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantStoresLandingView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}": {
    get: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantStoreDetailView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/dispensing-point": {
    get: {
      parameters: {
        query: {
          as_of: string;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["FourPointSetResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/full-time-equivalents": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffFteRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffFteResult"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/last-visit": {
    put: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      responses: {
        204: {
          content?: never;
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/managing-pharmacist": {
    get: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreManagingPharmacistView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreManagingPharmacistRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StoreManagingPharmacistHistoryView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/pharmacy-recognitions": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          kind?: string | null;
          recorded_as_of?: string | null;
          status?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterPharmacyRecognitionRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/pharmacy-recognitions/{recognition_id}": {
    get: {
      parameters: {
        path: {
          recognition_id: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    patch: {
      parameters: {
        path: {
          recognition_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["UpdatePharmacyRecognitionRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/pharmacy-recognitions/{recognition_id}/confirm": {
    post: {
      parameters: {
        path: {
          recognition_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ConfirmPharmacyRecognitionRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/pharmacy-recognitions/store-admin": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterPharmacyRecognitionRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/pharmacy-recognitions/store-admin/{recognition_id}": {
    patch: {
      parameters: {
        path: {
          recognition_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["UpdatePharmacyRecognitionRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/pharmacy-recognitions/store-admin/{recognition_id}/confirm": {
    post: {
      parameters: {
        path: {
          recognition_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ConfirmPharmacyRecognitionRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/public-program-designations": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          kind?: string | null;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PublicProgramDesignationListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterPublicProgramDesignationRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PublicProgramDesignationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/public-program-designations/{designation_id}": {
    get: {
      parameters: {
        path: {
          designation_id: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PublicProgramDesignationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    patch: {
      parameters: {
        path: {
          designation_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["UpdatePublicProgramDesignationRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PublicProgramDesignationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/public-program-designations/store-admin": {
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterPublicProgramDesignationRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PublicProgramDesignationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/public-program-designations/store-admin/{designation_id}": {
    patch: {
      parameters: {
        path: {
          designation_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["UpdatePublicProgramDesignationRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PublicProgramDesignationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/stores/{store_id}/schedule": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreScheduleData"] | null;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StoreOperationRequest_StoreScheduleRequestData_"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StoreOperationRevisionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/terminal-certificates": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TerminalCertificateListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["IssueTerminalCertificateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["TerminalCertificateResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/terminal-certificates/{certificate_id}": {
    get: {
      parameters: {
        path: {
          certificate_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TerminalCertificateResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
  };
  "/api/tenant/terminal-certificates/{certificate_id}/renew": {
    post: {
      parameters: {
        path: {
          certificate_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RenewTerminalCertificateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["TerminalCertificateResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/tenant/terminal-certificates/{certificate_id}/revoke": {
    post: {
      parameters: {
        path: {
          certificate_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RevokeTerminalCertificateRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TerminalCertificateResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/access/accounts/{user_id}": {
    get: {
      parameters: {
        path: {
          corporation_id: string;
          user_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantAccountAccessView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/access/accounts/{user_id}/job-title": {
    put: {
      parameters: {
        path: {
          corporation_id: string;
          user_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SetAccountJobTitleRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenantAccountAccessView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/access/delegated-support-sessions": {
    get: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["DelegatedSupportSessionView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/access/delegated-support-sessions/{session_id}/authorize-use": {
    post: {
      parameters: {
        path: {
          corporation_id: string;
          session_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["AuthorizeDelegatedSupportUseRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["DelegatedSupportAuthorizationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/access/job-titles": {
    get: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["JobTitleView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["CreateJobTitleRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["JobTitleView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/access/job-titles/{job_title_id}": {
    patch: {
      parameters: {
        path: {
          corporation_id: string;
          job_title_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["UpdateJobTitleRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["JobTitleView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/access/job-titles/{job_title_id}/apply-defaults": {
    post: {
      parameters: {
        path: {
          corporation_id: string;
          job_title_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ApplyJobTitleDefaultsRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["ApplyJobTitleDefaultsResult"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/initial-admin": {
    post: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["InitialTenantAdminRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StaffView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff": {
    get: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffView"]>;
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["VendorStaffRegistrationRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StaffView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/appointments/history": {
    get: {
      parameters: {
        path: {
          corporation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffAppointmentHistoryView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments": {
    get: {
      parameters: {
        query: {
          as_of: string;
        };
        path: {
          corporation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffRelationView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          corporation_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffAssignmentRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StaffRelationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments/{relation_id}": {
    put: {
      parameters: {
        path: {
          corporation_id: string;
          relation_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffAssignmentRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffRelationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments/{relation_id}/cancel": {
    post: {
      parameters: {
        path: {
          corporation_id: string;
          relation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffRelationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments/{relation_id}/change": {
    post: {
      parameters: {
        path: {
          corporation_id: string;
          relation_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffAssignmentRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StaffRelationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments/{relation_id}/end": {
    post: {
      parameters: {
        path: {
          corporation_id: string;
          relation_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffRelationEndRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffRelationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments/{relation_id}/revisions": {
    get: {
      parameters: {
        path: {
          corporation_id: string;
          relation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffRelationView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/assignments/history": {
    get: {
      parameters: {
        query: {
          include_cancelled?: boolean;
          kind?: "assignment" | "contract" | null;
          recorded_as_of?: string | null;
        };
        path: {
          corporation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffRelationHistoryView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/family-pharmacist-assessments": {
    get: {
      parameters: {
        path: {
          corporation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["FamilyPharmacistAssessmentView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/family-pharmacist-assessments/{assessment_id}": {
    get: {
      parameters: {
        path: {
          assessment_id: string;
          corporation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["FamilyPharmacistAssessmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/leave": {
    get: {
      parameters: {
        query: {
          recorded_as_of?: string | null;
        };
        path: {
          corporation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StaffLeaveView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          corporation_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["StaffLeaveRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["StaffLeaveView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/leave/{record_id}/return": {
    post: {
      parameters: {
        path: {
          corporation_id: string;
          record_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RecordStaffReturnRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StaffLeaveView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/leave/tenure-basis": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          store_id: string;
        };
        path: {
          corporation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TenureBasisView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/professional-development": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          category?: "certification_renewal" | "training" | "community_activity" | null;
          recorded_as_of?: string | null;
          verification_status?: "unverified" | "verified" | "rejected" | null;
          verified_only?: boolean;
        };
        path: {
          corporation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["ProfessionalDevelopmentView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          corporation_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ProfessionalDevelopmentRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["ProfessionalDevelopmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/professional-development/{record_id}/verify": {
    post: {
      parameters: {
        path: {
          corporation_id: string;
          record_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["VerifyProfessionalDevelopmentRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["ProfessionalDevelopmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/qualifications": {
    get: {
      parameters: {
        query: {
          as_of: string;
          recorded_as_of?: string | null;
        };
        path: {
          corporation_id: string;
          staff_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["QualificationView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          corporation_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["QualificationRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["QualificationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/staff/{staff_id}/qualifications/{qualification_id}": {
    put: {
      parameters: {
        path: {
          corporation_id: string;
          qualification_id: string;
          staff_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["QualificationRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["QualificationView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/statutory-posts": {
    get: {
      parameters: {
        query: {
          include_history?: boolean;
          post_type?: components["schemas"]["StatutoryPostTypeLiteral"] | null;
        };
        path: {
          corporation_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["StatutoryPostAssignmentView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/statutory-posts/{post_type}": {
    put: {
      parameters: {
        path: {
          corporation_id: string;
          post_type: "security_officer";
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["AssignStatutoryPostRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StatutoryPostAssignmentView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    delete: {
      parameters: {
        query: {
          store_id?: string | null;
        };
        path: {
          corporation_id: string;
          post_type: "security_officer";
        };
      };
      responses: {
        204: {
          content?: never;
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/corporations/{corporation_id}/statutory-posts/security-officer": {
    get: {
      parameters: {
        path: {
          corporation_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StatutoryPostAssignmentView"] | null;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/data-successions": {
    get: {
      parameters: {
        query: {
          corporation_id?: string | null;
          status?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuccessionListResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["SuccessionInitiateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["SuccessionResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/data-successions/{succession_id}": {
    get: {
      parameters: {
        path: {
          succession_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuccessionResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/data-successions/{succession_id}/approve": {
    post: {
      parameters: {
        path: {
          succession_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SuccessionApproveRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuccessionResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/data-successions/{succession_id}/copies": {
    post: {
      parameters: {
        path: {
          succession_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SuccessionCopyRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuccessionResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/data-successions/{succession_id}/execute": {
    post: {
      parameters: {
        path: {
          succession_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["SuccessionExecuteRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuccessionResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/data-successions/{succession_id}/retroactive-check": {
    get: {
      parameters: {
        query: {
          confirmed?: boolean;
          record_date: string;
        };
        path: {
          succession_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["SuccessionRetroactiveCheckResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/default-job-titles": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["JobTitleView"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["CreateJobTitleRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["JobTitleView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/default-job-titles/{default_job_title_id}": {
    patch: {
      parameters: {
        path: {
          default_job_title_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["UpdateJobTitleRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["JobTitleView"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    delete: {
      parameters: {
        path: {
          default_job_title_id: string;
        };
      };
      responses: {
        204: {
          content?: never;
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/facility-standards/assessments": {
    get: {
      parameters: {
        query: {
          requirement_version_id?: string | null;
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["ComplianceAssessmentListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/facility-standards/notifications": {
    get: {
      parameters: {
        query: {
          requirement_version_id?: string | null;
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NotificationListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/facility-standards/notifications/{notification_id}": {
    get: {
      parameters: {
        path: {
          notification_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["NotificationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/group-assessments": {
    get: {
      parameters: {
        query: {
          basis_date?: string | null;
          corporation_id?: string | null;
          regime_version?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["GroupAssessmentListResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["GroupAssessmentConfirmRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["GroupAssessmentResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/group-assessments/{assessment_id}": {
    get: {
      parameters: {
        path: {
          assessment_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["GroupAssessmentResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/periodic-reports/inspections": {
    get: {
      parameters: {
        query: {
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["MedicalSafetyInspectionListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/periodic-reports/reports": {
    get: {
      parameters: {
        query: {
          kind?: string | null;
          status?: string | null;
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PeriodicReportListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/periodic-reports/reports/{report_id}": {
    get: {
      parameters: {
        path: {
          report_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PeriodicReportResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/pharmacist-notices": {
    get: {
      parameters: {
        query: {
          movement_kind?: "hire" | "resignation" | "transfer" | "managing_pharmacist_change" | null;
          recipient_kind?: "regional_bureau" | "health_center" | "public_assistance" | "independence_support" | "other" | null;
          staff_id?: string | null;
          status?: "preparing" | "submitted" | "accepted" | "returned" | null;
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacistNoticeListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/pharmacist-notices/{notice_id}": {
    get: {
      parameters: {
        path: {
          notice_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacistNoticeResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/reimbursement-master-rollouts": {
    get: {
      parameters: {
        query: {
          kind?: string | null;
          region?: string | null;
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["ReimbursementMasterRolloutListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterReimbursementMasterRolloutRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["ReimbursementMasterRolloutResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/reimbursement-master-rollouts/{rollout_id}": {
    get: {
      parameters: {
        path: {
          rollout_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["ReimbursementMasterRolloutResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/reimbursement-master-rollouts/{rollout_id}/store-applications/{application_id}/applied": {
    post: {
      parameters: {
        path: {
          application_id: string;
          rollout_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["MarkStoreMasterApplicationAppliedRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreMasterApplicationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/reimbursement-master-rollouts/{rollout_id}/store-applications/{application_id}/failed": {
    post: {
      parameters: {
        path: {
          application_id: string;
          rollout_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["MarkStoreMasterApplicationFailedRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreMasterApplicationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/reimbursement-master-rollouts/{rollout_id}/store-applications/{application_id}/retry": {
    post: {
      parameters: {
        path: {
          application_id: string;
          rollout_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetryStoreMasterApplicationRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["StoreMasterApplicationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/retention-exports": {
    get: {
      parameters: {
        query: {
          corporation_id?: string | null;
          status?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportListResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetentionExportCreateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/retention-exports/{export_id}": {
    get: {
      parameters: {
        path: {
          export_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/retention-exports/{export_id}/approve": {
    post: {
      parameters: {
        path: {
          export_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetentionExportApproveRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/retention-exports/{export_id}/export": {
    post: {
      parameters: {
        path: {
          export_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetentionExportOutputRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/retention-exports/{export_id}/handover": {
    post: {
      parameters: {
        path: {
          export_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetentionExportHandoverRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/retention-exports/{export_id}/receive": {
    post: {
      parameters: {
        path: {
          export_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetentionExportReceiveRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/retention-exports/{export_id}/restore": {
    post: {
      parameters: {
        path: {
          export_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RetentionExportRestoreRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["RetentionExportResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/stores/{store_id}/dispensing-point": {
    get: {
      parameters: {
        query: {
          as_of: string;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["FourPointSetResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/stores/{store_id}/pharmacy-recognitions": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          kind?: string | null;
          recorded_as_of?: string | null;
          status?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterPharmacyRecognitionRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/stores/{store_id}/pharmacy-recognitions/{recognition_id}": {
    get: {
      parameters: {
        path: {
          recognition_id: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    patch: {
      parameters: {
        path: {
          recognition_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["UpdatePharmacyRecognitionRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/stores/{store_id}/pharmacy-recognitions/{recognition_id}/confirm": {
    post: {
      parameters: {
        path: {
          recognition_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ConfirmPharmacyRecognitionRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PharmacyRecognitionResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/stores/{store_id}/public-program-designations": {
    get: {
      parameters: {
        query: {
          as_of?: string | null;
          kind?: string | null;
          recorded_as_of?: string | null;
        };
        path: {
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PublicProgramDesignationListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      parameters: {
        path: {
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RegisterPublicProgramDesignationRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["PublicProgramDesignationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/stores/{store_id}/public-program-designations/{designation_id}": {
    get: {
      parameters: {
        path: {
          designation_id: string;
          store_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PublicProgramDesignationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    patch: {
      parameters: {
        path: {
          designation_id: string;
          store_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["UpdatePublicProgramDesignationRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["PublicProgramDesignationResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/tenant-users": {
    get: {
      parameters: {
        query: {
          corporation_id: string;
          q?: string | null;
          store_id?: string | null;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": Array<components["schemas"]["VendorTenantUserSummary"]>;
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/terminal-certificates": {
    get: {
      parameters: {
        query: {
          tenant_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TerminalCertificateListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["VendorIssueTerminalCertificateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["TerminalCertificateResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/terminal-certificates/{certificate_id}": {
    get: {
      parameters: {
        path: {
          certificate_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TerminalCertificateResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
  };
  "/api/vendor/terminal-certificates/{certificate_id}/renew": {
    post: {
      parameters: {
        path: {
          certificate_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RenewTerminalCertificateRequest"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["TerminalCertificateResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/terminal-certificates/{certificate_id}/revoke": {
    post: {
      parameters: {
        path: {
          certificate_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["RevokeTerminalCertificateRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["TerminalCertificateResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/users": {
    get: {
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["AuthUserListResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
    post: {
      requestBody: {
        content: {
          "application/json": components["schemas"]["CreateVendorUserV2Request"];
        };
      };
      responses: {
        201: {
          content: {
            "application/json": components["schemas"]["AuthUserResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/users/{user_id}": {
    patch: {
      parameters: {
        path: {
          user_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["UpdateVendorUserRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["AuthUserResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
  "/api/vendor/users/{user_id}/disable": {
    post: {
      parameters: {
        path: {
          user_id: string;
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["AuthUserResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["HTTPValidationError"];
          };
        };
      };
    };
  };
  "/api/vendor/users/{user_id}/reset-password": {
    post: {
      parameters: {
        path: {
          user_id: string;
        };
      };
      requestBody: {
        content: {
          "application/json": components["schemas"]["ResetVendorUserPasswordRequest"];
        };
      };
      responses: {
        200: {
          content: {
            "application/json": components["schemas"]["AuthUserResponse"];
          };
        };
        401: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        403: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        404: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        409: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
        422: {
          content: {
            "application/json": components["schemas"]["ErrorResponse"];
          };
        };
      };
    };
  };
}

export interface components {
  schemas: {
    AccessibleStoreAccessModeLiteral: "full" | "read_only";
    AccessibleStoreView: {
      access_mode: components["schemas"]["AccessibleStoreAccessModeLiteral"];
      brand_name?: string | null;
      business_status: components["schemas"]["StoreBusinessStatusLiteral"];
      closed_store_view_enabled: boolean;
      id: string;
      is_store_admin: boolean;
      name: string;
      permissions: Array<components["schemas"]["TenantOperationLiteral"]>;
      pharmacy_name?: string;
    };
    AdminRoleSelection: "corporation_admin" | "corporation_viewer" | "none";
    AdminTierLiteral: "corporation_admin" | "corporation_viewer" | "store_admin" | "store_user";
    AffiliatedStoreSummary: {
      assignment_categories?: Array<string>;
      editable: boolean;
      id: string;
      name: string;
    };
    ApplyJobTitleDefaultsRequest: {
      store_ids?: Array<string>;
      target_user_ids?: Array<string>;
    };
    ApplyJobTitleDefaultsResult: {
      granted_count: number;
      job_title_id: string;
      revoked_count: number;
      updated_user_ids: Array<string>;
    };
    AppointmentStoreOption: {
      id: string;
      name: string;
    };
    AssessComplianceRequest: {
      assessed_by?: string | null;
      evidence_refs?: Array<string>;
      external_summary_id?: string | null;
      group_assessment_id?: string | null;
      reasons?: Array<string>;
      requirement_version_id: string;
      standard_code?: string | null;
      store_id: string;
      verified_evidence_ids?: Array<string>;
    };
    AssignStatutoryPostRequest: {
      staff_id: string;
      store_id?: string | null;
      valid_from?: string | null;
    };
    AuditActionLiteral: "grant" | "revoke";
    AuditAnomalyTypeLiteral: "off_hours_access" | "inactive_account_access" | "unconfirmed_proxy_draft" | "bulk_patient_read" | "repeated_denied_access";
    AuditCheckStatusLiteral: "no_issue" | "needs_caution" | "concern";
    AuditOperationTypeLiteral: "login" | "logout" | "read" | "search" | "create" | "update" | "confirm" | "export" | "permission_change" | "maintenance";
    AuditOutcomeLiteral: "success" | "denied" | "failure";
    AuditPermissionLiteral: "medication_history_read" | "medication_history_write" | "medication_history_confirm" | "store_settings_manage" | "personal_settings_manage" | "corporation_admin" | "corporation_viewer" | "store_admin";
    AuditReviewRecordView: {
      id: string;
      period_from: string;
      period_to: string;
      reviewed_at: string;
      reviewer_display_name: string | null;
      reviewer_user_id: string;
      summary_note: string;
    };
    AuthLoginRequest: {
      corporation_key?: string | null;
      email?: string | null;
      login_id?: string | null;
      password: string;
      scope_type?: "vendor" | "tenant";
      tenant_id?: string | null;
    };
    AuthorizeDelegatedSupportUseRequest: {
      operation: components["schemas"]["DelegatedSupportOperationLiteral"];
      store_id?: string | null;
    };
    AuthSessionResponse: {
      access_token_expires_in_seconds: number;
      refresh_token_expires_in_seconds: number;
      user: components["schemas"]["AuthUserResponse"];
    };
    AuthUserListResponse: {
      items: Array<components["schemas"]["AuthUserResponse"]>;
      total: number;
    };
    AuthUserResponse: {
      affiliation_type: "vendor" | "tenant";
      created_at: string;
      display_name: string;
      email: string | null;
      id: string;
      login_id?: string | null;
      must_change_password?: boolean;
      roles: Array<"vendor_admin" | "vendor_member" | "tenant_admin" | "tenant_viewer">;
      status: "active" | "disabled";
      tenant_id: string | null;
      updated_at: string;
      valid_until?: string | null;
    };
    CareStatusFilterItemView: {
      latest_event_at: string | null;
      latest_store_name: string;
      matched_statuses: Array<"unconfirmed_today" | "ongoing_precaution" | "follow_up_today" | "primary_pharmacist_consent" | "specific_management_target">;
      patient: components["schemas"]["PatientIdentityView"];
      patient_id: string;
      representative_event_id: string | null;
    };
    CareStatusFilterRequest: {
      page?: number;
      page_size?: number;
      scope_store_id?: string | null;
      statuses: Array<"unconfirmed_today" | "ongoing_precaution" | "follow_up_today" | "primary_pharmacist_consent" | "specific_management_target">;
    };
    CareStatusFilterResultView: {
      has_next: boolean;
      items: Array<components["schemas"]["CareStatusFilterItemView"]>;
      page: number;
      page_size: number;
      total_count: number;
    };
    ChangePasswordRequest: {
      current_password: string;
      new_password: string;
    };
    ClinicalProfileSnapshotView: {
      adverse_reactions: Array<string>;
      allergies: Array<string>;
      captured_at: string;
      concomitant_medications: Array<components["schemas"]["MedicationEntryView"]>;
      has_ongoing_precaution: boolean;
    };
    CompletePendingDesignation: {
      code: string;
      designated_on: string;
      electronic_certificate_installed_at: string;
      evidence?: string | null;
      kind: "insurance_designation_ready";
      valid_from: string;
    };
    ComplianceAssessmentListResponse: {
      items: Array<components["schemas"]["ComplianceAssessmentResponse"]>;
      total: number;
    };
    ComplianceAssessmentResponse: {
      assessed_at: string;
      assessed_by: string;
      effective_for_billing: boolean;
      evidence_refs: Array<string>;
      external_summary_id?: string | null;
      group_assessment_id?: string | null;
      id: string;
      reasons: Array<string>;
      requirement_version_id: string;
      result: string;
      store_id: string;
      verified_evidence_ids: Array<string>;
    };
    ComprehensiveAuditLogView: {
      actor_display_name: string | null;
      actor_user_id: string;
      after_summary: {
        [key: string]: unknown;
      } | null;
      anomaly_flags: Array<components["schemas"]["AuditAnomalyTypeLiteral"]>;
      before_summary: {
        [key: string]: unknown;
      } | null;
      id: string;
      occurred_at: string;
      on_behalf_of_display_name: string | null;
      on_behalf_of_user_id: string | null;
      operation_type: components["schemas"]["AuditOperationTypeLiteral"];
      outcome: components["schemas"]["AuditOutcomeLiteral"];
      patient_id: string | null;
      resource_id: string | null;
      resource_type: string;
      store_id: string | null;
      store_name: string | null;
    };
    ConfirmCertificateRequest: {
      electronic_certificate_installed_at: string;
      evidence?: string | null;
    };
    ConfirmFacilityLicense: {
      data: components["schemas"]["FacilityLicenseConfirmationRequest"];
      kind: "license_confirm";
      license_kind: components["schemas"]["FacilityLicenseKindValue"];
      number: string;
      valid_from: string;
    };
    ConfirmPharmacyRecognitionRequest: {
      authority?: string | null;
      evidence?: string | null;
      valid_from?: string | null;
      valid_to?: string | null;
    };
    ConfirmRequest: {
      acknowledge_missing?: boolean;
      version: number;
    };
    ConfirmWorkRecordsRequest: {
      work_ids: Array<string>;
    };
    CorporateRelationCorrectionRequest: {
      evidence?: string;
      valid_from?: string;
      valid_to?: string | null;
    };
    CorporateRelationCreateRequest: {
      evidence: string;
      relation_type: "parent_child" | "affiliate" | "fc_vc";
      source_corporation_id: string;
      target_corporation_id: string;
      valid_from: string;
      valid_to?: string | null;
    };
    CorporateRelationEndRequest: {
      evidence: string;
      valid_to: string;
    };
    CorporateRelationListResponse: {
      items: Array<components["schemas"]["CorporateRelationResponse"]>;
      total: number;
    };
    CorporateRelationResponse: {
      evidence: string;
      id: string;
      recorded_at: string;
      recorded_by?: string | null;
      relation_type: "parent_child" | "affiliate" | "fc_vc";
      source_corporation_id: string;
      target_corporation_id: string;
      valid_from: string;
      valid_to: string | null;
    };
    CorporateRelationRevisionResponse: {
      evidence: string;
      recorded_at: string;
      recorded_by?: string | null;
      valid_from: string;
      valid_to: string | null;
    };
    CorporationCreateRequest: {
      address?: string;
      category: "corporation" | "individual";
      corporate_number?: string | null;
      corporation_key?: string | null;
      evidence?: string | null;
      name: string;
      representative_name: string;
      usage_status?: "not_started" | "active" | "suspended";
      valid_from?: string | null;
      valid_to?: string | null;
    };
    CorporationHistoryCorrectionRequest: {
      address?: string | null;
      as_of: string;
      corporate_number?: string | null;
      evidence: string;
      name?: string | null;
      representative_name?: string | null;
      valid_from?: string | null;
      valid_to?: string | null;
    };
    CorporationHistoryResponse: {
      corporation: components["schemas"]["CorporationResponse"];
      evidence: string | null;
      kind: "legacy" | "registration" | "profile" | "correction" | "usage_status" | "dissolution" | "merger";
      recorded_at: string;
      recorded_by?: string | null;
      surviving_corporation_id: string | null;
      valid_from: string;
      valid_to: string | null;
    };
    CorporationListResponse: {
      items: Array<components["schemas"]["CorporationResponse"]>;
      total: number;
    };
    CorporationMergerRequest: {
      effective_date: string;
      evidence: string;
      surviving_corporation_id: string;
    };
    CorporationResponse: {
      address: string;
      category: "corporation" | "individual";
      corporate_number: string | null;
      corporation_key: string;
      created_at: string;
      id: string;
      name: string;
      representative_name: string;
      status: "active" | "dissolved" | "merged_out";
      updated_at: string;
      usage_status?: "not_started" | "active" | "suspended";
      valid_from?: string | null;
      valid_to?: string | null;
    };
    CorporationRoleLiteral: "corporation_admin" | "corporation_viewer" | "none";
    CorporationStatusChangeRequest: {
      effective_date?: string | null;
      evidence?: string | null;
      status: "dissolved";
    };
    CorporationStoreBrandItem: {
      corporation_id: string;
      id: string;
      name: string;
    };
    CorporationStoreBrandRequest: {
      name: string;
    };
    CorporationUpdateRequest: {
      address?: string | null;
      corporate_number?: string | null;
      evidence?: string | null;
      name?: string | null;
      representative_name?: string | null;
      valid_from?: string | null;
      valid_to?: string | null;
    };
    CorporationUsageStatusChangeRequest: {
      usage_status: "not_started" | "active" | "suspended";
    };
    CorrectLabResultRequest: {
      expected_revision: number;
      item_name: string;
      lab_item_name?: string | null;
      measured_on: string;
      measured_value: number | string;
      reason: string;
      source: string;
      unit: string;
    };
    CorrectStoreLocation: {
      data: components["schemas"]["StoreLocationUpdateRequest"];
      kind: "location_correct";
      valid_from: string;
    };
    CorrectWorkRecordRequest: {
      breaks?: Array<components["schemas"]["WorkSpanRequest"]>;
      confirmed: boolean;
      correction_reason: string;
      kind: "planned" | "actual";
      span: components["schemas"]["WorkSpanRequest"];
      store_id: string;
    };
    CreateAuditReviewRequest: {
      period_from: string;
      period_to: string;
      summary_note: string;
    };
    CreateDelegatedSupportSessionRequest: {
      allowed_operations: Array<components["schemas"]["DelegatedSupportOperationLiteral"]>;
      reason: string;
      store_id?: string | null;
      valid_from: string;
      valid_to: string;
      vendor_user_id: string;
    };
    CreateJobTitleRequest: {
      default_operations?: Array<components["schemas"]["JobTitleDefaultOperationLiteral"]>;
      name: string;
    };
    CreateVendorUserV2Request: {
      display_name: string;
      email: string;
      password: string;
      roles?: Array<"vendor_admin" | "vendor_member">;
      valid_until?: string | null;
    };
    CsvImportRequest: {
      file_name?: string | null;
      payload: string;
    };
    DailyCareEventItemView: {
      created_at: string;
      event_id: string;
      event_type_id: string;
      event_type_name: string;
      has_previous_precaution: boolean;
      is_future_scheduled: boolean;
      patient: components["schemas"]["PatientIdentityView"];
      patient_id: string;
      progress_status: components["schemas"]["DailyProgressLiteral"];
      reference_at: string;
      reference_time_kind: components["schemas"]["ReferenceTimeKind"];
      store_id: string;
      store_name: string;
    };
    DailyCareEventsView: {
      has_next: boolean;
      is_future_date: boolean;
      items: Array<components["schemas"]["DailyCareEventItemView"]>;
      page: number;
      page_size: number;
      target_date: string;
      total_count: number;
    };
    DailyProgressLiteral: "unstarted" | "draft" | "confirmed" | "reopen_pending";
    DayExceptionKindValue: "special_opening" | "temporary_closure" | "holiday";
    DelegatedSupportAuthorizationView: {
      allowed: boolean;
      session_id: string;
      status: components["schemas"]["DelegatedSupportStatusLiteral"];
      valid_from: string;
      valid_to: string;
    };
    DelegatedSupportOperationLiteral: "read" | "search" | "maintenance";
    DelegatedSupportSessionView: {
      allowed_operations: Array<components["schemas"]["DelegatedSupportOperationLiteral"]>;
      approved_at: string | null;
      approved_by: string | null;
      ended_at: string | null;
      ended_by: string | null;
      id: string;
      reason: string;
      requested_at: string;
      requested_by: string;
      revoked_at: string | null;
      revoked_by: string | null;
      started_at: string | null;
      status: components["schemas"]["DelegatedSupportStatusLiteral"];
      store_id: string | null;
      store_name: string | null;
      tenant_id: string;
      valid_from: string;
      valid_to: string;
      vendor_display_name: string | null;
      vendor_user_id: string;
    };
    DelegatedSupportStatusLiteral: "requested" | "approved" | "active" | "ended" | "revoked";
    DesignationAuditRequest: {
      evidence?: string | null;
    };
    DirectPermissionRequest: {
      conditions?: {
        [key: string]: boolean | string;
      } | null;
      operation: components["schemas"]["TenantOperationLiteral"];
      store_id?: string | null;
      target_scope: components["schemas"]["PermissionTargetScopeLiteral"];
      valid_from?: string | null;
      valid_to?: string | null;
    };
    DirectPermissionView: {
      conditions: {
        [key: string]: boolean | string;
      };
      granted_at: string;
      granted_by: string;
      id: string;
      operation: components["schemas"]["TenantOperationLiteral"];
      store_id: string | null;
      store_name: string | null;
      target_scope: components["schemas"]["PermissionTargetScopeLiteral"];
      valid_from?: string | null;
      valid_from_set?: boolean;
      valid_to?: string | null;
      valid_to_set?: boolean;
    };
    DisplaySettingsView: {
      footer_display: Array<components["schemas"]["FooterItemView"]>;
      footer_source: "personal" | "store" | "corporation" | "default";
      masters: components["schemas"]["StoreMastersView"];
    };
    DraftNotificationRequest: {
      applicable_from?: string | null;
      applicable_to?: string | null;
      assessment_id?: string | null;
      evidence_refs?: Array<string>;
      kind?: string;
      requirement_version_id: string;
      store_id: string;
    };
    DraftPeriodicReportRequest: {
      kind: string;
      recipient: string;
      store_id: string;
      submission_copy_refs?: Array<string>;
      submission_deadline: string;
      target_period_end: string;
      target_period_start: string;
    };
    DraftPharmacistNoticeRequest: {
      effective_date: string;
      movement_kind: string;
      recipient: string;
      recipient_kind: string;
      staff_id: string;
      store_id: string;
      submission_copy_refs?: Array<string>;
      submission_deadline: string;
    };
    DraftRequest: {
      entries: {
        [key: string]: string;
      };
      occurred_at?: string | null;
      on_behalf_of_user_id?: string | null;
      version: number;
    };
    DrugMatchCategoryLiteral: "dispensed" | "note_concomitant_otc" | "profile_concomitant";
    DrugSearchItemView: {
      event_id: string | null;
      match_category: components["schemas"]["DrugMatchCategoryLiteral"];
      matched_medication_name: string;
      patient: components["schemas"]["PatientIdentityView"];
      patient_id: string;
      recorded_at: string | null;
      recorded_date: string | null;
      store_id: string | null;
      store_name: string;
    };
    DrugSearchRequest: {
      end_date?: string | null;
      page?: number;
      page_size?: number;
      query: string;
      scope_store_id?: string | null;
      start_date?: string | null;
    };
    DrugSearchResultView: {
      end_date: string;
      has_next: boolean;
      items: Array<components["schemas"]["DrugSearchItemView"]>;
      page: number;
      page_size: number;
      start_date: string;
      total_count: number;
    };
    EndStoreBrand: {
      data: components["schemas"]["StoreBrandEndRequest"];
      kind: "brand_end";
      valid_from: string;
    };
    ErrorAction: {
      action_type: components["schemas"]["ErrorActionType"];
      label: string;
    };
    ErrorActionType: "cancel" | "retry" | "fix_input" | "reload" | "go_back" | "save_draft" | "contact_support";
    ErrorDetailScalar: string | number | boolean | null;
    ErrorResponse: {
      actions: Array<components["schemas"]["ErrorAction"]>;
      code: string;
      detail: string;
      details?: {
        [key: string]: components["schemas"]["ErrorDetailScalar"];
      } | null;
      errors?: Array<components["schemas"]["ValidationErrorDetail"]> | null;
      how_to_fix: string;
      reason: string;
      reassurance: string;
      title: string;
      way_out: string;
    };
    EventLinkRequest: {
      relation_type: components["schemas"]["RelationTypeInput"];
      source_event_id: string;
      target_event_id: string;
    };
    EventLinkSummaryView: {
      event_ref: string;
      event_type_name: string;
      occurred_at: string;
      relation_type: string;
    };
    EventLinkView: {
      id: string;
      registered_at: string;
      registered_by: string;
      relation_type: components["schemas"]["RelationTypeInput"];
      source_event_id: string;
      target_event_id: string;
    };
    EventRequest: {
      dispensed_medications?: Array<components["schemas"]["MedicationEntryRequest"]>;
      event_type_id: string;
      occurred_at?: string | null;
      patient_id: string;
      scheduled_at?: string | null;
    };
    EventTypeRequest: {
      name: string;
    };
    EventTypeView: {
      active: boolean;
      custom: boolean;
      id: string;
      name: string;
    };
    EventVersion: {
      id: string;
      version: number;
    };
    EventView: {
      author_id: string | null;
      clinical_profile_snapshot?: components["schemas"]["ClinicalProfileSnapshotView"] | null;
      confirmed_at: string | null;
      confirmed_by: string | null;
      dispensed_medications?: Array<components["schemas"]["MedicationEntryView"]>;
      draft: {
        [key: string]: string;
      } | null;
      draft_on_behalf_of_user_id?: string | null;
      effective_entries?: {
        [key: string]: string;
      } | null;
      event_type_id: string;
      event_type_name: string;
      has_confirmed_revisions?: boolean;
      id: string;
      is_future_scheduled?: boolean;
      linked_sources?: Array<components["schemas"]["EventLinkSummaryView"]>;
      nsips_change_visible?: boolean;
      nsips_receipt_version?: number | null;
      occurred_at: string;
      progress_status?: components["schemas"]["DailyProgressLiteral"];
      public_ref?: string;
      reopen_pending?: boolean;
      scheduled_at?: string | null;
      settings: components["schemas"]["ResolvedSettingsView"];
      store_id: string;
      store_name?: string;
      version: number;
    };
    ExternalSummaryResponse: {
      confirmed_at: string;
      id: string;
      source_note: string;
      store_id: string;
      summary_values: Array<[string, string]>;
      target_period_end: string;
      target_period_start: string;
    };
    FacilityLicenseConfirmationRequest: {
      confirmed: boolean;
      evidence?: string | null;
    };
    FacilityLicenseItem: {
      confirmed: boolean;
      evidence: string | null;
      expires_on: string | null;
      holder: string;
      id: string;
      issuer: string;
      kind: components["schemas"]["FacilityLicenseKindValue"];
      number: string;
      predecessor_id: string | null;
      recorded_at: string;
      recorded_by: string | null;
      store_id: string;
      valid_from: string;
      valid_to: string | null;
    };
    FacilityLicenseKindValue: "pharmacy_opening" | "narcotics_retail" | "store_sales" | "other";
    FacilityLicenseRequest: {
      confirmed?: boolean;
      evidence?: string | null;
      expires_on?: string | null;
      holder: string;
      issuer: string;
      kind: components["schemas"]["FacilityLicenseKindValue"];
      number: string;
      predecessor_id?: string | null;
      valid_from: string;
      valid_to?: string | null;
    };
    FamilyPharmacistAssessmentView: {
      as_of: string;
      certified_pharmacist_verified: boolean;
      community_activity_verified: boolean;
      experience_years: string;
      finalized: boolean;
      full_time_average_tenure_years: string;
      id: string;
      managing_pharmacist_tenure_years: string;
      person_missing: Array<components["schemas"]["MissingFamilyPharmacistPersonRequirementLiteral"]>;
      recorded_at: string;
      recorded_by: string | null;
      staff_id: string;
      store_id: string;
      store_missing: Array<components["schemas"]["MissingFamilyPharmacistStoreRequirementLiteral"]>;
      store_tenure_start: string;
      tenure_basis: string;
      unverified_evidence_ids: Array<string>;
      weekly_hours: string;
    };
    FamilyPharmacistAssessRequest: {
      as_of: string;
      store_id: string;
    };
    FollowUpHandoverRequest: {
      event_type_id: string;
      occurred_at: string;
      source_event_id: string;
    };
    FollowUpHandoverView: {
      receiving_event_id: string;
      receiving_store_id: string;
      record_id: string;
      source_event_id: string;
      source_store_id: string;
    };
    FooterItemRequest: {
      key: components["schemas"]["FooterKey"];
      visible: boolean;
    };
    FooterItemView: {
      key: components["schemas"]["FooterKey"];
      visible: boolean;
    };
    FooterKey: "timeline" | "summary" | "inquiry" | "prescription_matrix" | "medication_usage_history" | "lab_result" | "prescription_audit" | "remaining_medication";
    FourPointSetResponse: {
      as_of: string;
      confirmed_facility_standards: Array<string>;
      insurance_pharmacy_code?: string | null;
      managing_pharmacist_name?: string | null;
      managing_pharmacist_staff_id?: string | null;
      opener_corporation_id: string;
      opener_corporation_name: string;
      recorded_as_of?: string | null;
      store_id: string;
    };
    GroupAssessmentConfirmRequest: {
      basis_date: string;
      evidence: string;
      regime_version: string;
      target_corporation_ids: Array<string>;
    };
    GroupAssessmentListResponse: {
      items: Array<components["schemas"]["GroupAssessmentResponse"]>;
      total: number;
    };
    GroupAssessmentResponse: {
      basis_date: string;
      confirmed_at?: string | null;
      confirmed_by?: string | null;
      created_at: string;
      evidence?: string | null;
      id: string;
      member_corporation_ids: Array<string>;
      recorded_by?: string | null;
      regime_version: string;
      status: string;
      target_corporation_ids: Array<string>;
    };
    HealthResponse: {
      service: string;
      status: "ok";
    };
    "HolidayRotationData-Input": {
      intervals: Array<components["schemas"]["OpeningIntervalData-Input"]>;
      on: string;
    };
    "HolidayRotationData-Output": {
      intervals: Array<components["schemas"]["OpeningIntervalData-Output"]>;
      on: string;
    };
    HTTPValidationError: {
      detail?: Array<components["schemas"]["ValidationError"]>;
    };
    InitialTenantAdminRequest: {
      contact?: string | null;
      email?: string | null;
      family_name: string;
      given_name: string;
      login_id: string;
      password: string;
      valid_until?: string | null;
    };
    InspectionItemRequest: {
      item_code: string;
      item_name: string;
      note?: string | null;
      result: string;
    };
    InspectionItemResponse: {
      item_code: string;
      item_name: string;
      note?: string | null;
      result: string;
    };
    InsuranceDesignationItem: {
      activated_at: string | null;
      code: string;
      corporation_id: string;
      designated_on: string;
      electronic_certificate_installed_at: string | null;
      evidence: string | null;
      fee_schedule: string;
      id: string;
      institution: string;
      predecessor_id: string | null;
      prefecture: string;
      recorded_at: string;
      recorded_by: string | null;
      store_id: string;
      valid_from: string;
      valid_to: string | null;
    };
    InsuranceDesignationRequest: {
      corporation_id?: string | null;
      designated_on: string;
      evidence?: string | null;
      fee_schedule: string;
      institution: string;
      predecessor_id?: string | null;
      prefecture: string;
      valid_from: string;
      valid_to?: string | null;
    };
    IssueTerminalCertificateRequest: {
      fingerprint: string;
      issuer?: string | null;
      notes?: string | null;
      serial: string;
      subject?: string | null;
      terminal_label: string;
      valid_from?: string | null;
      valid_to: string;
    };
    JobTitleDefaultOperationLiteral: "medication_history_read" | "medication_history_write" | "medication_history_confirm" | "personal_settings_manage";
    JobTitleView: {
      created_at: string;
      default_operations: Array<components["schemas"]["JobTitleDefaultOperationLiteral"]>;
      id: string;
      name: string;
      system_key: "pharmacist" | "clerk" | "dietitian" | "dispensing_assistant" | null;
      updated_at: string;
    };
    LabItemRequest: {
      high?: string;
      low?: string;
      name: string;
      unit?: string;
    };
    LabItemView: {
      high: string;
      low: string;
      name: string;
      unit: string;
    };
    LabResultItemView: {
      correction_reason: string | null;
      created_at: string;
      id: string;
      item_name: string;
      lab_item_name: string | null;
      measured_on: string;
      measured_value: string;
      recorded_at: string;
      revision: number;
      series_id: string;
      source: string;
      store_id: string;
      store_name: string;
      unit: string;
    };
    LabResultListView: {
      has_next: boolean;
      items: Array<components["schemas"]["LabResultItemView"]>;
      page: number;
      page_size: number;
      patient_ref: string;
      total_count: number;
    };
    LandingEmptyStateKind: "none" | "corporation_admin_empty" | "store_user_no_stores";
    ManagedStoreSummary: {
      id: string;
      name: string;
    };
    ManagingPharmacistAssessment: {
      as_of: string;
      missing: Array<"appointment" | "pharmacy_experience" | "weekly_hours" | "continuous_tenure">;
      status: "not_applicable" | "compliant" | "non_compliant";
      store_id: string;
    };
    ManagingPharmacistCandidateView: {
      name: string;
      staff_id: string;
    };
    ManagingPharmacistRequirementWarning: "pharmacy_experience" | "weekly_hours" | "continuous_tenure";
    MarkStoreMasterApplicationAppliedRequest: {
      applied_at?: string | null;
      evidence?: string | null;
    };
    MarkStoreMasterApplicationFailedRequest: {
      evidence?: string | null;
      failure_reason: string;
    };
    MedicalSafetyInspectionListResponse: {
      items: Array<components["schemas"]["MedicalSafetyInspectionResponse"]>;
      total: number;
    };
    MedicalSafetyInspectionResponse: {
      findings: Array<string>;
      guideline_ref: string;
      has_non_compliance: boolean;
      id: string;
      inspected_at: string;
      inspected_by: string;
      items: Array<components["schemas"]["InspectionItemResponse"]>;
      procedure_refs: Array<string>;
      store_id: string;
      target_period_end: string;
      target_period_start: string;
    };
    MedicationEntryRequest: {
      brand_name?: string;
      generic_name?: string;
      ingredient_name?: string;
    };
    MedicationEntryView: {
      brand_name: string;
      days?: string;
      dispensed_quantity?: string;
      dosage?: string;
      dose_per_time?: string;
      drug_code?: string;
      frequency_per_day?: string;
      generic_name: string;
      ingredient_name: string;
    };
    MedicationUsageCategoryLiteral: "dispensed" | "concomitant" | "otc";
    MedicationUsageHistoryItemView: {
      category: components["schemas"]["MedicationUsageCategoryLiteral"];
      days?: string;
      dosage?: string;
      dose_per_time?: string;
      event_ref: string;
      event_type_name: string;
      frequency_per_day?: string;
      medication_name: string;
      note_field_name?: string;
      occurred_at: string;
      recorded_date: string;
      source: components["schemas"]["MedicationUsageSourceLiteral"];
      store_id: string;
      store_name: string;
    };
    MedicationUsageHistoryView: {
      has_next: boolean;
      items: Array<components["schemas"]["MedicationUsageHistoryItemView"]>;
      page: number;
      page_size: number;
      patient_ref: string;
      summaries?: Array<components["schemas"]["MedicationUsageSummaryView"]>;
      total_count: number;
    };
    MedicationUsageSourceLiteral: "dispensed" | "profile_snapshot" | "note";
    MedicationUsageSummaryView: {
      category: components["schemas"]["MedicationUsageCategoryLiteral"];
      first_prescribed_date: string;
      last_prescribed_date: string;
      medication_name: string;
      prescription_count: number;
    };
    MissingFamilyPharmacistPersonRequirementLiteral: "weekly_hours" | "store_tenure" | "pharmacy_experience" | "certified_pharmacist" | "community_activity";
    MissingFamilyPharmacistStoreRequirementLiteral: "full_time_average_tenure" | "managing_pharmacist_tenure";
    NarcoticsRetailLicenseCheck: {
      allowed: boolean;
      as_of: string;
      license_number: string | null;
    };
    NotificationListResponse: {
      items: Array<components["schemas"]["NotificationResponse"]>;
      total: number;
    };
    NotificationResponse: {
      applicable_from?: string | null;
      applicable_to?: string | null;
      assessment_id?: string | null;
      confirmed_at?: string | null;
      effective_for_billing: boolean;
      evidence_refs: Array<string>;
      history: Array<string>;
      id: string;
      kind: string;
      requirement_version_id: string;
      status: string;
      store_id: string;
      submitted_at?: string | null;
      withdrawn_at?: string | null;
    };
    NsipsBillingPointRequest: {
      category: "base" | "addition";
      code: string;
      name: string;
      points: number;
    };
    NsipsBillingRequest: {
      points: Array<components["schemas"]["NsipsBillingPointRequest"]>;
    };
    NsipsChangeRequest: {
      base_version: number;
      receipt_version: number;
    };
    NsipsCsvImportView: {
      results: Array<components["schemas"]["NsipsCsvReceiptResult"]>;
    };
    NsipsCsvReceiptResult: {
      applied: string;
      created_patient: boolean;
      event_id: string;
      patient_id: string;
      public_ref: string;
      receipt_id: string;
      version: number;
    };
    NsipsDrugRequest: {
      days_supply: number;
      dosage: string;
      dosage_quantity?: number | null;
      dosage_unit?: string;
      drug_code: string;
      drug_code_type?: string;
      drug_name: string;
      info_category?: string;
      is_potency?: boolean;
      single_daily_dose_count?: number | null;
      single_dose_amount?: number | null;
      supplements?: Array<components["schemas"]["NsipsDrugSupplementRequest"]>;
      uneven_dose_pattern_code?: string;
      uneven_doses?: Array<number | null>;
      unit_conversion_factor?: number | null;
      yj_code?: string;
    };
    NsipsDrugSupplementRequest: {
      category_code: string;
      supplementary_usage_code?: string;
      text: string;
    };
    NsipsImportFileView: {
      failure_reason: string | null;
      file_id: string;
      file_name: string;
      id: string;
      is_bulk: boolean;
      operation: components["schemas"]["NsipsOperationLiteral"];
      processed_at: string | null;
      raw_payload: string;
      received_at: string;
      retention_until: string | null;
      status: components["schemas"]["NsipsImportStatusLiteral"];
      store_id: string;
      target_event_id: string | null;
      target_event_ids: Array<string>;
    };
    NsipsImportStatusLiteral: "pending" | "applied" | "failed";
    NsipsIngestRequest: {
      billing?: components["schemas"]["NsipsBillingRequest"] | null;
      file_name: string;
      patient?: components["schemas"]["NsipsPatientRequest"] | null;
      prescription?: components["schemas"]["NsipsPrescriptionRequest"] | null;
    };
    NsipsIngestResponse: {
      already_applied?: boolean;
      error_text?: string;
      file_id: string;
      medication_history_entry_id?: string | null;
      operation: components["schemas"]["NsipsOperationLiteral"];
      patient_id?: string | null;
      reception_id?: string | null;
      status: components["schemas"]["NsipsImportStatusLiteral"];
    };
    NsipsNarcoticInfoRequest: {
      license_number: string;
      patient_address: string;
      patient_phone: string;
    };
    NsipsOperationLiteral: "create" | "update" | "delete";
    NsipsPatientRequest: {
      address: string;
      date_of_birth: string;
      insurance_number: string;
      insurance_symbol: string;
      kana: string;
      local_patient_number?: string;
      name: string;
      sex: "male" | "female" | "unknown";
    };
    NsipsPolicy: "reopen" | "keep_completed";
    NsipsPrescriptionRequest: {
      department_name: string;
      dispensing_date: string;
      expiration_date?: string | null;
      institution_name: string;
      narcotic_info?: components["schemas"]["NsipsNarcoticInfoRequest"] | null;
      prescriber_name: string;
      prescription_date: string;
      refill_total_uses?: number | null;
      remaining_medication_check_code?: string;
      remarks?: Array<components["schemas"]["NsipsRemarkRequest"]>;
      rp_groups: Array<components["schemas"]["NsipsRpGroupRequest"]>;
    };
    NsipsRecompleteRequest: {
      base_version: number;
      receipt_version: number;
    };
    NsipsRemarkRequest: {
      remark_type_code?: string;
      sequence_number: number;
      text: string;
    };
    NsipsRpGroupRequest: {
      daily_frequency?: number | null;
      dispensing_quantity: number;
      dosage_form_code: string;
      dosage_form_name?: string;
      drugs: Array<components["schemas"]["NsipsDrugRequest"]>;
      rp_number: number;
      usage_code?: string;
      usage_name: string;
      usage_supplements?: Array<components["schemas"]["NsipsRpUsageSupplementRequest"]>;
    };
    NsipsRpUsageSupplementRequest: {
      body_site_code?: string;
      category_code: string;
      supplementary_usage_code?: string;
      text: string;
    };
    NsipsStateView: {
      change_visible: boolean;
      receipt_version: number | null;
      reopen_pending: boolean;
      version: number;
    };
    "OpeningDayExceptionData-Input": {
      intervals?: Array<components["schemas"]["OpeningIntervalData-Input"]>;
      kind: components["schemas"]["DayExceptionKindValue"];
      on: string;
    };
    "OpeningDayExceptionData-Output": {
      intervals?: Array<components["schemas"]["OpeningIntervalData-Output"]>;
      kind: components["schemas"]["DayExceptionKindValue"];
      on: string;
    };
    "OpeningIntervalData-Input": {
      end: string;
      start: string;
    };
    "OpeningIntervalData-Output": {
      end: string;
      start: string;
    };
    OpeningStatusValue: "within_business_hours" | "outside_hours" | "temporary_closure" | "holiday_rotation";
    PatientDetailProfileView: {
      address?: string;
      adverse_reactions?: Array<string>;
      age: number | null;
      allergies?: Array<string>;
      birth_date: string | null;
      concomitant_medications?: Array<components["schemas"]["MedicationEntryView"]>;
      full_name: string;
      full_name_kana: string;
      has_ongoing_precaution?: boolean;
      height_cm?: string | null;
      last_visit_date: string | null;
      phone?: string;
      public_ref: string;
      sex: components["schemas"]["PatientSexLiteral"];
      version?: number;
      weight_kg?: string | null;
    };
    PatientDetailView: {
      events: Array<components["schemas"]["EventView"]>;
      has_next?: boolean;
      history_order?: components["schemas"]["PersonalOrder"];
      is_viewing_past_reception: boolean;
      latest_event_ref: string | null;
      page?: number;
      page_size?: number;
      profile: components["schemas"]["PatientDetailProfileView"];
      selected_event: components["schemas"]["EventView"] | null;
      total_count?: number;
    };
    PatientEventRequest: {
      dispensed_medications?: Array<components["schemas"]["MedicationEntryRequest"]>;
      event_type_id: string;
      occurred_at?: string | null;
      scheduled_at?: string | null;
    };
    PatientHistoryRequest: {
      patient_id: string;
    };
    PatientHistoryView: {
      adverse_reactions: Array<string>;
      allergies: Array<string>;
      concomitant_medications?: Array<components["schemas"]["MedicationEntryView"]>;
      events: Array<components["schemas"]["EventView"]>;
      has_ongoing_precaution?: boolean;
      history_order?: components["schemas"]["PersonalOrder"];
      patient?: components["schemas"]["PatientIdentityView"] | null;
    };
    PatientIdentityView: {
      age: number | null;
      birth_date: string | null;
      full_name: string;
      full_name_kana: string;
      last_visit_date: string | null;
      public_ref?: string;
      sex: components["schemas"]["PatientSexLiteral"];
    };
    PatientListItemView: {
      has_allergy_info: boolean;
      has_ongoing_precaution: boolean;
      has_remaining_medication_note: boolean;
      has_unfinalized_entry: boolean;
      last_event_at: string | null;
      own_store_record_count: number;
      patient: components["schemas"]["PatientIdentityView"];
      patient_id: string;
      previous_event_at: string | null;
    };
    PatientListRequest: {
      drug_query?: string;
      history_text_query?: string;
      page?: number;
      page_size?: number;
      patient_query?: string;
      sort?: components["schemas"]["PatientListSort"];
      store_id?: string | null;
      today_only?: boolean;
      unfinalized_only?: boolean;
    };
    PatientListResultView: {
      has_next: boolean;
      items: Array<components["schemas"]["PatientListItemView"]>;
      max_limit_reached: boolean;
      page: number;
      page_size: number;
      total_count: number;
    };
    PatientListSort: "recent_visit_desc" | "name_asc" | "patient_id_asc";
    PatientProfileUpdateRequest: {
      address?: string;
      adverse_reactions?: Array<string>;
      allergies?: Array<string>;
      concomitant_medications?: Array<components["schemas"]["MedicationEntryRequest"]>;
      has_ongoing_precaution?: boolean;
      height_cm?: number | string | null;
      phone?: string;
      version: number;
      weight_kg?: number | string | null;
    };
    PatientSearchItemView: {
      latest_event_at?: string | null;
      latest_store_name?: string;
      patient: components["schemas"]["PatientIdentityView"];
      patient_id: string;
    };
    PatientSearchRequest: {
      birth_date?: string | null;
      query: string;
      scope_store_id?: string | null;
      sex?: components["schemas"]["PatientSexLiteral"] | null;
    };
    PatientSearchResultView: {
      has_more: boolean;
      items: Array<components["schemas"]["PatientSearchItemView"]>;
      total_count: number;
    };
    PatientSexLiteral: "male" | "female" | "unknown";
    PeriodicReportListResponse: {
      items: Array<components["schemas"]["PeriodicReportResponse"]>;
      total: number;
    };
    PeriodicReportResponse: {
      accepted_at?: string | null;
      history: Array<string>;
      id: string;
      is_accepted: boolean;
      kind: string;
      recipient: string;
      return_reason?: string | null;
      returned_at?: string | null;
      status: string;
      store_id: string;
      submission_copy_refs: Array<string>;
      submission_deadline: string;
      submitted_at?: string | null;
      target_period_end: string;
      target_period_start: string;
    };
    PermissionAuditLogView: {
      action: components["schemas"]["AuditActionLiteral"];
      actor_user_id: string;
      conditions: {
        [key: string]: boolean | string;
      };
      id: string;
      occurred_at: string;
      permission: components["schemas"]["AuditPermissionLiteral"];
      reason: string | null;
      store_id: string | null;
      target_scope: components["schemas"]["PermissionTargetScopeLiteral"];
      target_user_id: string;
    };
    PermissionTargetScopeLiteral: "corporation" | "store" | "self";
    PersonalFooterRequest: {
      footer_display?: Array<components["schemas"]["FooterItemRequest"]> | null;
    };
    PersonalOrder: "newest_first" | "oldest_first";
    PersonalSettingsRequest: {
      history_order: components["schemas"]["PersonalOrder"];
    };
    PersonalSettingsView: {
      footer_display?: Array<components["schemas"]["FooterItemView"]> | null;
      history_order: components["schemas"]["PersonalOrder"];
    };
    PharmacistNoticeListResponse: {
      items: Array<components["schemas"]["PharmacistNoticeResponse"]>;
      total: number;
    };
    PharmacistNoticeResponse: {
      accepted_at?: string | null;
      effective_date: string;
      history: Array<string>;
      id: string;
      is_accepted: boolean;
      movement_kind: string;
      recipient: string;
      recipient_kind: string;
      return_reason?: string | null;
      returned_at?: string | null;
      staff_id: string;
      status: string;
      store_id: string;
      submission_copy_refs: Array<string>;
      submission_deadline: string;
      submitted_at?: string | null;
    };
    PharmacyRecognitionListResponse: {
      items: Array<components["schemas"]["PharmacyRecognitionResponse"]>;
      total: number;
    };
    PharmacyRecognitionResponse: {
      authority: string;
      corporation_id: string;
      evidence?: string | null;
      id: string;
      kind: string;
      predecessor_id?: string | null;
      recorded_at: string;
      recorded_by?: string | null;
      status: string;
      store_id: string;
      valid_from: string;
      valid_to?: string | null;
    };
    PostingConfirmationData: {
      premises_confirmed: boolean;
      topic: components["schemas"]["PostingTopicValue"];
      website_confirmed: boolean;
    };
    PostingConfirmationRequest: {
      premises_confirmed: boolean;
      topic: components["schemas"]["PostingTopicValue"];
      website_confirmed: boolean;
    };
    PostingTopicValue: "opening_hours" | "night_holiday_surcharge_hours" | "dispensing_fee_schedule" | "notified_facility_standards" | "free_itemized_statement_including_zero_payment" | "itemized_statement_opt_out" | "online_eligibility_verification" | "selected_medical_care" | "combined_insurance_medical_expenses";
    PrescriptionAuditItemView: {
      audited_at: string;
      confirmation_summary: string;
      contraindication_status: components["schemas"]["AuditCheckStatusLiteral"];
      duplication_status: components["schemas"]["AuditCheckStatusLiteral"];
      id: string;
      inquiries?: Array<components["schemas"]["PrescriptionInquiryItemView"]>;
      interaction_status: components["schemas"]["AuditCheckStatusLiteral"];
      reception_ref: string;
      recorded_at: string;
      store_id: string;
      store_name: string;
    };
    PrescriptionAuditListView: {
      has_next: boolean;
      items: Array<components["schemas"]["PrescriptionAuditItemView"]>;
      page: number;
      page_size: number | string;
      patient_ref: string;
      total_count: number;
    };
    PrescriptionInquiryItemView: {
      audit_id: string;
      id: string;
      inquired_at: string;
      inquiry_content: string;
      prescription_changed: boolean;
      recorded_at: string;
      response_content: string | null;
    };
    PrescriptionInquiryRequest: {
      inquired_at: string;
      inquiry_content: string;
      prescription_changed?: boolean;
      response_content?: string | null;
    };
    PrescriptionMatrixCellValueView: {
      days: string;
      dosage: string;
      dose_per_time: string;
      frequency_per_day: string;
    };
    PrescriptionMatrixCellView: {
      days: string;
      dosage: string;
      dose_per_time: string;
      frequency_per_day: string;
      previous?: components["schemas"]["PrescriptionMatrixCellValueView"] | null;
    };
    PrescriptionMatrixColumnView: {
      event_ref: string;
      event_type_name: string;
      is_latest: boolean;
      occurred_at: string;
      prescription_date: string;
      store_id: string;
      store_name: string;
    };
    PrescriptionMatrixGroupView: {
      rows: Array<components["schemas"]["PrescriptionMatrixRowView"]>;
      usage_label: string;
    };
    PrescriptionMatrixRowView: {
      cells: Array<components["schemas"]["PrescriptionMatrixCellView"] | null>;
      medication_name: string;
    };
    PrescriptionMatrixView: {
      columns: Array<components["schemas"]["PrescriptionMatrixColumnView"]>;
      groups: Array<components["schemas"]["PrescriptionMatrixGroupView"]>;
      has_newer: boolean;
      has_older: boolean;
      offset: number;
      patient_ref: string;
      total_confirmed_count: number;
    };
    ProfessionalDevelopmentRequest: {
      category: "certification_renewal" | "training" | "community_activity";
      evaluation_framework: string;
      evidence_reference?: string | null;
      occurred_on: string;
      organizer: string;
      title: string;
      valid_from: string;
      valid_to?: string | null;
    };
    ProfessionalDevelopmentView: {
      category: "certification_renewal" | "training" | "community_activity";
      evaluation_framework: string;
      evidence_reference: string | null;
      id: string;
      occurred_on: string;
      organizer: string;
      recorded_at: string;
      recorded_by: string | null;
      staff_id: string;
      title: string;
      valid_from: string;
      valid_to: string | null;
      verification_note: string | null;
      verification_status: "unverified" | "verified" | "rejected";
      verified_at: string | null;
      verified_by: string | null;
    };
    PublicProgramDesignationListResponse: {
      items: Array<components["schemas"]["PublicProgramDesignationResponse"]>;
      total: number;
    };
    PublicProgramDesignationResponse: {
      authority: string;
      confirmed: boolean;
      corporation_id: string;
      evidence?: string | null;
      id: string;
      kind: string;
      number: string;
      predecessor_id?: string | null;
      recorded_at: string;
      recorded_by?: string | null;
      store_id: string;
      valid_from: string;
      valid_to?: string | null;
    };
    QualificationRequest: {
      experience_years: number | string;
      identifier: string;
      kind: string;
      valid_from: string;
      valid_to?: string | null;
    };
    QualificationView: {
      experience_years: string;
      id: string;
      identifier: string;
      kind: string;
      recorded_at: string;
      recorded_by: string | null;
      valid_from: string;
      valid_to: string | null;
    };
    RecordFacilityLicense: {
      data: components["schemas"]["FacilityLicenseRequest"];
      kind: "license_record";
    };
    RecordInspectionRequest: {
      findings?: Array<string>;
      guideline_ref: string;
      inspected_by?: string | null;
      items: Array<components["schemas"]["InspectionItemRequest"]>;
      procedure_refs?: Array<string>;
      store_id: string;
      target_period_end: string;
      target_period_start: string;
    };
    RecordPendingDesignation: {
      corporation_id?: string | null;
      designated_on: string;
      evidence?: string | null;
      fee_schedule: string;
      institution: string;
      kind: "insurance_designation_pending";
      predecessor_id?: string | null;
      prefecture: string;
      valid_from: string;
      valid_to?: string | null;
    };
    RecordStaffReturnRequest: {
      return_date: string;
      return_store_id: string;
    };
    RecordStoreBrand: {
      data: components["schemas"]["StoreBrandCreateRequest"];
      kind: "brand_record";
    };
    RecordStoreLocation: {
      data: components["schemas"]["StoreLocationCreateRequest"];
      kind: "location_record";
    };
    ReferenceTimeKind: "occurred" | "scheduled";
    RegisterExternalSummaryRequest: {
      source_note: string;
      store_id: string;
      summary_values?: Array<[string, number | string]>;
      target_period_end: string;
      target_period_start: string;
    };
    RegisterLabResultRequest: {
      item_name: string;
      lab_item_name?: string | null;
      measured_on: string;
      measured_value: number | string;
      source: string;
      unit: string;
    };
    RegisterPatientRequest: {
      address?: string;
      allergies?: Array<string>;
      birth_date?: string | null;
      full_name: string;
      full_name_kana: string;
      height_cm?: number | string | null;
      phone?: string;
      sex?: components["schemas"]["PatientSexLiteral"];
      weight_kg?: number | string | null;
    };
    RegisterPharmacyRecognitionRequest: {
      authority: string;
      evidence?: string | null;
      kind: string;
      predecessor_id?: string | null;
      status?: string;
      valid_from: string;
      valid_to?: string | null;
    };
    RegisterPrescriptionAuditRequest: {
      audited_at: string;
      confirmation_summary: string;
      contraindication_status: string;
      duplication_status: string;
      inquiry?: components["schemas"]["PrescriptionInquiryRequest"] | null;
      interaction_status: string;
      reception_ref: string;
    };
    RegisterPublicProgramDesignationRequest: {
      authority: string;
      confirmed?: boolean;
      evidence?: string | null;
      kind: string;
      number: string;
      predecessor_id?: string | null;
      valid_from: string;
      valid_to?: string | null;
    };
    RegisterReimbursementMasterRolloutRequest: {
      effective_date: string;
      evidence?: string | null;
      kind: string;
      region: string;
      source_reference?: string | null;
      store_ids: Array<string>;
      version: string;
    };
    RegisterRemainingMedicationRequest: {
      confirmed: boolean;
      has_remaining?: boolean | null;
      next_confirmation_plan?: string | null;
      reason?: string | null;
      reception_ref: string;
      remaining_quantity?: string | null;
    };
    ReimbursementMasterRolloutListResponse: {
      items: Array<components["schemas"]["ReimbursementMasterRolloutResponse"]>;
      total: number;
    };
    ReimbursementMasterRolloutResponse: {
      effective_date: string;
      evidence?: string | null;
      id: string;
      kind: string;
      recorded_at?: string | null;
      recorded_by?: string | null;
      region: string;
      source_reference?: string | null;
      store_applications?: Array<components["schemas"]["StoreMasterApplicationResponse"]>;
      version: string;
    };
    RelationTypeInput: "related" | "follow_up_source";
    RelocateStoreLocation: {
      data: components["schemas"]["StoreLocationRelocateRequest"];
      kind: "location_relocate";
    };
    RemainingMedicationItemView: {
      confirmed: boolean;
      has_remaining: boolean | null;
      id: string;
      next_confirmation_plan: string | null;
      reason: string | null;
      reception_at: string;
      reception_ref: string;
      recorded_at: string;
      remaining_quantity: string | null;
      store_id: string;
      store_name: string;
    };
    RemainingMedicationListView: {
      has_next: boolean;
      items: Array<components["schemas"]["RemainingMedicationItemView"]>;
      page: number;
      page_size: number;
      patient_ref: string;
      total_count: number;
    };
    RenewTerminalCertificateRequest: {
      fingerprint: string;
      issuer?: string | null;
      notes?: string | null;
      revocation_reason?: string | null;
      serial: string;
      subject?: string | null;
      valid_from?: string | null;
      valid_to: string;
    };
    ResetStaffPasswordRequest: {
      password: string;
    };
    ResetVendorUserPasswordRequest: {
      password: string;
    };
    ResolvedSettingsView: {
      checklist: Array<string>;
      corporation_version: string | null;
      nsips_change_policy: components["schemas"]["NsipsPolicy"];
      store_version: string | null;
    };
    RetentionExportApproveRequest: {
      evidence?: string | null;
    };
    RetentionExportCreateRequest: {
      corporation_id: string;
      custodian_name: string;
      evidence?: string | null;
      record_types: Array<string>;
      retention_until: string;
      storage_contract_confirmed?: boolean;
      store_ids: Array<string>;
    };
    RetentionExportHandoverRequest: {
      evidence?: string | null;
    };
    RetentionExportListResponse: {
      items: Array<components["schemas"]["RetentionExportResponse"]>;
      total: number;
    };
    RetentionExportOutputRequest: {
      evidence?: string | null;
      idempotency_key: string;
      record_counts?: Array<Array<string | number>>;
    };
    RetentionExportReceiveRequest: {
      evidence?: string | null;
    };
    RetentionExportResponse: {
      approved_at?: string | null;
      approved_by?: string | null;
      corporation_id: string;
      custodian_name: string;
      evidence?: string | null;
      exported_at?: string | null;
      handed_over_at?: string | null;
      id: string;
      idempotency_key?: string | null;
      received_at?: string | null;
      received_by?: string | null;
      record_counts?: Array<Array<string | number>>;
      record_types: Array<string>;
      recorded_by?: string | null;
      restore_verified_at?: string | null;
      restore_verified_by?: string | null;
      retention_until: string;
      status: string;
      storage_contract_confirmed?: boolean;
      store_ids: Array<string>;
    };
    RetentionExportRestoreRequest: {
      evidence?: string | null;
    };
    RetryStoreMasterApplicationRequest: {
      evidence?: string | null;
    };
    ReturnPeriodicReportRequest: {
      return_reason: string;
    };
    ReturnPharmacistNoticeRequest: {
      return_reason: string;
    };
    RevisionKindInput: "addendum" | "correction";
    RevisionRequest: {
      base_version: number;
      entries: {
        [key: string]: string;
      };
      kind: components["schemas"]["RevisionKindInput"];
      reason: string;
    };
    RevisionView: {
      author_id: string;
      base_event_version?: number;
      before_entries: {
        [key: string]: string;
      };
      confirmed_at?: string | null;
      confirmed_by?: string | null;
      entries: {
        [key: string]: string;
      };
      event_id: string;
      id: string;
      kind: components["schemas"]["RevisionKindInput"];
      reason: string;
      recorded_at: string;
      store_id: string;
    };
    RevokeTerminalCertificateRequest: {
      reason?: string | null;
    };
    SetAccountJobTitleRequest: {
      job_title_id?: string | null;
    };
    SetClosedViewOptionRequest: {
      enabled: boolean;
    };
    SetCorporationRoleRequest: {
      role: components["schemas"]["CorporationRoleLiteral"];
    };
    SettingsInput: {
      checklists: {
        [key: string]: Array<string>;
      };
      footer_display?: Array<components["schemas"]["FooterItemView"]> | null;
      masters?: components["schemas"]["StoreMastersView"] | null;
      nsips_change_policy: components["schemas"]["NsipsPolicy"] | null;
      version: string | null;
    };
    SettingsRequest: {
      checklists: {
        [key: string]: Array<string>;
      };
      footer_display?: Array<components["schemas"]["FooterItemRequest"]> | null;
      masters?: components["schemas"]["StoreMastersRequest"] | null;
      nsips_change_policy: components["schemas"]["NsipsPolicy"] | null;
      version: string | null;
    };
    SettingsView: {
      event_types: Array<components["schemas"]["EventTypeView"]>;
      inherited: components["schemas"]["SettingsInput"] | null;
      local: components["schemas"]["SettingsInput"];
    };
    StaffAppointmentHistoryView: {
      id: string;
      recorded_at: string;
      recorded_by: string | null;
      store_id: string;
      store_name: string | null;
      valid_from: string;
      valid_to: string | null;
    };
    StaffAppointmentInput: {
      declaration: "unreported" | "declared" | "confirmed" | null;
      grant_store_admin?: boolean;
      store_id: string;
      tenure_from: string;
      tenure_to: string | null;
      valid_from: string;
      valid_to: string | null;
      weekly_hours: string;
    };
    StaffAppointmentRequest: {
      declaration?: "unreported" | "declared" | "confirmed" | null;
      grant_store_admin?: boolean;
      store_id: string;
      tenure_from: string;
      tenure_to?: string | null;
      valid_from: string;
      valid_to?: string | null;
      weekly_hours: number | string;
    };
    StaffAppointmentView: {
      data: components["schemas"]["StaffAppointmentInput"];
      id: string;
      recorded_at: string;
      recorded_by: string | null;
      requirement_warning_messages?: Array<string>;
      requirement_warnings?: Array<components["schemas"]["ManagingPharmacistRequirementWarning"]>;
      store_admin_granted?: boolean;
    };
    StaffAssignmentRequest: {
      category: "regular" | "support" | "intern" | "other";
      kind: "assignment";
      store_id: string;
      valid_from: string;
      valid_to?: string | null;
    };
    StaffContractRequest: {
      category: string;
      kind: "contract";
      valid_from: string;
      valid_to?: string | null;
    };
    StaffFteContribution: {
      net_work_seconds: string;
      qualification_kinds: Array<string>;
      recorded_at: string;
      staff_id: string;
      staff_name: string;
      work_id: string;
    };
    StaffFteInput: {
      decimal_places: number;
      denominator_hours: string;
      period: components["schemas"]["WorkSpanData"];
      purpose: string;
      qualification_kinds?: Array<string>;
      recorded_as_of?: string | null;
      rounding: "down" | "half_up" | "up";
      rule_version: string;
    };
    StaffFteRequest: {
      decimal_places: number;
      denominator_hours: number | string;
      period: components["schemas"]["WorkSpanRequest"];
      purpose: string;
      qualification_kinds?: Array<string>;
      recorded_as_of?: string | null;
      rounding: "down" | "half_up" | "up";
      rule_version: string;
    };
    StaffFteResult: {
      contributions: Array<components["schemas"]["StaffFteContribution"]>;
      full_time_equivalents: string;
      input: components["schemas"]["StaffFteInput"];
      net_work_seconds: string;
      store_id: string;
    };
    StaffInitialPermissionRequest: {
      conditions?: {
        [key: string]: boolean | string;
      } | null;
      operation: "medication_history_read" | "medication_history_write" | "medication_history_confirm" | "store_settings_manage" | "personal_settings_manage";
      store_id?: string | null;
      target_scope: "corporation" | "store" | "self";
      valid_from?: string | null;
      valid_to?: string | null;
    };
    StaffLeaveRequest: {
      category: "maternity" | "childcare" | "caregiving";
      end_date?: string | null;
      start_date: string;
      store_id: string;
    };
    StaffLeaveView: {
      category: "maternity" | "childcare" | "caregiving";
      end_date: string | null;
      id: string;
      recorded_at: string;
      recorded_by: string | null;
      return_date: string | null;
      return_store_id: string | null;
      staff_id: string;
      start_date: string;
      store_id: string;
    };
    StaffProfileRequest: {
      contact?: string | null;
      family_name: string;
      given_name: string;
      valid_until?: string | null;
    };
    StaffRegistrationRequest: {
      admin_role?: components["schemas"]["AdminRoleSelection"];
      contact?: string | null;
      email?: string | null;
      family_name: string;
      given_name: string;
      initial_permissions?: Array<components["schemas"]["StaffInitialPermissionRequest"]>;
      job_title_id?: string | null;
      login_id: string;
      managed_store_ids?: Array<string>;
      password: string;
      valid_until?: string | null;
    };
    StaffRelationEndRequest: {
      end_date: string;
    };
    StaffRelationHistoryView: {
      cancelled: boolean;
      category: string;
      effective_valid_to: string | null;
      id: string;
      recorded_at: string;
      recorded_by: string | null;
      revision_count: number;
      store_id: string | null;
      store_name: string | null;
      valid_from: string;
      valid_to: string | null;
    };
    StaffRelationView: {
      cancelled?: boolean;
      category: string;
      id: string;
      recorded_at: string;
      recorded_by: string | null;
      store_id: string | null;
      valid_from: string;
      valid_to: string | null;
    };
    StaffView: {
      active: boolean;
      contact: string | null;
      family_name: string;
      given_name: string;
      id: string;
      user_id: string;
      valid_until?: string | null;
    };
    StatutoryPostAssignmentView: {
      active: boolean;
      appointed_at: string;
      appointed_by: string;
      ended_at: string | null;
      ended_by: string | null;
      family_name: string | null;
      given_name: string | null;
      id: string;
      post_type: components["schemas"]["StatutoryPostTypeLiteral"];
      scope_type: components["schemas"]["StatutoryPostScopeLiteral"];
      staff_id: string;
      store_id: string | null;
      user_id: string;
      valid_from: string;
      valid_to: string | null;
    };
    StatutoryPostScopeLiteral: "corporation" | "store";
    StatutoryPostTypeLiteral: "security_officer";
    StoreAccessModeLiteral: "full" | "read_only" | "denied";
    StoreBasicOperationsRequest: {
      contact?: components["schemas"]["StoreContactData-Input"] | null;
      evidence?: string | null;
      schedule?: components["schemas"]["StoreScheduleRequestData"] | null;
      valid_from?: string | null;
    };
    StoreBrandAssignmentResponse: {
      brand_name: string;
      catalog_brand_id?: string | null;
      evidence?: string | null;
      id: string;
      recorded_at: string;
      recorded_by?: string | null;
      store_id: string;
      valid_from: string;
      valid_to?: string | null;
    };
    StoreBrandCreateRequest: {
      brand_id?: string | null;
      brand_name?: string | null;
      evidence?: string | null;
      valid_from?: string | null;
      valid_to?: string | null;
    };
    StoreBrandEndRequest: {
      evidence?: string | null;
      valid_to: string;
    };
    StoreBrandSwitchRequest: {
      brand_id?: string | null;
      brand_name?: string | null;
      effective_date?: string | null;
      evidence?: string | null;
    };
    StoreBusinessStatusChangeRequest: {
      business_status: "preparing" | "preparation_cancelled" | "open" | "suspended" | "closed";
      effective_date?: string | null;
      evidence?: string | null;
    };
    StoreBusinessStatusLiteral: "preparing" | "preparation_cancelled" | "open" | "suspended" | "closed";
    StoreClosedViewOptionView: {
      access_mode: components["schemas"]["StoreAccessModeLiteral"];
      business_status: components["schemas"]["StoreBusinessStatusLiteral"];
      closed_store_view_enabled: boolean;
      store_id: string;
      updated_at: string | null;
      updated_by: string | null;
    };
    "StoreContactData-Input": {
      email?: string | null;
      fax?: string | null;
      phone?: string | null;
    };
    "StoreContactData-Output": {
      email?: string | null;
      fax?: string | null;
      phone?: string | null;
    };
    StoreCorporationPeriodResponse: {
      corporation_id: string;
      evidence?: string | null;
      recorded_at: string;
      recorded_by?: string | null;
      store_id: string;
      valid_from: string;
      valid_to: string | null;
    };
    StoreCorporationTransferRequest: {
      corporation_id: string;
      effective_date?: string | null;
      evidence?: string | null;
    };
    StoreCreateRequest: {
      brand_id: string;
      business_status?: "preparing" | "preparation_cancelled" | "open" | "suspended" | "closed";
      corporation_id: string;
      effective_from?: string | null;
      evidence?: string | null;
      name: string;
      system_input_status?: "enabled" | "read_only";
    };
    StoreDayHoursResponse: {
      exception_kind: components["schemas"]["DayExceptionKindValue"] | null;
      on: string;
      opening_intervals: Array<components["schemas"]["OpeningIntervalData-Output"]>;
      regular_intervals: Array<components["schemas"]["OpeningIntervalData-Output"]>;
      rotation_intervals: Array<components["schemas"]["OpeningIntervalData-Output"]>;
      status: components["schemas"]["OpeningStatusValue"] | null;
    };
    StoreDayHoursView: {
      exception_kind: components["schemas"]["DayExceptionKindValue"] | null;
      on: string;
      opening_intervals: Array<components["schemas"]["OpeningIntervalData-Output"]>;
      regular_intervals: Array<components["schemas"]["OpeningIntervalData-Output"]>;
      rotation_intervals: Array<components["schemas"]["OpeningIntervalData-Output"]>;
      status: components["schemas"]["OpeningStatusValue"] | null;
    };
    StoreHistoryResponse: {
      evidence?: string | null;
      kind: string;
      recorded_at: string;
      recorded_by?: string | null;
      store: components["schemas"]["StoreResponse"];
      valid_from: string;
      valid_to: string | null;
    };
    StoreItem: {
      brand_name?: string | null;
      business_status: string;
      corporation_id: string;
      created_at: string;
      id: string;
      name: string;
      pharmacy_name?: string;
      system_input_status: string;
      updated_at: string;
      valid_from?: string | null;
      valid_to?: string | null;
    };
    StoreListResponse: {
      items: Array<components["schemas"]["StoreResponse"]>;
      total: number;
    };
    StoreLocationCreateRequest: {
      address: string;
      evidence?: string | null;
      has_privacy_counter?: boolean;
      is_independent_from_medical_institution?: boolean;
      is_smoke_free_premises?: boolean;
      latitude?: number | null;
      longitude?: number | null;
      section?: string | null;
      valid_from?: string | null;
      valid_to?: string | null;
    };
    StoreLocationItem: {
      address: string;
      evidence: string | null;
      has_privacy_counter: boolean;
      id: string;
      is_independent_from_medical_institution: boolean;
      is_smoke_free_premises: boolean;
      latitude: number | null;
      longitude: number | null;
      recorded_at: string;
      recorded_by?: string | null;
      section: string | null;
      store_id: string;
      valid_from: string;
      valid_to: string | null;
    };
    StoreLocationRelocateRequest: {
      address: string;
      effective_date?: string | null;
      evidence?: string | null;
      has_privacy_counter?: boolean;
      is_independent_from_medical_institution?: boolean;
      is_smoke_free_premises?: boolean;
      latitude?: number | null;
      longitude?: number | null;
      section?: string | null;
    };
    StoreLocationResponse: {
      address: string;
      evidence?: string | null;
      has_privacy_counter: boolean;
      id: string;
      is_independent_from_medical_institution: boolean;
      is_smoke_free_premises: boolean;
      latitude?: number | null;
      longitude?: number | null;
      recorded_at: string;
      recorded_by?: string | null;
      section?: string | null;
      store_id: string;
      valid_from: string;
      valid_to?: string | null;
    };
    StoreLocationUpdateRequest: {
      address?: string | null;
      evidence?: string | null;
      has_privacy_counter?: boolean | null;
      is_independent_from_medical_institution?: boolean | null;
      is_smoke_free_premises?: boolean | null;
      latitude?: number | null;
      longitude?: number | null;
      section?: string | null;
    };
    StoreManagingPharmacistHistoryView: {
      id: string;
      name: string;
      recorded_at: string;
      staff_id: string;
      valid_from: string;
      valid_to: string | null;
    };
    StoreManagingPharmacistRequest: {
      staff_id: string;
      tenure_from: string;
      valid_from: string;
      valid_to?: string | null;
      weekly_hours: number | string;
    };
    StoreManagingPharmacistView: {
      candidates: Array<components["schemas"]["ManagingPharmacistCandidateView"]>;
      history: Array<components["schemas"]["StoreManagingPharmacistHistoryView"]>;
    };
    StoreMasterApplicationResponse: {
      applied_at?: string | null;
      corporation_id: string;
      failure_reason?: string | null;
      id: string;
      recorded_at?: string | null;
      recorded_by?: string | null;
      rollout_id: string;
      status: string;
      store_id: string;
    };
    StoreMastersRequest: {
      current_entry_fields?: Array<string>;
      lab_items?: Array<components["schemas"]["LabItemRequest"]>;
      questionnaire_items?: Array<string>;
    };
    StoreMastersView: {
      current_entry_fields: Array<string>;
      lab_items: Array<components["schemas"]["LabItemView"]>;
      questionnaire_items: Array<string>;
    };
    StoreOperationalSnapshot: {
      as_of: string;
      brand_name?: string | null;
      confirmed_facility_standards?: Array<string>;
      facility_licenses: Array<components["schemas"]["FacilityLicenseItem"]>;
      insurance_designation: components["schemas"]["InsuranceDesignationItem"] | null;
      location: components["schemas"]["StoreLocationItem"] | null;
      managing_pharmacist_name?: string | null;
      managing_pharmacist_staff_id?: string | null;
      narcotics_retail_license: components["schemas"]["NarcoticsRetailLicenseCheck"];
      opening_hours: components["schemas"]["StoreDayHoursView"] | null;
      pharmacy_name?: string;
      recorded_as_of: string | null;
      store: components["schemas"]["StoreItem"];
    };
    StoreOperationRequest_StoreContactData_: {
      data: components["schemas"]["StoreContactData-Input"];
      evidence?: string | null;
      valid_from?: string | null;
    };
    StoreOperationRequest_StorePostingsRequestData_: {
      data: components["schemas"]["StorePostingsRequestData"];
      evidence?: string | null;
      valid_from?: string | null;
    };
    StoreOperationRequest_StoreScheduleRequestData_: {
      data: components["schemas"]["StoreScheduleRequestData"];
      evidence?: string | null;
      valid_from?: string | null;
    };
    StoreOperationRevisionInfo: {
      evidence: string | null;
      recorded_at: string;
      recorded_by: string | null;
      valid_from: string;
    };
    StoreOperationRevisionResponse: {
      evidence: string | null;
      recorded_at: string;
      recorded_by: string | null;
      valid_from: string;
    };
    StoreOperationsResponse: {
      as_of: string;
      contact: components["schemas"]["StoreOperationView_StoreContactData_"] | null;
      postings: components["schemas"]["StoreOperationView_StorePostingsData_"] | null;
      schedule: components["schemas"]["StoreOperationView_StoreScheduleData_"] | null;
    };
    StoreOperationView_StoreContactData_: {
      data: components["schemas"]["StoreContactData-Output"];
      revision: components["schemas"]["StoreOperationRevisionInfo"];
    };
    StoreOperationView_StorePostingsData_: {
      data: components["schemas"]["StorePostingsData"];
      revision: components["schemas"]["StoreOperationRevisionInfo"];
    };
    StoreOperationView_StoreScheduleData_: {
      data: components["schemas"]["StoreScheduleData"];
      revision: components["schemas"]["StoreOperationRevisionInfo"];
    };
    StorePostingsData: {
      confirmations: Array<components["schemas"]["PostingConfirmationData"]>;
    };
    StorePostingsRequestData: {
      confirmations: Array<components["schemas"]["PostingConfirmationRequest"]>;
    };
    StoreRenameRequest: {
      effective_date?: string | null;
      evidence?: string | null;
      name: string;
    };
    StoreResponse: {
      brand_name?: string | null;
      business_status: "preparing" | "preparation_cancelled" | "open" | "suspended" | "closed";
      corporation_id: string;
      created_at: string;
      id: string;
      name: string;
      pharmacy_name?: string;
      system_input_status: "enabled" | "read_only";
      updated_at: string;
      valid_from?: string | null;
      valid_to?: string | null;
    };
    StoreScheduleData: {
      exceptions?: Array<components["schemas"]["OpeningDayExceptionData-Output"]>;
      rotations?: Array<components["schemas"]["HolidayRotationData-Output"]>;
      weekly: Array<components["schemas"]["WeeklyOpeningHoursData"]>;
    };
    StoreScheduleRequestData: {
      exceptions?: Array<components["schemas"]["OpeningDayExceptionData-Input"]>;
      rotations?: Array<components["schemas"]["HolidayRotationData-Input"]>;
      weekly: Array<components["schemas"]["WeeklyOpeningHoursRequest"]>;
    };
    StoreSettingsRequest: {
      business_status?: "preparing" | "preparation_cancelled" | "open" | "suspended" | "closed" | null;
      evidence?: string | null;
      name?: string | null;
      system_input_status?: "enabled" | "read_only" | null;
    };
    StoreSystemInputStatusChangeRequest: {
      effective_date?: string | null;
      evidence?: string | null;
      system_input_status: "enabled" | "read_only";
    };
    SubmitNotificationRequest: {
      assessment_id?: string | null;
      evidence_refs?: Array<string> | null;
    };
    SubmitPeriodicReportRequest: {
      submission_copy_refs?: Array<string> | null;
    };
    SubmitPharmacistNoticeRequest: {
      submission_copy_refs?: Array<string> | null;
    };
    SuccessionApproveRequest: {
      evidence?: string | null;
    };
    SuccessionCopyRequest: {
      source_store_id: string;
      target_store_id: string;
    };
    SuccessionExecuteRequest: {
      evidence?: string | null;
      idempotency_key: string;
    };
    SuccessionInitiateRequest: {
      consent_policy: "patient_consent" | "joint_use";
      evidence?: string | null;
      kind: "business_transfer" | "absorption_merger" | "incorporation";
      migration_date: string;
      record_types: Array<string>;
      source_corporation_id: string;
      store_id_continuity: "continue_existing" | "issue_new";
      store_ids: Array<string>;
      target_corporation_id: string;
    };
    SuccessionListResponse: {
      items: Array<components["schemas"]["SuccessionResponse"]>;
      total: number;
    };
    SuccessionResponse: {
      approved_at?: string | null;
      approved_by?: string | null;
      consent_policy: string;
      copied_store_ids?: Array<string>;
      evidence?: string | null;
      executed_at?: string | null;
      id: string;
      id_mapping?: Array<Array<string>>;
      idempotency_key?: string | null;
      kind: string;
      migration_date: string;
      pending_store_ids?: Array<string>;
      record_types: Array<string>;
      recorded_by?: string | null;
      source_corporation_id: string;
      status: string;
      store_id_continuity: string;
      store_ids: Array<string>;
      target_corporation_id: string;
    };
    SuccessionRetroactiveCheckResponse: {
      allowed: boolean;
    };
    SuspiciousAccessItemView: {
      actor_display_name: string | null;
      actor_user_id: string;
      anomaly_type: components["schemas"]["AuditAnomalyTypeLiteral"];
      detail: string;
      occurred_at: string;
      on_behalf_of_display_name: string | null;
      on_behalf_of_user_id: string | null;
      resource_id: string | null;
      severity: "high" | "medium";
      store_id: string | null;
      store_name: string | null;
    };
    SuspiciousAccessReportView: {
      can_record_review: boolean;
      items: Array<components["schemas"]["SuspiciousAccessItemView"]>;
      reviews: Array<components["schemas"]["AuditReviewRecordView"]>;
      summary: components["schemas"]["SuspiciousAccessSummaryView"];
    };
    SuspiciousAccessSummaryView: {
      bulk_patient_read_count: number;
      inactive_account_count: number;
      off_hours_count: number;
      repeated_denied_count: number;
      total_count: number;
      unconfirmed_proxy_draft_count: number;
    };
    SwitchStoreBrand: {
      data: components["schemas"]["StoreBrandSwitchRequest"];
      kind: "brand_switch";
    };
    SyncAccountPermissionsRequest: {
      permissions?: Array<components["schemas"]["DirectPermissionRequest"]>;
      scope_store_id?: string | null;
    };
    TenantAccountAccessView: {
      active: boolean;
      admin_tier: components["schemas"]["AdminTierLiteral"];
      affiliated_stores?: Array<components["schemas"]["AffiliatedStoreSummary"]>;
      email?: string | null;
      family_name: string | null;
      given_name: string | null;
      is_corporation_admin: boolean;
      is_corporation_viewer?: boolean;
      job_title_id: string | null;
      job_title_name: string | null;
      login_id: string | null;
      managed_store_ids: Array<string>;
      managed_stores: Array<components["schemas"]["ManagedStoreSummary"]>;
      permissions: Array<components["schemas"]["DirectPermissionView"]>;
      staff_id: string | null;
      user_id: string;
      valid_until?: string | null;
    };
    TenantCorporateRelationListResponse: {
      items: Array<components["schemas"]["TenantCorporateRelationResponse"]>;
      total: number;
    };
    TenantCorporateRelationResponse: {
      evidence: string;
      id: string;
      recorded_at: string;
      relation_type: "parent_child" | "affiliate" | "fc_vc";
      source_corporation_id: string;
      source_corporation_name: string;
      target_corporation_id: string;
      target_corporation_name: string;
      valid_from: string;
      valid_to: string | null;
    };
    TenantOperationLiteral: "medication_history_read" | "medication_history_write" | "medication_history_confirm" | "store_settings_manage" | "personal_settings_manage";
    TenantStoreDetailView: {
      access_mode: components["schemas"]["AccessibleStoreAccessModeLiteral"];
      brand_name?: string | null;
      business_status: components["schemas"]["StoreBusinessStatusLiteral"];
      can_edit: boolean;
      closed_store_view_enabled: boolean;
      id: string;
      is_corporation_admin: boolean;
      is_corporation_viewer?: boolean;
      is_store_admin: boolean;
      name: string;
      permissions: Array<components["schemas"]["TenantOperationLiteral"]>;
      pharmacy_name?: string;
    };
    TenantStoresLandingView: {
      admin_tier: components["schemas"]["AdminTierLiteral"];
      empty_state_kind: components["schemas"]["LandingEmptyStateKind"];
      is_corporation_admin: boolean;
      is_corporation_viewer?: boolean;
      recommended_route: string;
      stores: Array<components["schemas"]["AccessibleStoreView"]>;
    };
    TenureBasisView: {
      basis: string;
      carried_over: boolean;
      combined_days: number;
      post_return_days: number;
      pre_leave_days: number;
      store_id: string;
    };
    TerminalCertificateListResponse: {
      items: Array<components["schemas"]["TerminalCertificateResponse"]>;
      total: number;
    };
    TerminalCertificateResponse: {
      fingerprint: string;
      id: string;
      issued_at: string;
      issued_by?: string | null;
      issuer?: string | null;
      notes?: string | null;
      replaced_by_certificate_id?: string | null;
      revocation_reason?: string | null;
      revoked_at?: string | null;
      revoked_by?: string | null;
      serial: string;
      status: "active" | "revoked";
      subject?: string | null;
      tenant_id: string;
      terminal_label: string;
      valid_from: string;
      valid_to: string;
    };
    TextSearchItemView: {
      event_id: string;
      event_type_id: string;
      event_type_name: string;
      excerpt: string;
      matched_item: string;
      patient: components["schemas"]["PatientIdentityView"];
      patient_id: string;
      record_status: "draft" | "confirmed" | "reopen_pending";
      recorded_at: string;
      recorded_date: string;
      store_id: string;
      store_name: string;
    };
    TextSearchRequest: {
      author_id?: string | null;
      end_date?: string | null;
      event_type_id?: string | null;
      page?: number;
      page_size?: number;
      query: string;
      scope_store_id?: string | null;
      start_date?: string | null;
    };
    TextSearchResultView: {
      has_next: boolean;
      items: Array<components["schemas"]["TextSearchItemView"]>;
      page: number;
      page_size: number;
      total_count: number;
    };
    UpdateJobTitleRequest: {
      default_operations?: Array<components["schemas"]["JobTitleDefaultOperationLiteral"]>;
      name: string;
    };
    UpdatePharmacyRecognitionRequest: {
      authority: string;
      evidence?: string | null;
      status: string;
      valid_from: string;
      valid_to?: string | null;
    };
    UpdatePublicProgramDesignationRequest: {
      authority: string;
      confirmed: boolean;
      evidence?: string | null;
      number: string;
      valid_from: string;
      valid_to?: string | null;
    };
    UpdateVendorUserRequest: {
      roles?: Array<"vendor_admin" | "vendor_member"> | null;
      valid_until?: string | null;
    };
    ValidationError: {
      ctx?: Record<string, unknown>;
      input?: unknown;
      loc: Array<string | number>;
      msg: string;
      type: string;
    };
    ValidationErrorDetail: {
      loc: Array<string | number>;
      msg: string;
      type: string;
    };
    VendorIssueTerminalCertificateRequest: {
      fingerprint: string;
      issuer?: string | null;
      notes?: string | null;
      serial: string;
      subject?: string | null;
      tenant_id: string;
      terminal_label: string;
      valid_from?: string | null;
      valid_to: string;
    };
    VendorStaffRegistrationRequest: {
      contact?: string | null;
      email?: string | null;
      family_name: string;
      given_name: string;
      login_id: string;
      password: string;
      valid_until?: string | null;
    };
    VendorTenantUserSummary: {
      active: boolean;
      corporation_id: string;
      corporation_key: string;
      corporation_name: string;
      email: string | null;
      family_name: string;
      given_name: string;
      login_id: string | null;
      staff_id: string;
      store_ids: Array<string>;
      user_id: string;
      valid_until: string | null;
    };
    VerifyProfessionalDevelopmentRequest: {
      verification_note?: string | null;
      verification_status: "verified" | "rejected";
    };
    WeeklyOpeningHoursData: {
      intervals: Array<components["schemas"]["OpeningIntervalData-Output"]>;
      weekday: number;
    };
    WeeklyOpeningHoursRequest: {
      intervals: Array<components["schemas"]["OpeningIntervalData-Input"]>;
      weekday: number;
    };
    WorkRecordInput: {
      breaks: Array<components["schemas"]["WorkSpanData"]>;
      confirmed: boolean;
      kind: "planned" | "actual";
      span: components["schemas"]["WorkSpanData"];
      store_id: string;
    };
    WorkRecordRequest: {
      breaks?: Array<components["schemas"]["WorkSpanRequest"]>;
      confirmed?: boolean;
      kind: "planned" | "actual";
      span: components["schemas"]["WorkSpanRequest"];
      store_id: string;
    };
    WorkRecordView: {
      correction_reason: string | null;
      data: components["schemas"]["WorkRecordInput"];
      id: string;
      recorded_at: string;
      recorded_by: string | null;
    };
    WorkSpanData: {
      end: string;
      start: string;
    };
    WorkSpanRequest: {
      end: string;
      start: string;
    };
  };
}
