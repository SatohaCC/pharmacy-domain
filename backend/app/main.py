"""Composition Root: 全層を組み立てて FastAPI アプリケーションを起動する。"""

import inspect
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SpanExporter
from sqlalchemy.engine import Engine

from app.application.auth.commands import (
    AuthCommandService,
    AuthTokenVerifierService,
    VendorUserCommandService,
)
from app.application.auth.queries import AuthUserQueryService
from app.application.auth.terminal_certificate_commands import TerminalCertificateCommandService
from app.application.auth.terminal_certificate_queries import TerminalCertificateQueryService
from app.application.corporate.commands import CorporationCommandService
from app.application.corporate.queries import CorporationQueryService
from app.application.corporate.reimbursement_master_service import (
    ReimbursementMasterRolloutService,
)
from app.application.corporate.relation_commands import CorporateRelationCommandService
from app.application.corporate.relation_queries import CorporateRelationQueryService
from app.application.corporate.retention_export_service import RetentionExportService
from app.application.corporate.succession_service import DataSuccessionService
from app.application.facility_compliance.periodic_service import PeriodicReportService
from app.application.facility_compliance.service import GroupAssessmentService
from app.application.facility_compliance.standard_service import FacilityStandardService
from app.application.medication_history.service import MedicationHistoryService
from app.application.nsips.service import NsipsImportService
from app.application.staff.appointment_service import StaffAppointmentsService
from app.application.staff.attendance_service import StaffAttendanceService
from app.application.staff.family_pharmacist_service import StaffFamilyPharmacistService
from app.application.staff.fte_service import StaffFteService
from app.application.staff.leave_service import StaffLeaveService
from app.application.staff.professional_development_service import (
    StaffProfessionalDevelopmentService,
)
from app.application.staff.qualification_service import StaffQualificationsService
from app.application.staff.regulatory_notice_service import PharmacistNoticeService
from app.application.staff.relations_service import StaffRelationsService
from app.application.staff.schedule_service import StaffScheduleService
from app.application.staff.service import StaffService
from app.application.staff.statutory_post_service import StatutoryPostService
from app.application.store.brand_commands import StoreBrandCommandService
from app.application.store.brand_queries import StoreBrandQueryService
from app.application.store.commands import StoreCommandService
from app.application.store.facility_license_service import FacilityLicenseService
from app.application.store.insurance_designation_service import InsuranceDesignationService
from app.application.store.location_commands import StoreLocationCommandService
from app.application.store.location_queries import StoreLocationQueryService
from app.application.store.operation_commands import StoreOperationCommandService
from app.application.store.operation_queries import StoreOperationQueryService
from app.application.store.pharmacy_recognition_service import (
    PharmacyRecognitionService,
)
from app.application.store.public_program_designation_service import (
    PublicProgramDesignationService,
)
from app.application.store.queries import StoreQueryService
from app.application.tenant_access.service import TenantAccessService
from app.infrastructure.clock import SystemClock, Uuid4Generator
from app.infrastructure.config import Settings, load_settings
from app.infrastructure.logging import (
    configure_logging,
    contains_database_error,
    request_id_context,
)
from app.infrastructure.nsips.csv_parser import VersionedNsipsCsvParser
from app.infrastructure.nsips.demo_csv_layout import DEMO_NSIPS_CSV_LAYOUT
from app.infrastructure.nsips.filename import DefaultNsipsFileNameParser
from app.infrastructure.persistence.auth_unit_of_work import (
    SqlAlchemyAuthUnitOfWorkFactory,
    SqlAlchemyMedicationHistoryUnitOfWork,
    SqlAlchemyNsipsUnitOfWork,
    SqlAlchemyStaffUnitOfWork,
    SqlAlchemyTenantAccessUnitOfWork,
)
from app.infrastructure.persistence.auth_user_query import (
    SqlAlchemyAuthorizationReadGateway,
    SqlAlchemyAuthUserReadGateway,
    SqlAlchemyTenantKeyResolver,
)
from app.infrastructure.persistence.corporate_relation_query import (
    SqlAlchemyCorporateRelationQueryPort,
)
from app.infrastructure.persistence.corporation_query import SqlAlchemyCorporationQueryPort
from app.infrastructure.persistence.data_succession_repository import (
    SqlAlchemyDataSuccessionQueryGateway,
    SqlAlchemyDataSuccessionUnitOfWorkFactory,
)
from app.infrastructure.persistence.database import create_app_engine
from app.infrastructure.persistence.facility_compliance_repository import (
    SqlAlchemyFacilityComplianceQueryGateway,
    SqlAlchemyFacilityComplianceUnitOfWorkFactory,
)
from app.infrastructure.persistence.facility_license_repository import (
    SqlAlchemyFacilityLicenseQueryGateway,
)
from app.infrastructure.persistence.group_assessment_repository import (
    SqlAlchemyGroupAssessmentQueryGateway,
    SqlAlchemyGroupAssessmentUnitOfWorkFactory,
)
from app.infrastructure.persistence.insurance_designation_repository import (
    SqlAlchemyInsuranceDesignationQueryGateway,
)
from app.infrastructure.persistence.periodic_report_repository import (
    SqlAlchemyPeriodicReportQueryGateway,
    SqlAlchemyPeriodicReportUnitOfWorkFactory,
)
from app.infrastructure.persistence.pharmacy_recognition_repository import (
    SqlAlchemyPharmacyRecognitionQueryGateway,
    SqlAlchemyPharmacyRecognitionUnitOfWorkFactory,
)
from app.infrastructure.persistence.public_program_designation_repository import (
    SqlAlchemyPublicProgramDesignationQueryGateway,
    SqlAlchemyPublicProgramDesignationUnitOfWorkFactory,
)
from app.infrastructure.persistence.reimbursement_master_repository import (
    SqlAlchemyReimbursementMasterQueryGateway,
    SqlAlchemyReimbursementMasterUnitOfWorkFactory,
)
from app.infrastructure.persistence.retention_export_repository import (
    SqlAlchemyRetentionExportQueryGateway,
    SqlAlchemyRetentionExportUnitOfWorkFactory,
)
from app.infrastructure.persistence.staff_account_adapters import AuthAccountInputValidator
from app.infrastructure.persistence.staff_regulatory_notice_repository import (
    SqlAlchemyPharmacistNoticeQueryGateway,
    SqlAlchemyPharmacistNoticeReadAuditWriter,
    SqlAlchemyPharmacistNoticeUnitOfWorkFactory,
)
from app.infrastructure.persistence.store_brand_query import SqlAlchemyStoreBrandQueryGateway
from app.infrastructure.persistence.store_location_query import SqlAlchemyStoreLocationQueryGateway
from app.infrastructure.persistence.store_operation_repository import (
    SqlAlchemyStoreOperationQueryGateway,
)
from app.infrastructure.persistence.store_query import SqlAlchemyStoreQueryGateway
from app.infrastructure.persistence.store_unit_of_work import SqlAlchemyStoreUnitOfWorkFactory
from app.infrastructure.persistence.terminal_certificate_query import (
    SqlAlchemyTerminalCertificateReadGateway,
)
from app.infrastructure.persistence.unit_of_work import SqlAlchemyCorporationUnitOfWorkFactory
from app.infrastructure.resources import ResourceRegistry
from app.infrastructure.security.jwt_codec import Hs256JwtTokenIssuer, Sha256TokenHasher
from app.infrastructure.security.password_hasher import ScryptPasswordHasher
from app.infrastructure.telemetry import (
    TelemetryHandle,
    build_tracer_provider,
    instrument_sqlalchemy_engine,
)
from app.presentation.error_handlers import REQUEST_ID_HEADER, register_exception_handlers
from app.presentation.middleware import (
    AccessLogMiddleware,
    NsipsImportFileNoStoreMiddleware,
    RequestIdMiddleware,
)
from app.presentation.routes import corporations_router, health_router
from app.presentation.routes.auth import router as auth_router
from app.presentation.routes.corporate_relations import router as corporate_relations_router
from app.presentation.routes.corporations import tenant_router as tenant_corporation_router
from app.presentation.routes.data_successions import (
    tenant_router as tenant_data_succession_router,
)
from app.presentation.routes.data_successions import (
    vendor_router as vendor_data_succession_router,
)
from app.presentation.routes.facility_licenses import router as facility_licenses_router
from app.presentation.routes.facility_standards import router as facility_standards_router
from app.presentation.routes.facility_standards import (
    vendor_router as vendor_facility_standards_router,
)
from app.presentation.routes.group_assessments import (
    four_point_tenant_router as tenant_four_point_router,
)
from app.presentation.routes.group_assessments import (
    four_point_vendor_router as vendor_four_point_router,
)
from app.presentation.routes.group_assessments import (
    tenant_router as tenant_group_assessment_router,
)
from app.presentation.routes.group_assessments import (
    vendor_router as vendor_group_assessment_router,
)
from app.presentation.routes.insurance_designations import router as insurance_designations_router
from app.presentation.routes.medication_history import router as medication_history_router
from app.presentation.routes.periodic_reports import router as periodic_reports_router
from app.presentation.routes.periodic_reports import (
    vendor_router as vendor_periodic_reports_router,
)
from app.presentation.routes.pharmacy_recognitions import (
    router as pharmacy_recognitions_router,
)
from app.presentation.routes.pharmacy_recognitions import (
    vendor_router as vendor_pharmacy_recognitions_router,
)
from app.presentation.routes.public_program_designations import (
    router as public_program_designations_router,
)
from app.presentation.routes.public_program_designations import (
    vendor_router as vendor_public_program_designations_router,
)
from app.presentation.routes.reimbursement_master_rollouts import (
    router as vendor_reimbursement_master_rollouts_router,
)
from app.presentation.routes.retention_exports import (
    tenant_router as tenant_retention_export_router,
)
from app.presentation.routes.retention_exports import (
    vendor_router as vendor_retention_export_router,
)
from app.presentation.routes.staff import router as staff_router
from app.presentation.routes.staff import vendor_router as tenant_admin_router
from app.presentation.routes.staff import (
    vendor_tenant_users_router,
)
from app.presentation.routes.staff_appointments import router as staff_appointments_router
from app.presentation.routes.staff_appointments import (
    store_router as store_managing_pharmacist_router,
)
from app.presentation.routes.staff_appointments import (
    vendor_router as vendor_staff_appointments_router,
)
from app.presentation.routes.staff_attendance import router as staff_attendance_router
from app.presentation.routes.staff_family_pharmacist import (
    router as staff_family_pharmacist_router,
)
from app.presentation.routes.staff_family_pharmacist import (
    vendor_router as vendor_staff_family_pharmacist_router,
)
from app.presentation.routes.staff_fte import router as staff_fte_router
from app.presentation.routes.staff_leave import router as staff_leave_router
from app.presentation.routes.staff_leave import vendor_router as vendor_staff_leave_router
from app.presentation.routes.staff_qualifications import (
    me_prof_dev_router as me_staff_professional_development_router,
)
from app.presentation.routes.staff_qualifications import (
    prof_dev_router as staff_professional_development_router,
)
from app.presentation.routes.staff_qualifications import router as staff_qualifications_router
from app.presentation.routes.staff_qualifications import (
    vendor_prof_dev_router as vendor_staff_professional_development_router,
)
from app.presentation.routes.staff_qualifications import (
    vendor_router as vendor_staff_qualifications_router,
)
from app.presentation.routes.staff_regulatory_notices import (
    router as pharmacist_notices_router,
)
from app.presentation.routes.staff_regulatory_notices import (
    vendor_router as vendor_pharmacist_notices_router,
)
from app.presentation.routes.staff_relations import router as staff_relations_router
from app.presentation.routes.staff_relations import vendor_router as vendor_staff_relations_router
from app.presentation.routes.staff_schedule import router as staff_schedule_router
from app.presentation.routes.statutory_posts import router as statutory_posts_router
from app.presentation.routes.statutory_posts import (
    vendor_router as vendor_statutory_posts_router,
)
from app.presentation.routes.store_operations import router as store_operations_router
from app.presentation.routes.stores import router as stores_router
from app.presentation.routes.tenant_access import router as tenant_access_router
from app.presentation.routes.tenant_access import (
    tenant_stores_router as tenant_accessible_stores_router,
)
from app.presentation.routes.tenant_access import (
    vendor_access_router as vendor_tenant_access_router,
)
from app.presentation.routes.tenant_access import (
    vendor_default_job_titles_router,
)
from app.presentation.routes.tenant_access import (
    vendor_router as vendor_store_view_option_router,
)
from app.presentation.routes.terminal_certificates import router as terminal_certificates_router
from app.presentation.routes.terminal_certificates import (
    vendor_router as vendor_terminal_certificates_router,
)
from app.presentation.routes.vendor_users import router as vendor_users_router

APP_ENGINE_RESOURCE_NAME = "app_engine"

type ResourceStartupHook = Callable[[FastAPI, ResourceRegistry], Awaitable[None] | None]


def create_app(
    settings: Settings | None = None,
    *,
    resource_startup: ResourceStartupHook | None = None,
    span_exporter: SpanExporter | None = None,
) -> FastAPI:
    """設定を受け取って FastAPI アプリケーションを生成・配線する。"""
    resolved_settings = settings or load_settings()
    logger = configure_logging(resolved_settings.log_level)
    tracer_provider: TracerProvider | None = None
    if resolved_settings.otel_enabled or span_exporter is not None:
        tracer_provider = build_tracer_provider(
            service_name=resolved_settings.effective_otel_service_name,
            otlp_endpoint=resolved_settings.otel_exporter_otlp_endpoint,
            span_exporter=span_exporter,
        )

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        registry = getattr(application.state, "resources", None)
        if not isinstance(registry, ResourceRegistry):
            registry = ResourceRegistry()
            application.state.resources = registry

        try:
            if resource_startup is not None:
                maybe_coro = resource_startup(application, registry)
                if inspect.isawaitable(maybe_coro):
                    await maybe_coro

            if APP_ENGINE_RESOURCE_NAME not in registry:
                registry.register(
                    APP_ENGINE_RESOURCE_NAME,
                    create_app_engine(resolved_settings.effective_database_target),
                )

            engine = registry.require(APP_ENGINE_RESOURCE_NAME, Engine)
            if tracer_provider is not None:
                instrument_sqlalchemy_engine(engine, tracer_provider)
                registry.register(
                    "telemetry",
                    TelemetryHandle(
                        engine=engine,
                        tracer_provider=tracer_provider,
                        on_close=lambda: FastAPIInstrumentor.uninstrument_app(application),
                    ),
                )
            uow_factory = SqlAlchemyCorporationUnitOfWorkFactory(engine)
            clock = SystemClock()
            id_generator = Uuid4Generator()
            tenant_access_service = TenantAccessService(
                lambda: SqlAlchemyTenantAccessUnitOfWork(engine), clock, id_generator
            )
            application.state.corporation_commands = CorporationCommandService(
                uow_factory=uow_factory,
                clock=clock,
                id_generator=id_generator,
                template_initializer=tenant_access_service,
            )
            application.state.corporation_queries = CorporationQueryService(
                query_gateway=SqlAlchemyCorporationQueryPort(engine),
            )
            application.state.corporate_relation_commands = CorporateRelationCommandService(
                uow_factory=uow_factory,
                clock=clock,
                id_generator=id_generator,
            )
            application.state.corporate_relation_queries = CorporateRelationQueryService(
                SqlAlchemyCorporateRelationQueryPort(engine),
            )
            application.state.data_succession_service = DataSuccessionService(
                uow_factory=SqlAlchemyDataSuccessionUnitOfWorkFactory(engine, clock),
                query_gateway=SqlAlchemyDataSuccessionQueryGateway(engine, clock),
                corporation_gateway=SqlAlchemyCorporationQueryPort(engine),
                clock=clock,
                id_generator=id_generator,
            )
            application.state.retention_export_service = RetentionExportService(
                uow_factory=SqlAlchemyRetentionExportUnitOfWorkFactory(engine),
                query_gateway=SqlAlchemyRetentionExportQueryGateway(engine),
                corporation_gateway=SqlAlchemyCorporationQueryPort(engine),
                clock=clock,
                id_generator=id_generator,
            )
            application.state.group_assessment_service = GroupAssessmentService(
                uow_factory=SqlAlchemyGroupAssessmentUnitOfWorkFactory(engine),
                query_gateway=SqlAlchemyGroupAssessmentQueryGateway(engine),
                relation_gateway=application.state.corporate_relation_queries,
                corporation_gateway=SqlAlchemyCorporationQueryPort(engine),
                clock=clock,
                id_generator=id_generator,
            )
            authorization_read_gateway = SqlAlchemyAuthorizationReadGateway(engine)
            application.state.facility_standard_service = FacilityStandardService(
                uow_factory=SqlAlchemyFacilityComplianceUnitOfWorkFactory(engine),
                queries=SqlAlchemyFacilityComplianceQueryGateway(engine),
                group_queries=SqlAlchemyGroupAssessmentQueryGateway(engine),
                store_queries=SqlAlchemyStoreQueryGateway(engine),
                read_gateway=authorization_read_gateway,
                clock=clock,
                id_generator=id_generator,
            )
            application.state.periodic_report_service = PeriodicReportService(
                uow_factory=SqlAlchemyPeriodicReportUnitOfWorkFactory(engine),
                queries=SqlAlchemyPeriodicReportQueryGateway(engine),
                store_queries=SqlAlchemyStoreQueryGateway(engine),
                read_gateway=authorization_read_gateway,
                clock=clock,
                id_generator=id_generator,
            )
            application.state.public_program_designation_service = PublicProgramDesignationService(
                uow_factory=SqlAlchemyPublicProgramDesignationUnitOfWorkFactory(engine),
                queries=SqlAlchemyPublicProgramDesignationQueryGateway(engine),
                store_queries=SqlAlchemyStoreQueryGateway(engine),
                read_gateway=authorization_read_gateway,
                clock=clock,
                id_generator=id_generator,
            )
            application.state.pharmacy_recognition_service = PharmacyRecognitionService(
                uow_factory=SqlAlchemyPharmacyRecognitionUnitOfWorkFactory(engine),
                queries=SqlAlchemyPharmacyRecognitionQueryGateway(engine),
                store_queries=SqlAlchemyStoreQueryGateway(engine),
                read_gateway=authorization_read_gateway,
                clock=clock,
                id_generator=id_generator,
            )
            application.state.reimbursement_master_rollout_service = (
                ReimbursementMasterRolloutService(
                    uow_factory=SqlAlchemyReimbursementMasterUnitOfWorkFactory(engine),
                    queries=SqlAlchemyReimbursementMasterQueryGateway(engine),
                    read_gateway=authorization_read_gateway,
                    clock=clock,
                    id_generator=id_generator,
                )
            )
            application.state.pharmacist_notice_service = PharmacistNoticeService(
                uow_factory=SqlAlchemyPharmacistNoticeUnitOfWorkFactory(engine),
                queries=SqlAlchemyPharmacistNoticeQueryGateway(engine),
                store_queries=SqlAlchemyStoreQueryGateway(engine),
                read_gateway=authorization_read_gateway,
                read_audit_writer=SqlAlchemyPharmacistNoticeReadAuditWriter(engine),
                clock=clock,
                id_generator=id_generator,
            )
            store_uow_factory = SqlAlchemyStoreUnitOfWorkFactory(engine)
            application.state.store_commands = StoreCommandService(
                uow_factory=store_uow_factory,
                clock=clock,
                id_generator=id_generator,
            )
            application.state.store_queries = StoreQueryService(
                query_gateway=SqlAlchemyStoreQueryGateway(engine),
            )
            application.state.store_location_commands = StoreLocationCommandService(
                uow_factory=store_uow_factory,
                clock=clock,
                id_generator=id_generator,
            )
            application.state.store_location_queries = StoreLocationQueryService(
                query_gateway=SqlAlchemyStoreLocationQueryGateway(engine),
            )
            application.state.store_brand_commands = StoreBrandCommandService(
                uow_factory=store_uow_factory,
                clock=clock,
                id_generator=id_generator,
            )
            application.state.store_brand_queries = StoreBrandQueryService(
                query_gateway=SqlAlchemyStoreBrandQueryGateway(engine),
            )
            application.state.store_operation_commands = StoreOperationCommandService(
                uow_factory=store_uow_factory, clock=clock
            )
            application.state.store_operation_queries = StoreOperationQueryService(
                query_gateway=SqlAlchemyStoreOperationQueryGateway(engine), clock=clock
            )
            application.state.facility_licenses = FacilityLicenseService(
                store_uow_factory,
                SqlAlchemyFacilityLicenseQueryGateway(engine),
                clock,
                id_generator,
            )

            application.state.insurance_designations = InsuranceDesignationService(
                store_uow_factory,
                SqlAlchemyInsuranceDesignationQueryGateway(engine),
                clock,
                id_generator,
            )

            auth_uow_factory = SqlAlchemyAuthUnitOfWorkFactory(engine)
            auth_read_gateway = SqlAlchemyAuthUserReadGateway(engine)
            password_hasher = ScryptPasswordHasher()
            application.state.staff_service = StaffService(
                lambda: SqlAlchemyStaffUnitOfWork(engine),
                clock,
                id_generator,
                password_hasher,
                AuthAccountInputValidator(),
            )
            application.state.staff_relations_service = StaffRelationsService(
                lambda: SqlAlchemyStaffUnitOfWork(engine), clock, id_generator
            )
            application.state.staff_fte_service = StaffFteService(
                lambda: SqlAlchemyStaffUnitOfWork(engine), clock
            )
            application.state.staff_attendance_service = StaffAttendanceService(
                lambda: SqlAlchemyStaffUnitOfWork(engine), clock, id_generator
            )
            application.state.staff_appointments_service = StaffAppointmentsService(
                lambda: SqlAlchemyStaffUnitOfWork(engine), clock, id_generator
            )
            application.state.staff_schedule_service = StaffScheduleService(
                lambda: SqlAlchemyStaffUnitOfWork(engine), clock
            )
            application.state.staff_qualifications_service = StaffQualificationsService(
                lambda: SqlAlchemyStaffUnitOfWork(engine), clock, id_generator
            )
            application.state.staff_professional_development_service = (
                StaffProfessionalDevelopmentService(
                    lambda: SqlAlchemyStaffUnitOfWork(engine), clock, id_generator
                )
            )
            application.state.staff_leave_service = StaffLeaveService(
                lambda: SqlAlchemyStaffUnitOfWork(engine), clock, id_generator
            )
            application.state.family_pharmacist_service = StaffFamilyPharmacistService(
                lambda: SqlAlchemyStaffUnitOfWork(engine), clock, id_generator
            )
            application.state.medication_history_service = MedicationHistoryService(
                lambda: SqlAlchemyMedicationHistoryUnitOfWork(engine),
                clock,
                id_generator,
            )
            application.state.nsips_import_service = NsipsImportService(
                lambda: SqlAlchemyNsipsUnitOfWork(engine),
                clock,
                id_generator,
                VersionedNsipsCsvParser(
                    layouts={DEMO_NSIPS_CSV_LAYOUT.column_count: DEMO_NSIPS_CSV_LAYOUT}
                ),
                DefaultNsipsFileNameParser(),
            )
            application.state.tenant_access_service = tenant_access_service
            application.state.statutory_post_service = StatutoryPostService(
                lambda: SqlAlchemyStaffUnitOfWork(engine), clock, id_generator
            )
            token_hasher = Sha256TokenHasher()
            jwt_issuer = Hs256JwtTokenIssuer(
                secret_key=resolved_settings.jwt_secret_key,
                issuer=resolved_settings.jwt_issuer,
            )
            application.state.auth_commands = AuthCommandService(
                uow_factory=auth_uow_factory,
                clock=clock,
                id_generator=id_generator,
                password_hasher=password_hasher,
                token_hasher=token_hasher,
                jwt_issuer=jwt_issuer,
                tenant_key_resolver=SqlAlchemyTenantKeyResolver(engine),
                require_client_cert=resolved_settings.client_cert_auth_enabled,
            )
            application.state.vendor_user_commands = VendorUserCommandService(
                uow_factory=auth_uow_factory,
                clock=clock,
                id_generator=id_generator,
                password_hasher=password_hasher,
            )
            application.state.auth_user_queries = AuthUserQueryService(
                read_gateway=auth_read_gateway,
                clock=clock,
            )
            application.state.auth_token_verifier = AuthTokenVerifierService(
                jwt_issuer=jwt_issuer,
                read_gateway=auth_read_gateway,
                clock=clock,
            )
            application.state.terminal_certificate_commands = TerminalCertificateCommandService(
                uow_factory=auth_uow_factory,
                clock=clock,
                id_generator=id_generator,
                tenant_key_resolver=SqlAlchemyTenantKeyResolver(engine),
            )
            application.state.terminal_certificate_queries = TerminalCertificateQueryService(
                read_gateway=SqlAlchemyTerminalCertificateReadGateway(engine),
                auth_gateway=auth_read_gateway,
                clock=clock,
            )
            yield
        finally:
            await registry.aclose_all()

    application = FastAPI(
        title=resolved_settings.app_name,
        version="0.1.0",
        docs_url="/docs" if resolved_settings.docs_enabled else None,
        redoc_url="/redoc" if resolved_settings.docs_enabled else None,
        openapi_url="/openapi.json" if resolved_settings.docs_enabled else None,
        lifespan=lifespan,
    )
    application.state.settings = resolved_settings
    application.state.service_name = resolved_settings.service_name
    application.state.resources = ResourceRegistry()

    register_exception_handlers(
        application,
        logger=logger,
        request_id_context=request_id_context,
        # FastAPI の 500 応答後に ASGI サーバーが DB 例外を再出力するのを防ぐ。
        should_handle_unexpected_error=contains_database_error,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )
    application.add_middleware(AccessLogMiddleware, logger=logger)
    application.add_middleware(RequestIdMiddleware, request_id_context=request_id_context)
    application.add_middleware(NsipsImportFileNoStoreMiddleware)
    if tracer_provider is not None:
        FastAPIInstrumentor.instrument_app(
            application,
            tracer_provider=tracer_provider,
            excluded_urls="docs,redoc,openapi.json",
        )

    application.include_router(health_router)
    application.include_router(corporations_router)
    application.include_router(tenant_corporation_router)
    application.include_router(corporate_relations_router)
    application.include_router(vendor_data_succession_router)
    application.include_router(tenant_data_succession_router)
    application.include_router(vendor_retention_export_router)
    application.include_router(tenant_retention_export_router)
    application.include_router(vendor_group_assessment_router)
    application.include_router(tenant_group_assessment_router)
    application.include_router(vendor_four_point_router)
    application.include_router(tenant_four_point_router)
    application.include_router(facility_standards_router)
    application.include_router(vendor_facility_standards_router)
    application.include_router(periodic_reports_router)
    application.include_router(vendor_periodic_reports_router)
    application.include_router(pharmacist_notices_router)
    application.include_router(vendor_pharmacist_notices_router)
    application.include_router(public_program_designations_router)
    application.include_router(vendor_public_program_designations_router)
    application.include_router(pharmacy_recognitions_router)
    application.include_router(vendor_pharmacy_recognitions_router)
    application.include_router(vendor_reimbursement_master_rollouts_router)
    application.include_router(stores_router)
    application.include_router(store_operations_router)
    application.include_router(facility_licenses_router)
    application.include_router(insurance_designations_router)
    application.include_router(auth_router)
    application.include_router(staff_router)
    application.include_router(tenant_admin_router)
    application.include_router(vendor_tenant_users_router)
    application.include_router(staff_relations_router)
    application.include_router(vendor_staff_relations_router)
    application.include_router(staff_qualifications_router)
    application.include_router(vendor_staff_qualifications_router)
    application.include_router(staff_leave_router)
    application.include_router(vendor_staff_leave_router)
    application.include_router(staff_professional_development_router)
    application.include_router(me_staff_professional_development_router)
    application.include_router(vendor_staff_professional_development_router)
    application.include_router(staff_schedule_router)
    application.include_router(staff_appointments_router)
    application.include_router(store_managing_pharmacist_router)
    application.include_router(vendor_staff_appointments_router)
    application.include_router(statutory_posts_router)
    application.include_router(vendor_statutory_posts_router)
    application.include_router(staff_attendance_router)
    application.include_router(staff_family_pharmacist_router)
    application.include_router(vendor_staff_family_pharmacist_router)
    application.include_router(staff_fte_router)
    application.include_router(medication_history_router)
    application.include_router(tenant_access_router)
    application.include_router(vendor_tenant_access_router)
    application.include_router(vendor_default_job_titles_router)
    application.include_router(tenant_accessible_stores_router)
    application.include_router(vendor_store_view_option_router)
    application.include_router(vendor_users_router)
    application.include_router(terminal_certificates_router)
    application.include_router(vendor_terminal_certificates_router)
    return application


app = create_app()
