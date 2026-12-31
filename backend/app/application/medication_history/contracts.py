"""薬歴と設定の公開入出力。"""

from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Protocol

type NsipsPolicy = Literal["reopen", "keep_completed"]

# 取込応答ヘッダ X-Nsips-Import-File-Id 用に service が設定する台帳ID（リクエスト単位）。
nsips_import_file_id_context: ContextVar[str | None] = ContextVar(
    "nsips_import_file_id", default=None
)
type NsipsOperationLiteral = Literal["register", "update", "delete", "bulk"]
type NsipsImportStatusLiteral = Literal["received", "applied", "failed"]
type PersonalOrder = Literal["newest_first", "oldest_first"]
type PatientSexLiteral = Literal["male", "female", "unknown"]
type PatientListSort = Literal["recent_visit_desc", "name_asc", "patient_id_asc"]
type DailyProgressLiteral = Literal["unstarted", "draft", "confirmed", "reopen_pending"]
type DailyProgressFilter = Literal["all", "unstarted", "draft", "confirmed", "reopen_pending"]
type ReferenceTimeKind = Literal["occurred", "scheduled"]
type DrugMatchCategoryLiteral = Literal[
    "dispensed",
    "note_concomitant_otc",
    "profile_concomitant",
]
type MedicationUsageCategoryLiteral = Literal["dispensed", "concomitant", "otc"]
type MedicationUsageSourceLiteral = Literal["dispensed", "profile_snapshot", "note"]


@dataclass(frozen=True, slots=True)
class MedicationEntryInput:
    brand_name: str = ""
    generic_name: str = ""
    ingredient_name: str = ""


@dataclass(frozen=True, slots=True)
class MedicationEntryView:
    brand_name: str
    generic_name: str
    ingredient_name: str
    drug_code: str = ""
    dosage: str = ""
    dose_per_time: str = ""
    frequency_per_day: str = ""
    days: str = ""
    dispensed_quantity: str = ""


type FooterKey = Literal[
    "timeline",
    "summary",
    "inquiry",
    "prescription_matrix",
    "medication_usage_history",
    "lab_result",
    "prescription_audit",
    "remaining_medication",
]


@dataclass(frozen=True, slots=True)
class LabItemView:
    name: str
    unit: str
    low: str
    high: str


@dataclass(frozen=True, slots=True)
class StoreMastersView:
    lab_items: tuple[LabItemView, ...]
    questionnaire_items: tuple[str, ...]
    current_entry_fields: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class FooterItemView:
    key: FooterKey
    visible: bool


@dataclass(frozen=True, slots=True)
class SettingsInput:
    version: str | None
    checklists: dict[str, tuple[str, ...]]
    nsips_change_policy: NsipsPolicy | None
    masters: StoreMastersView | None = None
    footer_display: tuple[FooterItemView, ...] | None = None


@dataclass(frozen=True, slots=True)
class DisplaySettingsView:
    """薬歴記載画面へ反映する実効表示設定（個人＞店舗＞法人＞既定）。"""

    footer_display: tuple[FooterItemView, ...]
    footer_source: Literal["personal", "store", "corporation", "default"]
    masters: StoreMastersView


@dataclass(frozen=True, slots=True)
class EventTypeView:
    id: str
    name: str
    custom: bool
    active: bool


@dataclass(frozen=True, slots=True)
class SettingsView:
    local: SettingsInput
    inherited: SettingsInput | None
    event_types: tuple[EventTypeView, ...]


@dataclass(frozen=True, slots=True)
class ResolvedSettingsView:
    corporation_version: str | None
    store_version: str | None
    checklist: tuple[str, ...]
    nsips_change_policy: NsipsPolicy


@dataclass(frozen=True, slots=True)
class NewEventInput:
    patient_id: str
    event_type_id: str
    occurred_at: datetime | None = None
    scheduled_at: datetime | None = None
    dispensed_medications: tuple[MedicationEntryInput, ...] = ()


@dataclass(frozen=True, slots=True)
class DraftInput:
    version: int
    entries: dict[str, str] = field(repr=False)
    on_behalf_of_user_id: str | None = None
    occurred_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class EventVersion:
    id: str
    version: int


@dataclass(frozen=True, slots=True)
class NsipsCsvReceiptResult:
    receipt_id: str
    event_id: str
    version: int
    public_ref: str
    patient_id: str
    created_patient: bool
    applied: str


@dataclass(frozen=True, slots=True)
class NsipsCsvImportView:
    results: tuple[NsipsCsvReceiptResult, ...]


@dataclass(frozen=True, slots=True)
class NsipsImportFileView:
    """NSIPS 取込台帳 1 件の公開ビュー（生データは閲覧権限ありのみへ返却する）。"""

    id: str
    store_id: str
    file_name: str
    file_id: str
    operation: NsipsOperationLiteral
    status: NsipsImportStatusLiteral
    received_at: datetime
    raw_payload: str = field(repr=False)
    target_event_id: str | None
    target_event_ids: tuple[str, ...]
    processed_at: datetime | None
    failure_reason: str | None
    retention_until: datetime | None


@dataclass(frozen=True, slots=True)
class PatientIdentityView:
    """内部患者IDおよびレセコン患者番号を含まない共通患者識別情報。"""

    full_name: str
    full_name_kana: str
    birth_date: date | None
    age: int | None
    sex: PatientSexLiteral
    last_visit_date: date | None
    public_ref: str = ""


@dataclass(frozen=True, slots=True)
class ClinicalProfileSnapshotView:
    allergies: tuple[str, ...] = field(repr=False)
    adverse_reactions: tuple[str, ...] = field(repr=False)
    concomitant_medications: tuple[MedicationEntryView, ...] = field(repr=False)
    has_ongoing_precaution: bool
    captured_at: datetime


@dataclass(frozen=True, slots=True)
class EventView:
    id: str
    store_id: str
    event_type_id: str
    event_type_name: str
    occurred_at: datetime
    version: int
    settings: ResolvedSettingsView
    draft: dict[str, str] | None = field(repr=False)
    author_id: str | None
    confirmed_by: str | None
    confirmed_at: datetime | None
    draft_on_behalf_of_user_id: str | None = None
    nsips_receipt_version: int | None = None
    reopen_pending: bool = False
    nsips_change_visible: bool = False
    public_ref: str = ""
    store_name: str = ""
    scheduled_at: datetime | None = None
    progress_status: DailyProgressLiteral = "unstarted"
    is_future_scheduled: bool = False
    dispensed_medications: tuple[MedicationEntryView, ...] = ()
    clinical_profile_snapshot: ClinicalProfileSnapshotView | None = field(default=None, repr=False)
    effective_entries: dict[str, str] | None = field(default=None, repr=False)
    has_confirmed_revisions: bool = False


@dataclass(frozen=True, slots=True)
class PatientHistoryView:
    allergies: tuple[str, ...] = field(repr=False)
    adverse_reactions: tuple[str, ...] = field(repr=False)
    events: tuple[EventView, ...] = field(repr=False)
    patient: PatientIdentityView | None = field(default=None, repr=False)
    concomitant_medications: tuple[MedicationEntryView, ...] = field(default=(), repr=False)
    history_order: PersonalOrder = "newest_first"
    has_ongoing_precaution: bool = False


@dataclass(frozen=True, slots=True)
class DailyCareEventItemView:
    """日別患者一覧の 1 行（1 イベント）を表す公開ビュー。"""

    event_id: str
    patient_id: str
    store_id: str
    store_name: str
    event_type_id: str
    event_type_name: str
    reference_at: datetime
    reference_time_kind: ReferenceTimeKind
    created_at: datetime
    progress_status: DailyProgressLiteral
    is_future_scheduled: bool
    has_previous_precaution: bool
    patient: PatientIdentityView = field(repr=False)


@dataclass(frozen=True, slots=True)
class DailyCareEventsView:
    """日別患者一覧（ページング付き）の公開ビュー。"""

    target_date: date
    is_future_date: bool
    total_count: int
    page: int
    page_size: int
    has_next: bool
    items: tuple[DailyCareEventItemView, ...] = field(repr=False)


@dataclass(frozen=True, slots=True)
class PatientSearchInput:
    """患者氏名検索の入力条件。"""

    query: str = field(repr=False)
    birth_date: date | None = None
    sex: PatientSexLiteral | None = None
    scope_store_id: str | None = None


@dataclass(frozen=True, slots=True)
class PatientSearchItemView:
    """患者氏名検索結果の 1 候補。patient_id は内部 API 呼び出し専用とし UI には表示しない。"""

    patient_id: str = field(repr=False)
    patient: PatientIdentityView = field(repr=False)
    latest_event_at: datetime | None = None
    latest_store_name: str = ""


@dataclass(frozen=True, slots=True)
class PatientSearchResultView:
    """患者氏名検索の応答（先頭 50 件・超過フラグ付き）。"""

    total_count: int
    has_more: bool
    items: tuple[PatientSearchItemView, ...] = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class PatientListInput:
    store_id: str | None = None
    patient_query: str = field(default="", repr=False)
    drug_query: str = field(default="", repr=False)
    history_text_query: str = field(default="", repr=False)
    today_only: bool = False
    unfinalized_only: bool = False
    sort: PatientListSort = "recent_visit_desc"
    page: int = 1
    page_size: int = 50


@dataclass(frozen=True, slots=True)
class PatientListItemView:
    patient_id: str = field(repr=False)
    patient: PatientIdentityView = field(repr=False)
    last_event_at: datetime | None
    previous_event_at: datetime | None
    own_store_record_count: int
    has_unfinalized_entry: bool
    has_allergy_info: bool
    has_remaining_medication_note: bool
    has_ongoing_precaution: bool


@dataclass(frozen=True, slots=True)
class PatientListResultView:
    total_count: int
    page: int
    page_size: int
    has_next: bool
    max_limit_reached: bool
    items: tuple[PatientListItemView, ...] = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class RegisterPatientInput:
    full_name: str = field(repr=False)
    full_name_kana: str = field(repr=False)
    birth_date: date | None = field(repr=False)
    sex: PatientSexLiteral
    allergies: tuple[str, ...] = field(repr=False)
    height_cm: Decimal | None = None
    weight_kg: Decimal | None = None
    address: str = ""
    phone: str = ""


@dataclass(frozen=True, slots=True)
class PatientDetailProfileView:
    """患者詳細画面の左カラムに表示する患者頭書き。禁止識別子は含まない。"""

    public_ref: str
    full_name: str
    full_name_kana: str
    birth_date: date | None
    age: int | None
    sex: PatientSexLiteral
    last_visit_date: date | None
    height_cm: str | None = None
    weight_kg: str | None = None
    address: str = ""
    phone: str = ""
    allergies: tuple[str, ...] = field(default=(), repr=False)
    adverse_reactions: tuple[str, ...] = field(default=(), repr=False)
    concomitant_medications: tuple[MedicationEntryView, ...] = field(default=(), repr=False)
    has_ongoing_precaution: bool = False
    version: int = 1


@dataclass(frozen=True, slots=True)
class PatientDetailView:
    """患者詳細の取得応答（プロフィール・選択中受付・履歴ページ）。"""

    profile: PatientDetailProfileView
    latest_event_ref: str | None
    selected_event: EventView | None
    is_viewing_past_reception: bool
    events: tuple[EventView, ...] = field(repr=False)
    total_count: int = 0
    page: int = 1
    page_size: int = 50
    has_next: bool = False
    history_order: PersonalOrder = "newest_first"


@dataclass(frozen=True, slots=True)
class PrescriptionMatrixColumnView:
    """過去処方マトリクスの1列（1確定済み実績イベント）。"""

    event_ref: str
    prescription_date: date
    occurred_at: datetime
    store_id: str
    store_name: str
    event_type_name: str


@dataclass(frozen=True, slots=True)
class PrescriptionMatrixCellView:
    """過去処方マトリクスの1セル（処方がある場合の用量・日数）。"""

    dosage: str
    dose_per_time: str
    frequency_per_day: str
    days: str


@dataclass(frozen=True, slots=True)
class PrescriptionMatrixRowView:
    """過去処方マトリクスの1行（同一表示名で集約した薬剤）。"""

    medication_name: str
    cells: tuple[PrescriptionMatrixCellView | None, ...]


@dataclass(frozen=True, slots=True)
class PrescriptionMatrixView:
    """過去処方マトリクスの集約応答（閲覧可能店舗横断・直近最大50列）。"""

    patient_ref: str
    columns: tuple[PrescriptionMatrixColumnView, ...]
    rows: tuple[PrescriptionMatrixRowView, ...]
    total_confirmed_count: int
    has_more: bool


@dataclass(frozen=True, slots=True)
class MedicationUsageHistoryItemView:
    """使用薬剤履歴の1行（薬剤1項目または薬歴併用薬・OTC欄1欄）。"""

    event_ref: str
    recorded_date: date
    occurred_at: datetime
    store_id: str
    store_name: str
    event_type_name: str
    category: MedicationUsageCategoryLiteral
    source: MedicationUsageSourceLiteral
    medication_name: str
    note_field_name: str = ""
    dosage: str = ""
    dose_per_time: str = ""
    frequency_per_day: str = ""
    days: str = ""


@dataclass(frozen=True, slots=True)
class MedicationUsageHistoryView:
    """使用薬剤履歴の集約応答（閲覧可能店舗横断・項目単位ページング）。"""

    patient_ref: str
    items: tuple[MedicationUsageHistoryItemView, ...]
    total_count: int
    page: int
    page_size: int
    has_next: bool


@dataclass(frozen=True, slots=True)
class RegisterLabResultInput:
    """検査値の新規登録入力。"""

    item_name: str
    measured_value: Decimal = field(repr=False)
    unit: str
    measured_on: date
    source: str
    lab_item_name: str | None = None


@dataclass(frozen=True, slots=True)
class CorrectLabResultInput:
    """検査値の追記型訂正入力（物理上書き禁止）。"""

    expected_revision: int
    item_name: str
    measured_value: Decimal = field(repr=False)
    unit: str
    measured_on: date
    source: str
    reason: str = field(repr=False)
    lab_item_name: str | None = None


@dataclass(frozen=True, slots=True)
class LabResultItemView:
    """検査値履歴の1行（有効な最新改訂のみ。禁止識別子は含まない）。"""

    id: str
    series_id: str
    revision: int
    store_id: str
    store_name: str
    item_name: str
    lab_item_name: str | None
    measured_value: str
    unit: str
    measured_on: date
    source: str
    correction_reason: str | None
    created_at: datetime
    recorded_at: datetime


@dataclass(frozen=True, slots=True)
class LabResultListView:
    """検査値履歴のページング応答（閲覧可能店舗横断・有効値のみ）。"""

    patient_ref: str
    items: tuple[LabResultItemView, ...]
    total_count: int
    page: int
    page_size: int
    has_next: bool


type AuditCheckStatusLiteral = Literal["no_issue", "needs_caution", "concern"]


@dataclass(frozen=True, slots=True)
class PrescriptionInquiryInput:
    """処方監査に連動する疑義照会の登録入力。"""

    inquired_at: datetime
    inquiry_content: str = field(repr=False)
    response_content: str | None = field(default=None, repr=False)
    prescription_changed: bool = False


@dataclass(frozen=True, slots=True)
class RegisterPrescriptionAuditInput:
    """受付に対する処方監査の新規登録入力（任意の初回疑義照会同時連動に対応）。

    確認結果の区分は対象解決と認可の後にサービスで検証するため文字列で受け付ける。
    """

    reception_ref: str
    audited_at: datetime
    interaction_status: str
    duplication_status: str
    contraindication_status: str
    confirmation_summary: str = field(repr=False)
    inquiry: PrescriptionInquiryInput | None = None


@dataclass(frozen=True, slots=True)
class PrescriptionInquiryItemView:
    """処方監査に連動する疑義照会の公開ビュー（禁止識別子は含まない）。"""

    id: str
    audit_id: str
    inquired_at: datetime
    inquiry_content: str = field(repr=False)
    response_content: str | None = field(repr=False)
    prescription_changed: bool
    recorded_at: datetime


@dataclass(frozen=True, slots=True)
class PrescriptionAuditItemView:
    """処方監査履歴の 1 行（確認内容・監査日・記録店舗・連動照会。禁止識別子は含まない）。"""

    id: str
    reception_ref: str
    store_id: str
    store_name: str
    audited_at: datetime
    interaction_status: AuditCheckStatusLiteral
    duplication_status: AuditCheckStatusLiteral
    contraindication_status: AuditCheckStatusLiteral
    confirmation_summary: str = field(repr=False)
    recorded_at: datetime
    inquiries: tuple[PrescriptionInquiryItemView, ...] = ()


@dataclass(frozen=True, slots=True)
class PrescriptionAuditListView:
    """処方監査履歴のページング応答（閲覧可能店舗横断・上限なしページサイズ）。

    page_size は安全整数範囲では数値で返し、超える場合は十進文字列で正確に返す
    （JSON 数値の丸めで要求値が失われないようにする）。
    """

    patient_ref: str
    items: tuple[PrescriptionAuditItemView, ...]
    total_count: int
    page: int
    page_size: int | str
    has_next: bool


@dataclass(frozen=True, slots=True)
class RegisterRemainingMedicationInput:
    """受付に対する残薬確認の新規登録入力。

    確認有無・残薬有無・残薬数・理由・次回確認計画の組み合わせ検証は対象解決と認可の後に行う。
    """

    reception_ref: str
    confirmed: bool
    has_remaining: bool | None = None
    remaining_quantity: str | None = field(default=None, repr=False)
    reason: str | None = field(default=None, repr=False)
    next_confirmation_plan: str | None = field(default=None, repr=False)


@dataclass(frozen=True, slots=True)
class RemainingMedicationItemView:
    """残薬確認履歴の 1 行（禁止識別子は含まない）。"""

    id: str
    reception_ref: str
    reception_at: datetime
    store_id: str
    store_name: str
    confirmed: bool
    has_remaining: bool | None
    remaining_quantity: str | None = field(repr=False)
    reason: str | None = field(repr=False)
    next_confirmation_plan: str | None = field(repr=False)
    recorded_at: datetime


@dataclass(frozen=True, slots=True)
class RemainingMedicationListView:
    """残薬確認履歴のページング応答（閲覧可能店舗横断・1ページ最大50件）。"""

    patient_ref: str
    items: tuple[RemainingMedicationItemView, ...]
    total_count: int
    page: int
    page_size: int
    has_next: bool


@dataclass(frozen=True, slots=True)
class UpdatePatientProfileInput:
    """患者頭書きの4項目と頭書き情報の更新入力（版番号必須）。"""

    version: int
    height_cm: Decimal | None = None
    weight_kg: Decimal | None = None
    address: str = ""
    phone: str = ""
    allergies: tuple[str, ...] = field(default=(), repr=False)
    adverse_reactions: tuple[str, ...] = field(default=(), repr=False)
    concomitant_medications: tuple[MedicationEntryInput, ...] = field(default=(), repr=False)
    has_ongoing_precaution: bool = False


@dataclass(frozen=True, slots=True)
class PatientEventInput:
    """患者詳細から新規受付を記録する入力。患者は公開参照キーで特定する。"""

    event_type_id: str
    occurred_at: datetime | None = None
    scheduled_at: datetime | None = None
    dispensed_medications: tuple[MedicationEntryInput, ...] = ()


@dataclass(frozen=True, slots=True)
class DrugSearchInput:
    """薬品名横断検索の入力条件。"""

    query: str = field(repr=False)
    start_date: date | None = None
    end_date: date | None = None
    scope_store_id: str | None = None
    page: int = 1
    page_size: int = 50


@dataclass(frozen=True, slots=True)
class DrugSearchItemView:
    """薬品名横断検索結果の 1 行。patient_id は内部 API 呼び出し専用とし UI には表示しない。"""

    patient_id: str = field(repr=False)
    event_id: str | None
    store_id: str | None
    store_name: str
    match_category: DrugMatchCategoryLiteral
    matched_medication_name: str
    recorded_date: date | None
    recorded_at: datetime | None
    patient: PatientIdentityView = field(repr=False)


@dataclass(frozen=True, slots=True)
class DrugSearchResultView:
    """薬品名横断検索のページング応答。"""

    start_date: date
    end_date: date
    total_count: int
    page: int
    page_size: int
    has_next: bool
    items: tuple[DrugSearchItemView, ...] = field(repr=False)


CareStatusFilterLiteral = Literal[
    "unconfirmed_today",
    "ongoing_precaution",
    "follow_up_today",
    "primary_pharmacist_consent",
    "specific_management_target",
]


@dataclass(frozen=True, slots=True)
class CareStatusFilterInput:
    """対象患者を抽出する区分と店舗・ページ条件。"""

    statuses: list[CareStatusFilterLiteral]
    scope_store_id: str | None = None
    page: int = 1
    page_size: int = 50


@dataclass(frozen=True, slots=True)
class CareStatusFilterItemView:
    """区分抽出の結果。患者 ID は詳細取得に使う。"""

    patient_id: str = field(repr=False)
    patient: PatientIdentityView = field(repr=False)
    matched_statuses: tuple[CareStatusFilterLiteral, ...]
    representative_event_id: str | None
    latest_event_at: datetime | None
    latest_store_name: str


@dataclass(frozen=True, slots=True)
class CareStatusFilterResultView:
    """区分抽出の結果とページ情報。"""

    total_count: int
    page: int
    page_size: int
    has_next: bool
    items: tuple[CareStatusFilterItemView, ...] = field(repr=False)


@dataclass(frozen=True, slots=True)
class TextSearchInput:
    """薬歴本文の検索条件。"""

    query: str = field(repr=False)
    start_date: date | None = None
    end_date: date | None = None
    author_id: str | None = None
    scope_store_id: str | None = None
    event_type_id: str | None = None
    page: int = 1
    page_size: int = 50


@dataclass(frozen=True, slots=True)
class TextSearchItemView:
    """薬歴本文の検索結果。患者 ID は詳細取得に使う。"""

    patient_id: str = field(repr=False)
    event_id: str
    store_id: str
    store_name: str
    event_type_id: str
    event_type_name: str
    record_status: Literal["draft", "confirmed", "reopen_pending"]
    recorded_at: datetime
    recorded_date: date
    matched_item: str
    excerpt: str = field(repr=False)
    patient: PatientIdentityView = field(repr=False)


@dataclass(frozen=True, slots=True)
class TextSearchResultView:
    """薬歴本文の検索結果とページ情報。"""

    total_count: int
    page: int
    page_size: int
    has_next: bool
    items: tuple[TextSearchItemView, ...] = field(repr=False)


@dataclass(frozen=True, slots=True)
class PersonalSettingsView:
    history_order: PersonalOrder
    footer_display: tuple[FooterItemView, ...] | None = None


type RevisionKindInput = Literal["addendum", "correction"]
type RelationTypeInput = Literal["related", "follow_up_source"]


@dataclass(frozen=True, slots=True)
class RevisionInput:
    kind: RevisionKindInput
    entries: dict[str, str] = field(repr=False)
    reason: str = field(repr=False)
    base_version: int = 1


@dataclass(frozen=True, slots=True)
class RevisionView:
    id: str
    event_id: str
    store_id: str
    author_id: str
    kind: RevisionKindInput
    reason: str = field(repr=False)
    before_entries: dict[str, str] = field(repr=False)
    entries: dict[str, str] = field(repr=False)
    recorded_at: datetime
    base_event_version: int = 1
    confirmed_by: str | None = None
    confirmed_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class NsipsChangeInput:
    receipt_version: int
    base_version: int


@dataclass(frozen=True, slots=True)
class NsipsRecompleteInput:
    receipt_version: int
    base_version: int


@dataclass(frozen=True, slots=True)
class NsipsStateView:
    receipt_version: int | None
    reopen_pending: bool
    change_visible: bool
    version: int


@dataclass(frozen=True, slots=True)
class EventLinkInput:
    source_event_id: str
    target_event_id: str
    relation_type: RelationTypeInput


@dataclass(frozen=True, slots=True)
class EventLinkView:
    id: str
    source_event_id: str
    target_event_id: str
    relation_type: RelationTypeInput
    registered_by: str
    registered_at: datetime


@dataclass(frozen=True, slots=True)
class FollowUpHandoverInput:
    source_event_id: str
    receiving_store_id: str
    event_type_id: str
    occurred_at: datetime


@dataclass(frozen=True, slots=True)
class FollowUpHandoverView:
    record_id: str
    source_event_id: str
    source_store_id: str
    receiving_store_id: str
    receiving_event_id: str


class MedicationHistoryPort(Protocol):
    def list_patients(
        self, actor_id: str, tenant_id: str, data: PatientListInput
    ) -> PatientListResultView: ...
    def register_patient(
        self, actor_id: str, tenant_id: str, store_id: str, data: RegisterPatientInput
    ) -> PatientIdentityView: ...

    def list_daily_events(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        *,
        target_date: date | None = None,
        progress: DailyProgressFilter = "all",
        page: int = 1,
        page_size: int = 50,
    ) -> DailyCareEventsView: ...
    def search_patients(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        data: PatientSearchInput,
    ) -> PatientSearchResultView: ...
    def search_by_drug(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        data: DrugSearchInput,
    ) -> DrugSearchResultView: ...

    def filter_patients_by_status(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        data: CareStatusFilterInput,
    ) -> CareStatusFilterResultView: ...

    def search_by_text(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        data: TextSearchInput,
    ) -> TextSearchResultView: ...
    def read_patient(
        self, actor_id: str, tenant_id: str, store_id: str, patient_id: str
    ) -> PatientHistoryView: ...
    def get_patient_detail(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        reception_ref: str | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> PatientDetailView: ...
    def get_patient_prescription_matrix(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
    ) -> PrescriptionMatrixView: ...
    def get_patient_medication_usage_history(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        page: int = 1,
        page_size: int = 50,
    ) -> MedicationUsageHistoryView: ...
    def list_patient_lab_results(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        page: int = 1,
        page_size: int = 50,
    ) -> LabResultListView: ...
    def register_patient_lab_result(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        data: RegisterLabResultInput,
    ) -> LabResultItemView: ...
    def correct_patient_lab_result(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        series_id: str,
        data: CorrectLabResultInput,
    ) -> LabResultItemView: ...
    def list_patient_prescription_audits(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        page: int = 1,
        page_size: int | str = 50,
    ) -> PrescriptionAuditListView: ...
    def register_patient_prescription_audit(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        data: RegisterPrescriptionAuditInput,
    ) -> PrescriptionAuditItemView: ...
    def record_patient_prescription_inquiry(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        audit_id: str,
        data: PrescriptionInquiryInput,
    ) -> PrescriptionInquiryItemView: ...
    def list_patient_remaining_medications(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        page: int = 1,
        page_size: int = 50,
    ) -> RemainingMedicationListView: ...
    def register_patient_remaining_medication(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        data: RegisterRemainingMedicationInput,
    ) -> RemainingMedicationItemView: ...
    def update_patient_profile(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        data: UpdatePatientProfileInput,
    ) -> PatientDetailProfileView: ...
    def create_patient_event(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_ref: str,
        data: PatientEventInput,
    ) -> EventView: ...
    def create_event(
        self, actor_id: str, tenant_id: str, store_id: str, data: NewEventInput
    ) -> EventVersion: ...
    def import_reception(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        patient_id: str,
        payload: str,
        *,
        file_name: str | None = None,
    ) -> EventVersion: ...
    def import_csv_reception(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        payload: str,
        *,
        file_name: str | None = None,
    ) -> NsipsCsvImportView: ...
    def get_nsips_import_file(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        import_file_id: str,
    ) -> NsipsImportFileView: ...
    def reprocess_nsips_import_file(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        import_file_id: str,
        *,
        patient_id: str | None = None,
    ) -> NsipsImportFileView: ...
    def record_draft(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str, data: DraftInput
    ) -> EventVersion: ...
    def confirm(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        event_id: str,
        version: int,
        acknowledge_missing: bool,
    ) -> EventVersion: ...

    def get_settings(self, actor_id: str, tenant_id: str, store_id: str | None) -> SettingsView: ...
    def set_settings(
        self, actor_id: str, tenant_id: str, store_id: str | None, data: SettingsInput
    ) -> SettingsView: ...
    def add_event_type(self, actor_id: str, tenant_id: str, name: str) -> EventTypeView: ...
    def stop_event_type(self, actor_id: str, tenant_id: str, event_type_id: str) -> None: ...
    def list_store_event_types(
        self, actor_id: str, tenant_id: str, store_id: str
    ) -> tuple[EventTypeView, ...]: ...

    def get_store_settings_screen(
        self, actor_id: str, tenant_id: str, store_id: str
    ) -> SettingsView: ...
    def set_store_settings_screen(
        self, actor_id: str, tenant_id: str, store_id: str, data: SettingsInput
    ) -> SettingsView: ...
    def get_display_settings(
        self, actor_id: str, tenant_id: str, store_id: str
    ) -> DisplaySettingsView: ...

    def get_personal(self, actor_id: str, tenant_id: str) -> PersonalSettingsView: ...
    def set_personal(
        self, actor_id: str, tenant_id: str, order: PersonalOrder
    ) -> PersonalSettingsView: ...
    def set_personal_footer(
        self,
        actor_id: str,
        tenant_id: str,
        footer: tuple[FooterItemView, ...] | None,
    ) -> PersonalSettingsView: ...

    def create_revision(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str, data: RevisionInput
    ) -> RevisionView: ...
    def confirm_revision(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str, revision_id: str
    ) -> RevisionView: ...
    def list_revisions(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str
    ) -> tuple[RevisionView, ...]: ...

    def record_nsips_change(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str, data: NsipsChangeInput
    ) -> NsipsStateView: ...
    def reconfirm_nsips_difference(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        event_id: str,
        data: NsipsRecompleteInput,
    ) -> NsipsStateView: ...

    def register_event_link(
        self, actor_id: str, tenant_id: str, store_id: str, data: EventLinkInput
    ) -> EventLinkView: ...
    def list_event_links(
        self, actor_id: str, tenant_id: str, store_id: str, event_id: str
    ) -> tuple[EventLinkView, ...]: ...

    def handover_follow_up(
        self,
        actor_id: str,
        tenant_id: str,
        receiving_store_id: str,
        data: FollowUpHandoverInput,
    ) -> FollowUpHandoverView: ...
