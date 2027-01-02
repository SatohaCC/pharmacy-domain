"""薬歴と設定の法人向け API。"""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response, status
from pydantic import AwareDatetime, BaseModel, BeforeValidator, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app.application.auth.contracts import AuthPrincipal
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationValidationError,
)
from app.application.medication_history.contracts import (
    CareStatusFilterInput,
    CareStatusFilterLiteral,
    CareStatusFilterResultView,
    CorrectLabResultInput,
    DailyCareEventsView,
    DailyProgressFilter,
    DisplaySettingsView,
    DraftInput,
    DrugSearchInput,
    DrugSearchResultView,
    EventLinkInput,
    EventLinkView,
    EventTypeView,
    EventVersion,
    EventView,
    FollowUpHandoverInput,
    FollowUpHandoverView,
    FooterItemView,
    FooterKey,
    LabItemView,
    LabResultItemView,
    LabResultListView,
    MedicationEntryInput,
    MedicationHistoryPort,
    MedicationUsageHistoryView,
    NewEventInput,
    NsipsChangeInput,
    NsipsPolicy,
    NsipsRecompleteInput,
    NsipsStateView,
    PatientDetailProfileView,
    PatientDetailView,
    PatientEventInput,
    PatientHistoryView,
    PatientIdentityView,
    PatientListInput,
    PatientListResultView,
    PatientListSort,
    PatientSearchInput,
    PatientSearchResultView,
    PatientSexLiteral,
    PersonalOrder,
    PersonalSettingsView,
    PrescriptionAuditItemView,
    PrescriptionAuditListView,
    PrescriptionInquiryInput,
    PrescriptionInquiryItemView,
    PrescriptionMatrixView,
    RegisterLabResultInput,
    RegisterPatientInput,
    RegisterPrescriptionAuditInput,
    RegisterRemainingMedicationInput,
    RelationTypeInput,
    RemainingMedicationItemView,
    RemainingMedicationListView,
    RevisionInput,
    RevisionKindInput,
    RevisionView,
    SettingsInput,
    SettingsView,
    StoreMastersView,
    TextSearchInput,
    TextSearchResultView,
    UpdatePatientProfileInput,
)
from app.application.nsips.contracts import (
    NsipsCsvImportView,
    NsipsImportFileView,
    NsipsImportPort,
    NsipsIngestResponse,
    nsips_import_file_id_context,
)
from app.presentation.dependencies import require_tenant_user, verify_csrf_origin
from app.presentation.dto.error import ErrorResponse


class LabItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    unit: str = Field(default="", max_length=30)
    low: str = Field(default="", max_length=30)
    high: str = Field(default="", max_length=30)


class StoreMastersRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    lab_items: tuple[LabItemRequest, ...] = Field(default=(), max_length=100)
    questionnaire_items: tuple[str, ...] = Field(default=(), max_length=100)
    current_entry_fields: tuple[str, ...] = Field(default=(), max_length=100)

    def to_view(self) -> StoreMastersView:
        return StoreMastersView(
            tuple(LabItemView(i.name, i.unit, i.low, i.high) for i in self.lab_items),
            self.questionnaire_items,
            self.current_entry_fields,
        )


class FooterItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key: FooterKey
    visible: bool


class SettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str | None
    checklists: dict[str, tuple[str, ...]] = Field(max_length=200)
    nsips_change_policy: NsipsPolicy | None
    masters: StoreMastersRequest | None = None
    footer_display: tuple[FooterItemRequest, ...] | None = Field(default=None, max_length=8)

    def to_input(self) -> SettingsInput:
        return SettingsInput(
            self.version,
            self.checklists,
            self.nsips_change_policy,
            self.masters.to_view() if self.masters is not None else None,
            tuple(FooterItemView(i.key, i.visible) for i in self.footer_display)
            if self.footer_display is not None
            else None,
        )


class PersonalFooterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    footer_display: tuple[FooterItemRequest, ...] | None = Field(default=None, max_length=8)


class EventTypeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)


class PatientHistoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: str = Field(min_length=1, max_length=128)


class PatientSearchRequest(BaseModel):
    """患者氏名検索の要求。2文字未満の拒否はドメイン層で統一コードへ変換する。"""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(max_length=200, repr=False)
    birth_date: date | None = None
    sex: PatientSexLiteral | None = None
    scope_store_id: str | None = Field(default=None, min_length=1, max_length=128)


class PatientListRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    store_id: str | None = Field(default=None, min_length=1, max_length=128)
    patient_query: str = Field(default="", max_length=200, repr=False)
    drug_query: str = Field(default="", max_length=200, repr=False)
    history_text_query: str = Field(default="", max_length=200, repr=False)
    today_only: bool = False
    unfinalized_only: bool = False
    sort: PatientListSort = "recent_visit_desc"
    page: int = Field(default=1, ge=1, strict=True)
    page_size: int = Field(default=50, ge=1, le=50, strict=True)


class RegisterPatientRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=200, repr=False)
    full_name_kana: str = Field(min_length=1, max_length=200, repr=False)
    birth_date: date | None = Field(default=None, repr=False)
    sex: PatientSexLiteral = "unknown"
    allergies: tuple[Annotated[str, Field(max_length=200)], ...] = Field(
        default=(), max_length=100, repr=False
    )
    height_cm: Decimal | None = Field(default=None, repr=False)
    weight_kg: Decimal | None = Field(default=None, repr=False)
    address: str = Field(default="", max_length=200, repr=False)
    phone: str = Field(default="", max_length=30, repr=False)


class MedicationEntryRequest(BaseModel):
    """処方・調剤薬エントリの入力 DTO。"""

    model_config = ConfigDict(extra="forbid")

    brand_name: str = Field(default="", max_length=120)
    generic_name: str = Field(default="", max_length=120)
    ingredient_name: str = Field(default="", max_length=120)


class EventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: str = Field(min_length=1, max_length=128)
    event_type_id: str = Field(min_length=1, max_length=128)
    occurred_at: AwareDatetime | None = None
    scheduled_at: AwareDatetime | None = None
    dispensed_medications: list[MedicationEntryRequest] = Field(
        default_factory=list, max_length=100
    )


class DrugSearchRequest(BaseModel):
    """薬品名横断検索の要求 DTO。2文字未満の拒否はドメイン層で統一コードへ変換する。"""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(max_length=200, repr=False)
    start_date: date | None = None
    end_date: date | None = None
    scope_store_id: str | None = Field(default=None, min_length=1, max_length=128)
    page: int = Field(default=1, ge=1, strict=True)
    page_size: int = Field(default=50, ge=1, le=50, strict=True)


def _validate_text_search_length(value: object) -> object:
    """文字数超過にも検索構文と同じ公開エラーコードを使う。"""
    if isinstance(value, str) and len(value) > 200:
        raise ApplicationValidationError(
            "本文キーワードは200文字以内で入力してください。",
            code="INVALID_SEARCH_QUERY",
        )
    return value


class CareStatusFilterRequest(BaseModel):
    """業務条件・患者区分による患者抽出の要求。"""

    model_config = ConfigDict(extra="forbid")

    statuses: list[CareStatusFilterLiteral]
    scope_store_id: str | None = Field(default=None, min_length=1, max_length=128)
    page: int = Field(default=1, ge=1, strict=True)
    page_size: int = Field(default=50, ge=1, le=50, strict=True)


class TextSearchRequest(BaseModel):
    """薬歴本文の検索要求。"""

    model_config = ConfigDict(extra="forbid")

    query: Annotated[str, BeforeValidator(_validate_text_search_length)] = Field(
        max_length=200, repr=False
    )
    start_date: date | None = None
    end_date: date | None = None
    author_id: str | None = Field(default=None, min_length=1, max_length=128)
    scope_store_id: str | None = Field(default=None, min_length=1, max_length=128)
    event_type_id: str | None = Field(default=None, min_length=1, max_length=128)
    page: int = Field(default=1, ge=1, strict=True)
    page_size: int = Field(default=50, ge=1, le=50, strict=True)


class NsipsPatientRequest(BaseModel):
    """NSIPS 患者・保険情報の入力 DTO（仕様書 5.1 節）。"""

    model_config = ConfigDict(extra="forbid")

    insurance_symbol: str
    insurance_number: str
    name: str
    kana: str
    date_of_birth: date
    sex: Literal["male", "female", "unknown"]
    address: str
    local_patient_number: str = ""


class NsipsNarcoticInfoRequest(BaseModel):
    """NSIPS 麻薬施用レコードの入力 DTO（仕様書 5.2 節）。"""

    model_config = ConfigDict(extra="forbid")

    license_number: str
    patient_address: str
    patient_phone: str


class NsipsRemarkRequest(BaseModel):
    """NSIPS 処方箋備考の入力 DTO（仕様書 5.2 節）。"""

    model_config = ConfigDict(extra="forbid")

    sequence_number: int
    remark_type_code: str = ""
    text: str


class NsipsRpUsageSupplementRequest(BaseModel):
    """NSIPS 用法補足の入力 DTO（仕様書 5.3 節）。"""

    model_config = ConfigDict(extra="forbid")

    category_code: str
    text: str
    supplementary_usage_code: str = ""
    body_site_code: str = ""


class NsipsDrugSupplementRequest(BaseModel):
    """NSIPS 薬品補足の入力 DTO（仕様書 5.4 節）。"""

    model_config = ConfigDict(extra="forbid")

    category_code: str
    text: str
    supplementary_usage_code: str = ""


class NsipsDrugRequest(BaseModel):
    """NSIPS 薬品明細の入力 DTO（仕様書 5.4 節）。"""

    model_config = ConfigDict(extra="forbid")

    drug_code: str
    drug_name: str
    dosage: str
    days_supply: int
    yj_code: str = ""
    info_category: str = "drug"
    drug_code_type: str = ""
    dosage_quantity: float | None = None
    dosage_unit: str = ""
    is_potency: bool = False
    unit_conversion_factor: float | None = None
    uneven_doses: list[float | None] = Field(default_factory=list)
    uneven_dose_pattern_code: str = ""
    single_dose_amount: float | None = None
    single_daily_dose_count: int | None = None
    supplements: list[NsipsDrugSupplementRequest] = Field(default_factory=list)


class NsipsRpGroupRequest(BaseModel):
    """NSIPS RP剤グループの入力 DTO（仕様書 5.3 節）。"""

    model_config = ConfigDict(extra="forbid")

    rp_number: int
    dosage_form_code: str
    usage_name: str
    dispensing_quantity: int
    dosage_form_name: str = ""
    usage_code: str = ""
    daily_frequency: int | None = None
    usage_supplements: list[NsipsRpUsageSupplementRequest] = Field(default_factory=list)
    drugs: list[NsipsDrugRequest]


class NsipsPrescriptionRequest(BaseModel):
    """NSIPS 処方・調剤情報の入力 DTO（仕様書 5.2 節）。"""

    model_config = ConfigDict(extra="forbid")

    institution_name: str
    department_name: str
    prescriber_name: str
    prescription_date: date
    dispensing_date: date
    rp_groups: list[NsipsRpGroupRequest]
    expiration_date: date | None = None
    narcotic_info: NsipsNarcoticInfoRequest | None = None
    remaining_medication_check_code: str = ""
    refill_total_uses: int | None = None
    remarks: list[NsipsRemarkRequest] = Field(default_factory=list)


class NsipsBillingPointRequest(BaseModel):
    """NSIPS 算定点数明細の入力 DTO（仕様書 5.5 節）。"""

    model_config = ConfigDict(extra="forbid")

    code: str
    name: str
    points: int
    category: Literal["base", "addition"]


class NsipsBillingRequest(BaseModel):
    """NSIPS 算定点数情報の入力 DTO（仕様書 5.5 節）。"""

    model_config = ConfigDict(extra="forbid")

    points: list[NsipsBillingPointRequest]


class NsipsIngestRequest(BaseModel):
    """新構造 NSIPS JSON 取込リクエスト DTO（仕様書 4.1 節）。"""

    model_config = ConfigDict(extra="forbid")

    file_name: str = Field(min_length=1, max_length=255)
    patient: NsipsPatientRequest | None = None
    prescription: NsipsPrescriptionRequest | None = None
    billing: NsipsBillingRequest | None = None


class DraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1, strict=True)
    entries: dict[str, str] = Field(max_length=80, repr=False)
    on_behalf_of_user_id: str | None = Field(default=None, min_length=1, max_length=128)
    occurred_at: AwareDatetime | None = None


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1, strict=True)
    acknowledge_missing: bool = False


class PersonalSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    history_order: PersonalOrder


class RevisionRequest(BaseModel):
    """確定済み薬歴への追記・訂正の作成要求。原記載は変更しない。"""

    model_config = ConfigDict(extra="forbid")

    kind: RevisionKindInput = Field(min_length=1, max_length=16)
    entries: dict[str, str] = Field(max_length=80, repr=False)
    reason: str = Field(min_length=1, max_length=500, repr=False)
    base_version: int = Field(ge=1, strict=True)


class NsipsChangeRequest(BaseModel):
    """完了後の NSIPS 再受信の反映要求。"""

    model_config = ConfigDict(extra="forbid")

    receipt_version: int = Field(ge=1, strict=True)
    base_version: int = Field(ge=1, strict=True)


class NsipsRecompleteRequest(BaseModel):
    """差分確認のみによる再完了の要求。記載内容は変更しない。"""

    model_config = ConfigDict(extra="forbid")

    receipt_version: int = Field(ge=1, strict=True)
    base_version: int = Field(ge=1, strict=True)


class EventLinkRequest(BaseModel):
    """同一患者のイベント間に関連を登録する要求。権限昇格はしない。"""

    model_config = ConfigDict(extra="forbid")

    source_event_id: str = Field(min_length=1, max_length=128)
    target_event_id: str = Field(min_length=1, max_length=128)
    relation_type: RelationTypeInput = Field(min_length=1, max_length=32)


class FollowUpHandoverRequest(BaseModel):
    """フォローアップの引継ぎ先店舗での新規実施記録の作成要求。"""

    model_config = ConfigDict(extra="forbid")

    source_event_id: str = Field(min_length=1, max_length=128)
    event_type_id: str = Field(min_length=1, max_length=128)
    occurred_at: AwareDatetime


class PatientProfileUpdateRequest(BaseModel):
    """患者詳細からの頭書き更新要求。余分な項目は拒否する。"""

    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1, strict=True)
    height_cm: Decimal | None = Field(default=None, repr=False)
    weight_kg: Decimal | None = Field(default=None, repr=False)
    address: str = Field(default="", max_length=200, repr=False)
    phone: str = Field(default="", max_length=30, repr=False)
    allergies: tuple[Annotated[str, Field(max_length=200)], ...] = Field(
        default=(), max_length=100, repr=False
    )
    adverse_reactions: tuple[Annotated[str, Field(max_length=200)], ...] = Field(
        default=(), max_length=100, repr=False
    )
    concomitant_medications: list[MedicationEntryRequest] = Field(
        default_factory=list, max_length=100
    )
    has_ongoing_precaution: bool = False


class PatientEventRequest(BaseModel):
    """患者詳細からの新規受付登録要求。患者は経路の公開参照キーで特定する。"""

    model_config = ConfigDict(extra="forbid")

    event_type_id: str = Field(min_length=1, max_length=128)
    occurred_at: AwareDatetime | None = None
    scheduled_at: AwareDatetime | None = None
    dispensed_medications: list[MedicationEntryRequest] = Field(
        default_factory=list, max_length=100
    )


class RegisterLabResultRequest(BaseModel):
    """検査値の新規登録要求。余分な項目は拒否する。"""

    model_config = ConfigDict(extra="forbid")

    item_name: str = Field(min_length=1, max_length=60)
    lab_item_name: str | None = Field(default=None, min_length=1, max_length=60)
    measured_value: Decimal = Field(repr=False)
    unit: str = Field(min_length=1, max_length=30)
    measured_on: date
    source: str = Field(min_length=1, max_length=120)


class CorrectLabResultRequest(BaseModel):
    """検査値の追記型訂正要求（物理上書き禁止）。余分な項目は拒否する。"""

    model_config = ConfigDict(extra="forbid")

    expected_revision: int = Field(ge=1, strict=True)
    item_name: str = Field(min_length=1, max_length=60)
    lab_item_name: str | None = Field(default=None, min_length=1, max_length=60)
    measured_value: Decimal = Field(repr=False)
    unit: str = Field(min_length=1, max_length=30)
    measured_on: date
    source: str = Field(min_length=1, max_length=120)
    reason: str = Field(min_length=1, max_length=500, repr=False)


class PrescriptionInquiryRequest(BaseModel):
    """処方監査に連動する疑義照会の登録要求。余分な項目は拒否する。

    日時・内容などの業務項目検証は対象解決と認可の後に行うため、ここでは型のみを受け付ける。
    """

    model_config = ConfigDict(extra="forbid")

    inquired_at: datetime
    inquiry_content: str = Field(repr=False)
    response_content: str | None = Field(default=None, repr=False)
    prescription_changed: bool = False


class RegisterPrescriptionAuditRequest(BaseModel):
    """処方監査の新規登録要求（任意の疑義照会同時連動に対応）。余分な項目は拒否する。

    日時・区分・内容などの業務項目検証は対象解決と認可の後に行うため、ここでは型のみを受け付ける。
    """

    model_config = ConfigDict(extra="forbid")

    reception_ref: str
    audited_at: datetime
    interaction_status: str
    duplication_status: str
    contraindication_status: str
    confirmation_summary: str = Field(repr=False)
    inquiry: PrescriptionInquiryRequest | None = None


class RegisterRemainingMedicationRequest(BaseModel):
    """残薬確認の新規登録要求。余分な項目は拒否する。

    確認有無・残薬有無などの組み合わせ検証は対象解決と認可の後に行うため、ここでは型のみを受け付ける。
    """

    model_config = ConfigDict(extra="forbid")

    reception_ref: str
    confirmed: bool
    has_remaining: bool | None = None
    remaining_quantity: str | None = Field(default=None, repr=False)
    reason: str | None = Field(default=None, repr=False)
    next_confirmation_plan: str | None = Field(default=None, repr=False)


def _service(request: Request) -> MedicationHistoryPort:
    service: MedicationHistoryPort = request.app.state.medication_history_service
    return service


def _nsips_import_service(request: Request) -> NsipsImportPort:
    service: NsipsImportPort = request.app.state.nsips_import_service
    return service


def _identity(actor: AuthPrincipal) -> tuple[str, str]:
    if actor.tenant_id is None:
        raise ApplicationAuthorizationError("所属法人が必要です。")
    return actor.user_id, actor.tenant_id


_Actor = Annotated[AuthPrincipal, Depends(require_tenant_user)]
_Service = Annotated[MedicationHistoryPort, Depends(_service)]
_NsipsService = Annotated[NsipsImportPort, Depends(_nsips_import_service)]
_StoreId = Annotated[str, Field(min_length=1, max_length=128)]
_EventId = Annotated[str, Field(min_length=1, max_length=128)]
_PatientRef = Annotated[str, Field(min_length=1, max_length=128)]
_SeriesId = Annotated[str, Field(min_length=1, max_length=128)]
_AuditId = Annotated[str, Field(min_length=1, max_length=128)]
_CSRF = [Depends(verify_csrf_origin)]

router = APIRouter(
    prefix="/api/tenant/medication-history",
    tags=["medication-history"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@router.get("/stores/{store_id}/daily-events")
def list_daily_events(
    store_id: _StoreId,
    actor: _Actor,
    service: _Service,
    response: Response,
    target_date: date | None = None,
    progress: DailyProgressFilter = "all",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=50),
) -> DailyCareEventsView:
    response.headers["Cache-Control"] = "private, no-store"
    return service.list_daily_events(
        *_identity(actor),
        store_id,
        target_date=target_date,
        progress=progress,
        page=page,
        page_size=page_size,
    )


@router.post("/patients/list", dependencies=_CSRF)
def list_patients(
    body: PatientListRequest, actor: _Actor, service: _Service, response: Response
) -> PatientListResultView:
    response.headers["Cache-Control"] = "private, no-store"
    return service.list_patients(
        *_identity(actor),
        PatientListInput(
            store_id=body.store_id,
            patient_query=body.patient_query,
            drug_query=body.drug_query,
            history_text_query=body.history_text_query,
            today_only=body.today_only,
            unfinalized_only=body.unfinalized_only,
            sort=body.sort,
            page=body.page,
            page_size=body.page_size,
        ),
    )


@router.post("/stores/{store_id}/patients", status_code=status.HTTP_201_CREATED, dependencies=_CSRF)
def register_patient(
    store_id: _StoreId,
    body: RegisterPatientRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> PatientIdentityView:
    response.headers["Cache-Control"] = "private, no-store"
    return service.register_patient(
        *_identity(actor),
        store_id,
        RegisterPatientInput(
            full_name=body.full_name,
            full_name_kana=body.full_name_kana,
            birth_date=body.birth_date,
            sex=body.sex,
            allergies=body.allergies,
            height_cm=body.height_cm,
            weight_kg=body.weight_kg,
            address=body.address,
            phone=body.phone,
        ),
    )


@router.post("/stores/{store_id}/patients/search", dependencies=_CSRF)
def search_patients(
    store_id: _StoreId,
    body: PatientSearchRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> PatientSearchResultView:
    response.headers["Cache-Control"] = "private, no-store"
    return service.search_patients(
        *_identity(actor),
        store_id,
        PatientSearchInput(
            query=body.query,
            birth_date=body.birth_date,
            sex=body.sex,
            scope_store_id=body.scope_store_id,
        ),
    )


@router.post("/stores/{store_id}/search/by-drug", dependencies=_CSRF)
def search_by_drug(
    store_id: _StoreId,
    body: DrugSearchRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> DrugSearchResultView:
    response.headers["Cache-Control"] = "private, no-store"
    return service.search_by_drug(
        *_identity(actor),
        store_id,
        DrugSearchInput(
            query=body.query,
            start_date=body.start_date,
            end_date=body.end_date,
            scope_store_id=body.scope_store_id,
            page=body.page,
            page_size=body.page_size,
        ),
    )


@router.post("/stores/{store_id}/patients/filter-by-status", dependencies=_CSRF)
def filter_patients_by_status(
    store_id: _StoreId,
    body: CareStatusFilterRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> CareStatusFilterResultView:
    response.headers["Cache-Control"] = "private, no-store"
    return service.filter_patients_by_status(
        *_identity(actor),
        store_id,
        CareStatusFilterInput(
            statuses=body.statuses,
            scope_store_id=body.scope_store_id,
            page=body.page,
            page_size=body.page_size,
        ),
    )


@router.post("/stores/{store_id}/search/by-text", dependencies=_CSRF)
def search_by_text(
    store_id: _StoreId,
    body: TextSearchRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> TextSearchResultView:
    response.headers["Cache-Control"] = "private, no-store"
    return service.search_by_text(
        *_identity(actor),
        store_id,
        TextSearchInput(
            query=body.query,
            start_date=body.start_date,
            end_date=body.end_date,
            author_id=body.author_id,
            scope_store_id=body.scope_store_id,
            event_type_id=body.event_type_id,
            page=body.page,
            page_size=body.page_size,
        ),
    )


@router.post("/stores/{store_id}/patient-history", dependencies=_CSRF)
def read_patient(
    store_id: _StoreId,
    body: PatientHistoryRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> PatientHistoryView:
    response.headers["Cache-Control"] = "private, no-store"
    return service.read_patient(*_identity(actor), store_id, body.patient_id)


@router.get("/stores/{store_id}/patients/{patient_ref}")
def get_patient_detail(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    actor: _Actor,
    service: _Service,
    response: Response,
    reception_ref: str | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=50),
) -> PatientDetailView:
    response.headers["Cache-Control"] = "private, no-store"
    return service.get_patient_detail(
        *_identity(actor),
        store_id,
        patient_ref,
        reception_ref=reception_ref,
        page=page,
        page_size=page_size,
    )


@router.get("/stores/{store_id}/patients/{patient_ref}/prescription-matrix")
def get_patient_prescription_matrix(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    actor: _Actor,
    service: _Service,
    response: Response,
    offset: int = Query(default=0, ge=0),
) -> PrescriptionMatrixView:
    """過去処方マトリクスの集約取得エンドポイント（閲覧専用・最大3列）。"""
    response.headers["Cache-Control"] = "private, no-store"
    return service.get_patient_prescription_matrix(
        *_identity(actor), store_id, patient_ref, offset=offset
    )


@router.get("/stores/{store_id}/patients/{patient_ref}/medication-usage-history")
def get_patient_medication_usage_history(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    actor: _Actor,
    service: _Service,
    response: Response,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=50),
) -> MedicationUsageHistoryView:
    """使用薬剤履歴の集約取得エンドポイント（閲覧専用）。"""
    response.headers["Cache-Control"] = "private, no-store"
    return service.get_patient_medication_usage_history(
        *_identity(actor),
        store_id,
        patient_ref,
        page=page,
        page_size=page_size,
    )


@router.get("/stores/{store_id}/patients/{patient_ref}/lab-results")
def list_patient_lab_results(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    actor: _Actor,
    service: _Service,
    response: Response,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=50),
) -> LabResultListView:
    """検査値履歴の取得エンドポイント（閲覧可能店舗横断・有効値のみ）。"""
    response.headers["Cache-Control"] = "private, no-store"
    return service.list_patient_lab_results(
        *_identity(actor),
        store_id,
        patient_ref,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/stores/{store_id}/patients/{patient_ref}/lab-results",
    status_code=status.HTTP_201_CREATED,
    dependencies=_CSRF,
)
def register_patient_lab_result(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    body: RegisterLabResultRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> LabResultItemView:
    """検査値の新規登録エンドポイント（記載権限必須・未来検査日422・重複409）。"""
    response.headers["Cache-Control"] = "private, no-store"
    return service.register_patient_lab_result(
        *_identity(actor),
        store_id,
        patient_ref,
        RegisterLabResultInput(
            item_name=body.item_name,
            lab_item_name=body.lab_item_name,
            measured_value=body.measured_value,
            unit=body.unit,
            measured_on=body.measured_on,
            source=body.source,
        ),
    )


@router.post(
    "/stores/{store_id}/patients/{patient_ref}/lab-results/{series_id}/corrections",
    status_code=status.HTTP_201_CREATED,
    dependencies=_CSRF,
)
def correct_patient_lab_result(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    series_id: _SeriesId,
    body: CorrectLabResultRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> LabResultItemView:
    """検査値の追記型訂正エンドポイント（物理上書き禁止・記録元店舗のみ）。"""
    response.headers["Cache-Control"] = "private, no-store"
    return service.correct_patient_lab_result(
        *_identity(actor),
        store_id,
        patient_ref,
        series_id,
        CorrectLabResultInput(
            expected_revision=body.expected_revision,
            item_name=body.item_name,
            lab_item_name=body.lab_item_name,
            measured_value=body.measured_value,
            unit=body.unit,
            measured_on=body.measured_on,
            source=body.source,
            reason=body.reason,
        ),
    )


@router.get("/stores/{store_id}/patients/{patient_ref}/prescription-audits")
def list_patient_prescription_audits(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    actor: _Actor,
    service: _Service,
    response: Response,
    page: int = Query(default=1, ge=1),
    # 上限なしの十進文字列を整数変換せずに受け付ける（4300桁超えでも拒否しない）。
    page_size: str = Query(default="50", pattern=r"^[0-9]+$"),
) -> PrescriptionAuditListView:
    """処方監査履歴の取得エンドポイント（閲覧可能店舗横断・上限なしページング）。"""
    response.headers["Cache-Control"] = "private, no-store"
    return service.list_patient_prescription_audits(
        *_identity(actor),
        store_id,
        patient_ref,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/stores/{store_id}/patients/{patient_ref}/prescription-audits",
    status_code=status.HTTP_201_CREATED,
    dependencies=_CSRF,
)
def register_patient_prescription_audit(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    body: RegisterPrescriptionAuditRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> PrescriptionAuditItemView:
    """処方監査の新規登録エンドポイント（記載権限必須・未来日時422・同一受付重複409）。"""
    response.headers["Cache-Control"] = "private, no-store"
    return service.register_patient_prescription_audit(
        *_identity(actor),
        store_id,
        patient_ref,
        RegisterPrescriptionAuditInput(
            reception_ref=body.reception_ref,
            audited_at=body.audited_at,
            interaction_status=body.interaction_status,
            duplication_status=body.duplication_status,
            contraindication_status=body.contraindication_status,
            confirmation_summary=body.confirmation_summary,
            inquiry=(
                PrescriptionInquiryInput(
                    inquired_at=body.inquiry.inquired_at,
                    inquiry_content=body.inquiry.inquiry_content,
                    response_content=body.inquiry.response_content,
                    prescription_changed=body.inquiry.prescription_changed,
                )
                if body.inquiry is not None
                else None
            ),
        ),
    )


@router.get("/stores/{store_id}/patients/{patient_ref}/remaining-medications")
def list_patient_remaining_medications(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    actor: _Actor,
    service: _Service,
    response: Response,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=50),
) -> RemainingMedicationListView:
    """残薬確認履歴の取得エンドポイント（閲覧可能店舗横断・1ページ最大50件）。"""
    response.headers["Cache-Control"] = "private, no-store"
    return service.list_patient_remaining_medications(
        *_identity(actor),
        store_id,
        patient_ref,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/stores/{store_id}/patients/{patient_ref}/remaining-medications",
    status_code=status.HTTP_201_CREATED,
    dependencies=_CSRF,
)
def register_patient_remaining_medication(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    body: RegisterRemainingMedicationRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> RemainingMedicationItemView:
    """残薬確認の新規登録エンドポイント（記載権限必須・未来受付422・同一受付重複409）。"""
    response.headers["Cache-Control"] = "private, no-store"
    return service.register_patient_remaining_medication(
        *_identity(actor),
        store_id,
        patient_ref,
        RegisterRemainingMedicationInput(
            reception_ref=body.reception_ref,
            confirmed=body.confirmed,
            has_remaining=body.has_remaining,
            remaining_quantity=body.remaining_quantity,
            reason=body.reason,
            next_confirmation_plan=body.next_confirmation_plan,
        ),
    )


@router.post(
    "/stores/{store_id}/patients/{patient_ref}/prescription-audits/{audit_id}/inquiries",
    status_code=status.HTTP_201_CREATED,
    dependencies=_CSRF,
)
def record_patient_prescription_inquiry(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    audit_id: _AuditId,
    body: PrescriptionInquiryRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> PrescriptionInquiryItemView:
    """処方監査に連動する疑義照会の登録エンドポイント（記載権限必須・記録元店舗のみ）。"""
    response.headers["Cache-Control"] = "private, no-store"
    return service.record_patient_prescription_inquiry(
        *_identity(actor),
        store_id,
        patient_ref,
        audit_id,
        PrescriptionInquiryInput(
            inquired_at=body.inquired_at,
            inquiry_content=body.inquiry_content,
            response_content=body.response_content,
            prescription_changed=body.prescription_changed,
        ),
    )


@router.put("/stores/{store_id}/patients/{patient_ref}/profile", dependencies=_CSRF)
def update_patient_profile(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    body: PatientProfileUpdateRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> PatientDetailProfileView:
    response.headers["Cache-Control"] = "private, no-store"
    return service.update_patient_profile(
        *_identity(actor),
        store_id,
        patient_ref,
        UpdatePatientProfileInput(
            version=body.version,
            height_cm=body.height_cm,
            weight_kg=body.weight_kg,
            address=body.address,
            phone=body.phone,
            allergies=body.allergies,
            adverse_reactions=body.adverse_reactions,
            concomitant_medications=tuple(
                MedicationEntryInput(
                    brand_name=item.brand_name,
                    generic_name=item.generic_name,
                    ingredient_name=item.ingredient_name,
                )
                for item in body.concomitant_medications
            ),
            has_ongoing_precaution=body.has_ongoing_precaution,
        ),
    )


@router.post(
    "/stores/{store_id}/patients/{patient_ref}/events",
    status_code=status.HTTP_201_CREATED,
    dependencies=_CSRF,
)
def create_patient_event(
    store_id: _StoreId,
    patient_ref: _PatientRef,
    body: PatientEventRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> EventView:
    response.headers["Cache-Control"] = "private, no-store"
    return service.create_patient_event(
        *_identity(actor),
        store_id,
        patient_ref,
        PatientEventInput(
            event_type_id=body.event_type_id,
            occurred_at=body.occurred_at,
            scheduled_at=body.scheduled_at,
            dispensed_medications=tuple(
                MedicationEntryInput(
                    brand_name=item.brand_name,
                    generic_name=item.generic_name,
                    ingredient_name=item.ingredient_name,
                )
                for item in body.dispensed_medications
            ),
        ),
    )


@router.post("/stores/{store_id}/events", status_code=status.HTTP_201_CREATED, dependencies=_CSRF)
def create_event(
    store_id: _StoreId, body: EventRequest, actor: _Actor, service: _Service
) -> EventVersion:
    return service.create_event(
        *_identity(actor),
        store_id,
        NewEventInput(
            body.patient_id,
            body.event_type_id,
            body.occurred_at,
            body.scheduled_at,
            tuple(
                MedicationEntryInput(
                    brand_name=item.brand_name,
                    generic_name=item.generic_name,
                    ingredient_name=item.ingredient_name,
                )
                for item in body.dispensed_medications
            ),
        ),
    )


@router.post("/stores/{store_id}/nsips-import", status_code=201, dependencies=_CSRF)
async def import_reception(
    store_id: _StoreId,
    body: NsipsIngestRequest,
    request: Request,
    actor: _Actor,
    service: _NsipsService,
    response: Response,
) -> NsipsIngestResponse:
    raw_bytes = await request.body()
    if len(raw_bytes) > 5_000_000:
        raise ApplicationValidationError("NSIPS受付データのサイズが上限を超えています。")
    raw_payload = raw_bytes.decode("utf-8")

    def _run() -> tuple[NsipsIngestResponse, str | None]:
        res = service.import_reception(
            *_identity(actor),
            store_id,
            body.file_name,
            raw_payload,
        )
        return res, nsips_import_file_id_context.get()

    result, import_file_id = await run_in_threadpool(_run)
    if import_file_id is not None:
        response.headers["X-Nsips-Import-File-Id"] = import_file_id
    return result


class CsvImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    payload: str = Field(min_length=1, max_length=5_000_000, repr=False)
    file_name: str | None = Field(default=None, max_length=255)


@router.post("/stores/{store_id}/nsips-csv-import", dependencies=_CSRF)
def import_csv_reception(
    store_id: _StoreId,
    body: CsvImportRequest,
    actor: _Actor,
    service: _NsipsService,
    response: Response,
) -> NsipsCsvImportView:
    result = service.import_csv_reception(
        *_identity(actor),
        store_id,
        body.payload,
        file_name=body.file_name,
    )
    import_file_id = nsips_import_file_id_context.get()
    if import_file_id is not None:
        response.headers["X-Nsips-Import-File-Id"] = import_file_id
    return result


@router.get("/stores/{store_id}/nsips-imports/{import_file_id}")
def get_nsips_import_file(
    store_id: _StoreId,
    import_file_id: _EventId,
    actor: _Actor,
    service: _NsipsService,
    response: Response,
) -> NsipsImportFileView:
    """NSIPS 取込台帳の単件詳細を返す（権限ありのみ・キャッシュ禁止）。"""
    response.headers["Cache-Control"] = "private, no-store"
    return service.get_nsips_import_file(*_identity(actor), store_id, import_file_id)


@router.post("/stores/{store_id}/nsips-imports/{import_file_id}/reprocess", dependencies=_CSRF)
def reprocess_nsips_import_file(
    store_id: _StoreId,
    import_file_id: _EventId,
    actor: _Actor,
    service: _NsipsService,
) -> NsipsImportFileView:
    """失敗した取込を保存済みの生データから再処理する。"""
    return service.reprocess_nsips_import_file(*_identity(actor), store_id, import_file_id)


@router.put("/stores/{store_id}/events/{event_id}/draft", dependencies=_CSRF)
def record_draft(
    store_id: _StoreId, event_id: _EventId, body: DraftRequest, actor: _Actor, service: _Service
) -> EventVersion:
    return service.record_draft(
        *_identity(actor),
        store_id,
        event_id,
        DraftInput(
            body.version,
            body.entries,
            on_behalf_of_user_id=body.on_behalf_of_user_id,
            occurred_at=body.occurred_at,
        ),
    )


@router.post("/stores/{store_id}/events/{event_id}/confirm", dependencies=_CSRF)
def confirm(
    store_id: _StoreId, event_id: _EventId, body: ConfirmRequest, actor: _Actor, service: _Service
) -> EventVersion:
    return service.confirm(
        *_identity(actor), store_id, event_id, body.version, body.acknowledge_missing
    )


@router.get("/settings/corporation")
def get_corporation_settings(actor: _Actor, service: _Service) -> SettingsView:
    return service.get_settings(*_identity(actor), None)


@router.put("/settings/corporation", dependencies=_CSRF)
def set_corporation_settings(
    body: SettingsRequest, actor: _Actor, service: _Service
) -> SettingsView:
    return service.set_settings(*_identity(actor), None, body.to_input())


@router.get("/settings/stores/{store_id}")
def get_store_settings(store_id: _StoreId, actor: _Actor, service: _Service) -> SettingsView:
    return service.get_settings(*_identity(actor), store_id)


@router.put("/settings/stores/{store_id}", dependencies=_CSRF)
def set_store_settings(
    store_id: _StoreId, body: SettingsRequest, actor: _Actor, service: _Service
) -> SettingsView:
    return service.set_settings(*_identity(actor), store_id, body.to_input())


@router.get("/settings/stores/{store_id}/store-settings")
def get_store_settings_screen(store_id: _StoreId, actor: _Actor, service: _Service) -> SettingsView:
    """店舗設定画面（店舗管理者＋設定変更権限のみ、法人管理者単独は不可）。"""
    return service.get_store_settings_screen(*_identity(actor), store_id)


@router.put("/settings/stores/{store_id}/store-settings", dependencies=_CSRF)
def set_store_settings_screen(
    store_id: _StoreId, body: SettingsRequest, actor: _Actor, service: _Service
) -> SettingsView:
    return service.set_store_settings_screen(*_identity(actor), store_id, body.to_input())


@router.get("/stores/{store_id}/display-settings")
def get_display_settings(
    store_id: _StoreId, actor: _Actor, service: _Service
) -> DisplaySettingsView:
    """薬歴記載画面へ反映する実効表示設定（個人＞店舗＞法人＞既定）。"""
    return service.get_display_settings(*_identity(actor), store_id)


@router.post("/settings/event-types", status_code=status.HTTP_201_CREATED, dependencies=_CSRF)
def add_event_type(body: EventTypeRequest, actor: _Actor, service: _Service) -> EventTypeView:
    return service.add_event_type(*_identity(actor), body.name)


@router.post(
    "/settings/event-types/{event_type_id}/stop",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=_CSRF,
)
def stop_event_type(event_type_id: _EventId, actor: _Actor, service: _Service) -> None:
    service.stop_event_type(*_identity(actor), event_type_id)


@router.get("/stores/{store_id}/event-types")
def list_store_event_types(
    store_id: _StoreId,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> list[EventTypeView]:
    response.headers["Cache-Control"] = "private, no-store"
    return list(service.list_store_event_types(*_identity(actor), store_id))


@router.get("/settings/personal")
def get_personal_settings(actor: _Actor, service: _Service) -> PersonalSettingsView:
    return service.get_personal(*_identity(actor))


@router.put("/settings/personal", dependencies=_CSRF)
def set_personal_settings(
    body: PersonalSettingsRequest, actor: _Actor, service: _Service
) -> PersonalSettingsView:
    return service.set_personal(*_identity(actor), body.history_order)


@router.put("/settings/personal/footer", dependencies=_CSRF)
def set_personal_footer(
    body: PersonalFooterRequest, actor: _Actor, service: _Service
) -> PersonalSettingsView:
    return service.set_personal_footer(
        *_identity(actor),
        tuple(FooterItemView(i.key, i.visible) for i in body.footer_display)
        if body.footer_display is not None
        else None,
    )


@router.post(
    "/stores/{store_id}/events/{event_id}/revisions",
    status_code=status.HTTP_201_CREATED,
    dependencies=_CSRF,
)
def create_revision(
    store_id: _StoreId, event_id: _EventId, body: RevisionRequest, actor: _Actor, service: _Service
) -> RevisionView:
    return service.create_revision(
        *_identity(actor),
        store_id,
        event_id,
        RevisionInput(body.kind, body.entries, body.reason, body.base_version),
    )


@router.post(
    "/stores/{store_id}/events/{event_id}/revisions/{revision_id}/confirm", dependencies=_CSRF
)
def confirm_revision(
    store_id: _StoreId,
    event_id: _EventId,
    revision_id: _EventId,
    actor: _Actor,
    service: _Service,
) -> RevisionView:
    return service.confirm_revision(*_identity(actor), store_id, event_id, revision_id)


@router.get("/stores/{store_id}/events/{event_id}/revisions")
def list_revisions(
    store_id: _StoreId, event_id: _EventId, actor: _Actor, service: _Service
) -> list[RevisionView]:
    return list(service.list_revisions(*_identity(actor), store_id, event_id))


@router.post("/stores/{store_id}/events/{event_id}/nsips-change", dependencies=_CSRF)
def record_nsips_change(
    store_id: _StoreId,
    event_id: _EventId,
    body: NsipsChangeRequest,
    actor: _Actor,
    service: _Service,
) -> NsipsStateView:
    return service.record_nsips_change(
        *_identity(actor),
        store_id,
        event_id,
        NsipsChangeInput(body.receipt_version, body.base_version),
    )


@router.post("/stores/{store_id}/events/{event_id}/nsips-recomplete", dependencies=_CSRF)
def reconfirm_nsips_difference(
    store_id: _StoreId,
    event_id: _EventId,
    body: NsipsRecompleteRequest,
    actor: _Actor,
    service: _Service,
) -> NsipsStateView:
    return service.reconfirm_nsips_difference(
        *_identity(actor),
        store_id,
        event_id,
        NsipsRecompleteInput(body.receipt_version, body.base_version),
    )


@router.post(
    "/stores/{store_id}/event-links", status_code=status.HTTP_201_CREATED, dependencies=_CSRF
)
def register_event_link(
    store_id: _StoreId, body: EventLinkRequest, actor: _Actor, service: _Service
) -> EventLinkView:
    return service.register_event_link(
        *_identity(actor),
        store_id,
        EventLinkInput(body.source_event_id, body.target_event_id, body.relation_type),
    )


@router.get("/stores/{store_id}/events/{event_id}/event-links")
def list_event_links(
    store_id: _StoreId, event_id: _EventId, actor: _Actor, service: _Service
) -> list[EventLinkView]:
    return list(service.list_event_links(*_identity(actor), store_id, event_id))


@router.post(
    "/stores/{store_id}/follow-up-handovers",
    status_code=status.HTTP_201_CREATED,
    dependencies=_CSRF,
)
def handover_follow_up(
    store_id: _StoreId, body: FollowUpHandoverRequest, actor: _Actor, service: _Service
) -> FollowUpHandoverView:
    return service.handover_follow_up(
        *_identity(actor),
        store_id,
        FollowUpHandoverInput(body.source_event_id, store_id, body.event_type_id, body.occurred_at),
    )
