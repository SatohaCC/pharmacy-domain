"""FastAPI のリクエスト単位 DI プロバイダー。"""

from collections.abc import Callable
from typing import Annotated, cast
from urllib.parse import urlsplit

from fastapi import Depends, Request

from app.application.auth.contracts import (
    AffiliationTypeLiteral,
    AuthCommandPort,
    AuthPrincipal,
    AuthTokenVerifierPort,
    AuthUserQueryPort,
    RoleNameLiteral,
    TerminalCertificateCommandPort,
    TerminalCertificateQueryPort,
    VendorUserCommandPort,
)
from app.application.corporate.contracts import (
    CorporateRelationCommandPort,
    CorporateRelationQueryPort,
    CorporationCommandPort,
    CorporationQueryPort,
    DataSuccessionCommandPort,
    DataSuccessionQueryPort,
    ReimbursementMasterRolloutCommandPort,
    ReimbursementMasterRolloutQueryPort,
    RetentionExportCommandPort,
    RetentionExportQueryPort,
)
from app.application.facility_compliance.contracts import (
    FacilityStandardCommandPort,
    FacilityStandardQueryPort,
    GroupAssessmentCommandPort,
    GroupAssessmentQueryPort,
    PeriodicReportCommandPort,
    PeriodicReportQueryPort,
)
from app.application.foundation.errors import (
    ApplicationAuthenticationError,
    ApplicationAuthorizationError,
)
from app.application.staff.contracts import (
    PharmacistNoticeCommandPort,
    PharmacistNoticeQueryPort,
)
from app.application.store.contracts import (
    FacilityLicensePort,
    InsuranceDesignationPort,
    PharmacyRecognitionCommandPort,
    PharmacyRecognitionQueryPort,
    PublicProgramDesignationCommandPort,
    PublicProgramDesignationQueryPort,
    StoreBrandCommandPort,
    StoreBrandQueryPort,
    StoreCommandPort,
    StoreLocationCommandPort,
    StoreLocationQueryPort,
    StoreOperationCommandPort,
    StoreOperationQueryPort,
    StoreQueryPort,
)

AUTH_ACCESS_COOKIE_NAME = "auth_access_token"
AUTH_REFRESH_COOKIE_NAME = "auth_refresh_token"
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def get_service_name(request: Request) -> str:
    """起動時に設定されたサービス名を取得する。"""
    return str(request.app.state.service_name)


def get_corporation_commands(request: Request) -> CorporationCommandPort:
    """Composition Root が配線した法人更新系（Command）ポートを取得する。"""
    commands = getattr(request.app.state, "corporation_commands", None)
    if commands is None:
        raise RuntimeError("CorporationCommandService が初期化されていません。")
    return cast(CorporationCommandPort, commands)


def get_corporation_queries(request: Request) -> CorporationQueryPort:
    """Composition Root が配線した法人参照系（Query）ポートを取得する。"""
    queries = getattr(request.app.state, "corporation_queries", None)
    if queries is None:
        raise RuntimeError("CorporationQueryService が初期化されていません。")
    return cast(CorporationQueryPort, queries)


def get_corporate_relation_commands(request: Request) -> CorporateRelationCommandPort:
    """配線済みの法人間関係の更新ポートを取得する。"""
    commands = getattr(request.app.state, "corporate_relation_commands", None)
    if commands is None:
        raise RuntimeError("CorporateRelationCommandService が初期化されていません。")
    return cast(CorporateRelationCommandPort, commands)


def get_corporate_relation_queries(request: Request) -> CorporateRelationQueryPort:
    """配線済みの法人間関係の参照ポートを取得する。"""
    queries = getattr(request.app.state, "corporate_relation_queries", None)
    if queries is None:
        raise RuntimeError("CorporateRelationQueryService が初期化されていません。")
    return cast(CorporateRelationQueryPort, queries)


def get_group_assessment_commands(request: Request) -> GroupAssessmentCommandPort:
    """配線済みの同一グループ判定の更新ポートを取得する。"""
    commands = getattr(request.app.state, "group_assessment_service", None)
    if commands is None:
        raise RuntimeError("GroupAssessmentService が初期化されていません。")
    return cast(GroupAssessmentCommandPort, commands)


def get_group_assessment_queries(request: Request) -> GroupAssessmentQueryPort:
    """配線済みの同一グループ判定の参照ポートを取得する。"""
    queries = getattr(request.app.state, "group_assessment_service", None)
    if queries is None:
        raise RuntimeError("GroupAssessmentService が初期化されていません。")
    return cast(GroupAssessmentQueryPort, queries)


def get_data_succession_commands(request: Request) -> DataSuccessionCommandPort:
    """配線済みのデータ承継の更新ポートを取得する。"""
    commands = getattr(request.app.state, "data_succession_service", None)
    if commands is None:
        raise RuntimeError("DataSuccessionService が初期化されていません。")
    return cast(DataSuccessionCommandPort, commands)


def get_data_succession_queries(request: Request) -> DataSuccessionQueryPort:
    """配線済みのデータ承継の参照ポートを取得する。"""
    queries = getattr(request.app.state, "data_succession_service", None)
    if queries is None:
        raise RuntimeError("DataSuccessionService が初期化されていません。")
    return cast(DataSuccessionQueryPort, queries)


def get_reimbursement_master_rollout_commands(
    request: Request,
) -> ReimbursementMasterRolloutCommandPort:
    """配線済みの算定用マスタ配信の更新ポートを取得する。"""
    commands = getattr(request.app.state, "reimbursement_master_rollout_service", None)
    if commands is None:
        raise RuntimeError("ReimbursementMasterRolloutService が初期化されていません。")
    return cast(ReimbursementMasterRolloutCommandPort, commands)


def get_reimbursement_master_rollout_queries(
    request: Request,
) -> ReimbursementMasterRolloutQueryPort:
    """配線済みの算定用マスタ配信の参照ポートを取得する。"""
    queries = getattr(request.app.state, "reimbursement_master_rollout_service", None)
    if queries is None:
        raise RuntimeError("ReimbursementMasterRolloutService が初期化されていません。")
    return cast(ReimbursementMasterRolloutQueryPort, queries)


def get_retention_export_commands(request: Request) -> RetentionExportCommandPort:
    """配線済みの法定保存出力の更新ポートを取得する。"""
    commands = getattr(request.app.state, "retention_export_service", None)
    if commands is None:
        raise RuntimeError("RetentionExportService が初期化されていません。")
    return cast(RetentionExportCommandPort, commands)


def get_retention_export_queries(request: Request) -> RetentionExportQueryPort:
    """配線済みの法定保存出力の参照ポートを取得する。"""
    queries = getattr(request.app.state, "retention_export_service", None)
    if queries is None:
        raise RuntimeError("RetentionExportService が初期化されていません。")
    return cast(RetentionExportQueryPort, queries)


def get_facility_standard_commands(request: Request) -> FacilityStandardCommandPort:
    """配線済みの施設基準の更新ポートを取得する。"""
    commands = getattr(request.app.state, "facility_standard_service", None)
    if commands is None:
        raise RuntimeError("FacilityStandardService が初期化されていません。")
    return cast(FacilityStandardCommandPort, commands)


def get_facility_standard_queries(request: Request) -> FacilityStandardQueryPort:
    """配線済みの施設基準の参照ポートを取得する。"""
    queries = getattr(request.app.state, "facility_standard_service", None)
    if queries is None:
        raise RuntimeError("FacilityStandardService が初期化されていません。")
    return cast(FacilityStandardQueryPort, queries)


def get_periodic_report_commands(request: Request) -> PeriodicReportCommandPort:
    """配線済みの定期行政報告の更新ポートを取得する。"""
    commands = getattr(request.app.state, "periodic_report_service", None)
    if commands is None:
        raise RuntimeError("PeriodicReportService が初期化されていません。")
    return cast(PeriodicReportCommandPort, commands)


def get_periodic_report_queries(request: Request) -> PeriodicReportQueryPort:
    """配線済みの定期行政報告の参照ポートを取得する。"""
    queries = getattr(request.app.state, "periodic_report_service", None)
    if queries is None:
        raise RuntimeError("PeriodicReportService が初期化されていません。")
    return cast(PeriodicReportQueryPort, queries)


def get_public_program_designation_commands(
    request: Request,
) -> PublicProgramDesignationCommandPort:
    """配線済みの公費指定の更新ポートを取得する。"""
    commands = getattr(request.app.state, "public_program_designation_service", None)
    if commands is None:
        raise RuntimeError("PublicProgramDesignationService が初期化されていません。")
    return cast(PublicProgramDesignationCommandPort, commands)


def get_public_program_designation_queries(
    request: Request,
) -> PublicProgramDesignationQueryPort:
    """配線済みの公費指定の参照ポートを取得する。"""
    queries = getattr(request.app.state, "public_program_designation_service", None)
    if queries is None:
        raise RuntimeError("PublicProgramDesignationService が初期化されていません。")
    return cast(PublicProgramDesignationQueryPort, queries)


def get_pharmacy_recognition_commands(
    request: Request,
) -> PharmacyRecognitionCommandPort:
    """配線済みの薬局認定の更新ポートを取得する。"""
    commands = getattr(request.app.state, "pharmacy_recognition_service", None)
    if commands is None:
        raise RuntimeError("PharmacyRecognitionService が初期化されていません。")
    return cast(PharmacyRecognitionCommandPort, commands)


def get_pharmacy_recognition_queries(
    request: Request,
) -> PharmacyRecognitionQueryPort:
    """配線済みの薬局認定の参照ポートを取得する。"""
    queries = getattr(request.app.state, "pharmacy_recognition_service", None)
    if queries is None:
        raise RuntimeError("PharmacyRecognitionService が初期化されていません。")
    return cast(PharmacyRecognitionQueryPort, queries)


def get_pharmacist_notice_commands(request: Request) -> PharmacistNoticeCommandPort:
    """配線済みの薬剤師異動届出の更新ポートを取得する。"""
    commands = getattr(request.app.state, "pharmacist_notice_service", None)
    if commands is None:
        raise RuntimeError("PharmacistNoticeService が初期化されていません。")
    return cast(PharmacistNoticeCommandPort, commands)


def get_pharmacist_notice_queries(request: Request) -> PharmacistNoticeQueryPort:
    """配線済みの薬剤師異動届出の参照ポートを取得する。"""
    queries = getattr(request.app.state, "pharmacist_notice_service", None)
    if queries is None:
        raise RuntimeError("PharmacistNoticeService が初期化されていません。")
    return cast(PharmacistNoticeQueryPort, queries)


def get_store_commands(request: Request) -> StoreCommandPort:
    """配線済みの店舗更新ポートを取得する。"""
    commands = getattr(request.app.state, "store_commands", None)
    if commands is None:
        raise RuntimeError("StoreCommandService が初期化されていません。")
    return cast(StoreCommandPort, commands)


def get_store_queries(request: Request) -> StoreQueryPort:
    """配線済みの店舗参照ポートを取得する。"""
    queries = getattr(request.app.state, "store_queries", None)
    if queries is None:
        raise RuntimeError("StoreQueryService が初期化されていません。")
    return cast(StoreQueryPort, queries)


def get_store_location_commands(request: Request) -> StoreLocationCommandPort:
    """配線済みの物理拠点更新ポートを取得する。"""
    commands = getattr(request.app.state, "store_location_commands", None)
    if commands is None:
        raise RuntimeError("StoreLocationCommandService が初期化されていません。")
    return cast(StoreLocationCommandPort, commands)


def get_store_location_queries(request: Request) -> StoreLocationQueryPort:
    """配線済みの物理拠点参照ポートを取得する。"""
    queries = getattr(request.app.state, "store_location_queries", None)
    if queries is None:
        raise RuntimeError("StoreLocationQueryService が初期化されていません。")
    return cast(StoreLocationQueryPort, queries)


def get_store_brand_commands(request: Request) -> StoreBrandCommandPort:
    """配線済みの店舗屋号更新ポートを取得する。"""
    commands = getattr(request.app.state, "store_brand_commands", None)
    if commands is None:
        raise RuntimeError("StoreBrandCommandService が初期化されていません。")
    return cast(StoreBrandCommandPort, commands)


def get_store_brand_queries(request: Request) -> StoreBrandQueryPort:
    """配線済みの店舗屋号参照ポートを取得する。"""
    queries = getattr(request.app.state, "store_brand_queries", None)
    if queries is None:
        raise RuntimeError("StoreBrandQueryService が初期化されていません。")
    return cast(StoreBrandQueryPort, queries)


def get_store_operation_commands(request: Request) -> StoreOperationCommandPort:
    """配線済みの店舗運用情報更新ポートを取得する。"""
    commands = getattr(request.app.state, "store_operation_commands", None)
    if commands is None:
        raise RuntimeError("StoreOperationCommandService が初期化されていません。")
    return cast(StoreOperationCommandPort, commands)


def get_store_operation_queries(request: Request) -> StoreOperationQueryPort:
    """配線済みの店舗運用情報参照ポートを取得する。"""
    queries = getattr(request.app.state, "store_operation_queries", None)
    if queries is None:
        raise RuntimeError("StoreOperationQueryService が初期化されていません。")
    return cast(StoreOperationQueryPort, queries)


def get_facility_licenses(request: Request) -> FacilityLicensePort:
    """配線済みの店舗行政許可ポートを取得する。"""
    service = getattr(request.app.state, "facility_licenses", None)
    if service is None:
        raise RuntimeError("FacilityLicenseService が初期化されていません。")
    return cast(FacilityLicensePort, service)


def get_insurance_designations(request: Request) -> InsuranceDesignationPort:
    """配線済みの保険薬局指定ポートを取得する。"""
    service = getattr(request.app.state, "insurance_designations", None)
    if service is None:
        raise RuntimeError("InsuranceDesignationService が初期化されていません。")
    return cast(InsuranceDesignationPort, service)


def get_auth_commands(request: Request) -> AuthCommandPort:
    """配線済みの共通認証更新ポートを取得する。"""
    commands = getattr(request.app.state, "auth_commands", None)
    if commands is None:
        raise RuntimeError("AuthCommandService が初期化されていません。")
    return cast(AuthCommandPort, commands)


def get_vendor_user_commands(request: Request) -> VendorUserCommandPort:
    """配線済みのベンダーユーザー更新ポートを取得する。"""
    commands = getattr(request.app.state, "vendor_user_commands", None)
    if commands is None:
        raise RuntimeError("VendorUserCommandService が初期化されていません。")
    return cast(VendorUserCommandPort, commands)


def get_auth_user_queries(request: Request) -> AuthUserQueryPort:
    """配線済みの共通認証ユーザー参照ポートを取得する。"""
    queries = getattr(request.app.state, "auth_user_queries", None)
    if queries is None:
        raise RuntimeError("AuthUserQueryService が初期化されていません。")
    return cast(AuthUserQueryPort, queries)


def get_auth_token_verifier(request: Request) -> AuthTokenVerifierPort:
    """配線済みのアクセストークン検証ポートを取得する。"""
    verifier = getattr(request.app.state, "auth_token_verifier", None)
    if verifier is None:
        raise RuntimeError("AuthTokenVerifierService が初期化されていません。")
    return cast(AuthTokenVerifierPort, verifier)


def get_terminal_certificate_commands(request: Request) -> TerminalCertificateCommandPort:
    """配線済みの端末証明書更新ポートを取得する。"""
    commands = getattr(request.app.state, "terminal_certificate_commands", None)
    if commands is None:
        raise RuntimeError("TerminalCertificateCommandService が初期化されていません。")
    return cast(TerminalCertificateCommandPort, commands)


def get_terminal_certificate_queries(request: Request) -> TerminalCertificateQueryPort:
    """配線済みの端末証明書参照ポートを取得する。"""
    queries = getattr(request.app.state, "terminal_certificate_queries", None)
    if queries is None:
        raise RuntimeError("TerminalCertificateQueryService が初期化されていません。")
    return cast(TerminalCertificateQueryPort, queries)


def _extract_origin(raw_url: str) -> str:
    parsed = urlsplit(raw_url.strip())
    if not parsed.scheme or not parsed.netloc:
        return ""
    return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"


def verify_csrf_origin(request: Request) -> None:
    """Cookie 認証を伴う状態変更 API に対して Origin/Referer およびカスタムヘッダを検証する。"""
    if request.method.upper() in _SAFE_METHODS:
        return

    settings = getattr(request.app.state, "settings", None)
    allowed_origins = {
        origin.rstrip("/").lower()
        for origin in getattr(settings, "cors_origins", [])
        if isinstance(origin, str) and origin.strip()
    }
    request_origin = f"{request.url.scheme.lower()}://{request.url.netloc.lower()}"
    if request.url.netloc:
        allowed_origins.add(request_origin)

    origin = request.headers.get("origin")
    referer = request.headers.get("referer")
    requested_with = request.headers.get("x-requested-with", "").strip()

    if origin:
        if origin.rstrip("/").lower() not in allowed_origins:
            raise ApplicationAuthorizationError(
                "許可されていない送信元からのリクエストです。",
                code="CSRF_VALIDATION_FAILED",
            )
        return

    if referer:
        if _extract_origin(referer) not in allowed_origins:
            raise ApplicationAuthorizationError(
                "許可されていない送信元からのリクエストです。",
                code="CSRF_VALIDATION_FAILED",
            )
        return

    if requested_with == "XMLHttpRequest":
        return

    raise ApplicationAuthorizationError(
        "同一オリジン検証ヘッダが不足しています。",
        code="CSRF_VALIDATION_FAILED",
    )


def get_current_auth_principal_unrestricted(
    request: Request,
    verifier: Annotated[AuthTokenVerifierPort, Depends(get_auth_token_verifier)],
) -> AuthPrincipal:
    """HttpOnly Cookie のアクセストークンを検証して認証主体を返す（初回PW未変更ユーザーも許容）。"""
    raw_token = request.cookies.get(AUTH_ACCESS_COOKIE_NAME)
    if not raw_token:
        raise ApplicationAuthenticationError(
            "認証が必要です。ログインしてください。",
            code="UNAUTHORIZED",
        )
    return verifier.verify_access_token(raw_token)


def get_current_auth_principal(
    principal: Annotated[AuthPrincipal, Depends(get_current_auth_principal_unrestricted)],
) -> AuthPrincipal:
    """初回パスワード変更が完了済みの認証主体であることを検証して返す。"""
    if principal.must_change_password:
        raise ApplicationAuthorizationError(
            "初回ログイン時のパスワード変更が完了するまでこの操作は実行できません。",
            code="PASSWORD_CHANGE_REQUIRED",
        )
    return principal


def require_any_role(
    *allowed_roles: RoleNameLiteral,
    scope_type: AffiliationTypeLiteral,
) -> Callable[[AuthPrincipal], AuthPrincipal]:
    """指定スコープかつ許可ロールのいずれかを持つ認証主体であることを検証する依存関数を返す。"""
    allowed = frozenset(allowed_roles)

    def _dependency(
        principal: Annotated[AuthPrincipal, Depends(get_current_auth_principal)],
    ) -> AuthPrincipal:
        if principal.scope_type != scope_type or not any(
            role in allowed for role in principal.roles
        ):
            error_code = (
                "VENDOR_ADMIN_REQUIRED"
                if allowed == frozenset({"vendor_admin"})
                else "INSUFFICIENT_ROLE"
            )
            raise ApplicationAuthorizationError(
                "この操作を実行する権限がありません。",
                code=error_code,
            )
        return principal

    return _dependency


def require_role(
    required_role: RoleNameLiteral,
    *,
    scope_type: AffiliationTypeLiteral,
) -> Callable[[AuthPrincipal], AuthPrincipal]:
    """指定スコープと必須ロールを持つ認証主体であることを検証する依存関数を返す。"""
    return require_any_role(required_role, scope_type=scope_type)


require_vendor_user = require_any_role("vendor_admin", "vendor_member", scope_type="vendor")
require_vendor_admin = require_role("vendor_admin", scope_type="vendor")


def require_tenant_user(
    principal: Annotated[AuthPrincipal, Depends(get_current_auth_principal)],
) -> AuthPrincipal:
    """法人テナント所属の認証主体であることを検証する依存関数。"""
    if principal.scope_type != "tenant" or principal.tenant_id is None:
        raise ApplicationAuthorizationError(
            "この操作を実行する権限がありません。",
            code="INSUFFICIENT_ROLE",
        )
    return principal


def require_tenant_corporation_reader(
    principal: Annotated[AuthPrincipal, Depends(require_tenant_user)],
) -> AuthPrincipal:
    """自法人情報の閲覧権限（法人管理者または法人一般者）を検証する依存関数。"""
    if not any(role in ("tenant_admin", "tenant_viewer") for role in principal.roles):
        raise ApplicationAuthorizationError(
            "この操作を実行する権限がありません。",
            code="INSUFFICIENT_ROLE",
        )
    return principal
