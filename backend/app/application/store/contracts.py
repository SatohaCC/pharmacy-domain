"""店舗ユースケースの公開入出力モデルと Inbound Port。Presentation から Domain を隠蔽する。"""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal, Protocol

StoreBusinessStatusLiteral = Literal[
    "preparing",
    "preparation_cancelled",
    "open",
    "suspended",
    "closed",
]
StoreSystemInputStatusLiteral = Literal["enabled", "read_only"]
StoreChangeKindLiteral = Literal[
    "registration",
    "name_change",
    "status_change",
    "system_input_status_change",
    "corporation_change",
]


@dataclass(frozen=True, slots=True)
class RegisterStoreInput:
    """店舗登録（新規開設・過去店舗取込）コマンドの入力。"""

    name: str
    corporation_id: str
    business_status: StoreBusinessStatusLiteral = "preparing"
    system_input_status: StoreSystemInputStatusLiteral = "enabled"
    effective_from: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None
    brand_id: str | None = None


@dataclass(frozen=True, slots=True)
class RenameStoreInput:
    """店舗名称変更コマンドの入力。"""

    name: str
    effective_date: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ChangeStoreBusinessStatusInput:
    """店舗営業状態変更コマンドの入力。"""

    business_status: StoreBusinessStatusLiteral
    effective_date: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ChangeStoreSystemInputStatusInput:
    """店舗システム入力状態変更コマンドの入力。"""

    system_input_status: StoreSystemInputStatusLiteral
    effective_date: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class TransferStoreCorporationInput:
    """店舗の所属法人（開設者）切替コマンドの入力。"""

    corporation_id: str
    effective_date: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class UpdateStoreSettingsInput:
    """店舗名、営業状態、システム入力状態の変更項目。"""

    name: str | None = None
    business_status: StoreBusinessStatusLiteral | None = None
    system_input_status: StoreSystemInputStatusLiteral | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class ListStoresQuery:
    """店舗一覧取得クエリの検索条件。"""

    corporation_id: str | None = None
    business_status: StoreBusinessStatusLiteral | None = None
    query: str | None = None


@dataclass(frozen=True, slots=True)
class StoreCorporationPeriodItem:
    """店舗の所属法人（開設者）有効期間履歴の公開用読み取り結果。"""

    store_id: str
    corporation_id: str
    valid_from: date
    valid_to: date | None
    evidence: str | None
    recorded_at: datetime
    recorded_by: str | None = None


def format_pharmacy_name(brand_name: str | None, store_name: str) -> str:
    """屋号と店舗名から薬局名を組み立てる。"""
    return f"{brand_name} {store_name}" if brand_name else store_name


@dataclass(frozen=True, slots=True)
class StoreItem:
    """店舗の公開用読み取り結果。"""

    id: str
    corporation_id: str
    name: str
    business_status: str
    system_input_status: str
    created_at: datetime
    updated_at: datetime
    valid_from: date | None = None
    valid_to: date | None = None
    brand_name: str | None = None
    pharmacy_name: str = ""

    def __post_init__(self) -> None:
        if not self.pharmacy_name:
            object.__setattr__(
                self,
                "pharmacy_name",
                format_pharmacy_name(self.brand_name, self.name),
            )


@dataclass(frozen=True, slots=True)
class StoreListResult:
    """店舗一覧の公開用読み取り結果。"""

    items: tuple[StoreItem, ...]
    total: int


@dataclass(frozen=True, slots=True)
class StoreHistoryItem:
    """有効期間・記録日時・根拠を持つ店舗の履歴項目。"""

    store: StoreItem
    valid_from: date
    valid_to: date | None
    recorded_at: datetime
    kind: str
    evidence: str | None = None
    recorded_by: str | None = None


class StoreCommandPort(Protocol):
    """店舗の登録・変更・所属法人切替を実行する Inbound Port。"""

    def register_store(self, data: RegisterStoreInput) -> StoreItem:
        """店舗を新規開設または過去店舗として登録する。"""
        ...

    def update_settings(self, store_id: str, data: UpdateStoreSettingsInput) -> StoreItem: ...

    def rename_store(self, store_id: str, data: RenameStoreInput) -> StoreItem:
        """店舗名を変更する。"""
        ...

    def change_business_status(
        self, store_id: str, data: ChangeStoreBusinessStatusInput
    ) -> StoreItem:
        """店舗の営業状態を変更する。"""
        ...

    def change_system_input_status(
        self, store_id: str, data: ChangeStoreSystemInputStatusInput
    ) -> StoreItem:
        """店舗のシステム入力状態を変更する。"""
        ...

    def transfer_corporation(self, store_id: str, data: TransferStoreCorporationInput) -> StoreItem:
        """店舗の所属法人（開設者）を切替日 D で切り替える。"""
        ...


class StoreQueryPort(Protocol):
    """店舗の参照・検索・履歴復元を担う Inbound Port。"""

    def get_store(self, store_id: str) -> StoreItem:
        """現在の店舗詳細を取得する。"""
        ...

    def get_store_at(
        self,
        store_id: str,
        as_of: date,
        recorded_as_of: datetime | None = None,
    ) -> StoreHistoryItem:
        """指定日・指定記録時点の店舗状態を復元する。"""
        ...

    def list_stores(self, query: ListStoresQuery) -> StoreListResult:
        """検索条件に一致する店舗一覧を取得する。"""
        ...

    def list_history(self, store_id: str) -> tuple[StoreHistoryItem, ...]:
        """店舗の変更履歴を追記順で取得する。"""
        ...

    def list_corporation_periods(
        self,
        store_id: str,
        as_of: date | None = None,
        recorded_as_of: datetime | None = None,
    ) -> tuple[StoreCorporationPeriodItem, ...]:
        """店舗の所属法人履歴一覧（as_of / recorded_as_of 指定可）を取得する。"""
        ...


@dataclass(frozen=True, slots=True)
class RegisterStoreLocationInput:
    """店舗の物理拠点登録コマンドの入力。"""

    address: str
    section: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    has_privacy_counter: bool = False
    is_smoke_free_premises: bool = False
    is_independent_from_medical_institution: bool = False
    valid_from: date | None = None
    valid_to: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class RelocateStoreLocationInput:
    """店舗の物理拠点移転コマンドの入力。"""

    address: str
    section: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    has_privacy_counter: bool = False
    is_smoke_free_premises: bool = False
    is_independent_from_medical_institution: bool = False
    effective_date: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class UpdateStoreLocationInput:
    """物理拠点の所在地詳細・設備・確認状態更新コマンドの入力。"""

    address: str | None = None
    section: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    has_privacy_counter: bool | None = None
    is_smoke_free_premises: bool | None = None
    is_independent_from_medical_institution: bool | None = None
    provided_fields: frozenset[str] | None = None
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class StoreLocationItem:
    """店舗の物理拠点の公開用読み取り結果。"""

    id: str
    store_id: str
    address: str
    section: str | None
    latitude: float | None
    longitude: float | None
    has_privacy_counter: bool
    is_smoke_free_premises: bool
    is_independent_from_medical_institution: bool
    valid_from: date
    valid_to: date | None
    evidence: str | None
    recorded_at: datetime
    recorded_by: str | None = None


class StoreLocationCommandPort(Protocol):
    """店舗の物理拠点登録・移転・属性更新を実行する Inbound Port。"""

    def register_location(
        self, store_id: str, data: RegisterStoreLocationInput
    ) -> StoreLocationItem:
        """店舗に物理拠点を登録する。"""
        ...

    def relocate_location(
        self, store_id: str, data: RelocateStoreLocationInput
    ) -> StoreLocationItem:
        """切替日 D で旧拠点を終了し、新拠点を開始する。"""
        ...

    def update_location(
        self, store_id: str, location_id: str | date, data: UpdateStoreLocationInput
    ) -> StoreLocationItem:
        """指定拠点の住所詳細・設備・確認状態を更新する。"""
        ...


class StoreLocationQueryPort(Protocol):
    """店舗の物理拠点一覧・履歴照会を担う Inbound Port。"""

    def list_locations(
        self,
        store_id: str,
        *,
        as_of: date | None = None,
        recorded_as_of: datetime | None = None,
    ) -> tuple[StoreLocationItem, ...]:
        """店舗の物理拠点一覧（as_of / recorded_as_of 指定可）を取得する。"""
        ...

    def list_location_history(
        self, store_id: str, location_id: str
    ) -> tuple[StoreLocationItem, ...]:
        """指定された物理拠点の改訂履歴を記録日時昇順で取得する。"""
        ...


@dataclass(frozen=True, slots=True)
class RegisterStoreBrandInput:
    """店舗屋号登録コマンドの入力。"""

    brand_name: str | None = None
    valid_from: date | None = None
    valid_to: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None
    brand_id: str | None = None


@dataclass(frozen=True, slots=True)
class SwitchStoreBrandInput:
    """店舗屋号切替コマンドの入力。"""

    brand_name: str | None = None
    effective_date: date | None = None
    evidence: str | None = None
    recorded_by: str | None = None
    brand_id: str | None = None


@dataclass(frozen=True, slots=True)
class EndStoreBrandInput:
    """店舗屋号終了コマンドの入力。"""

    valid_to: date
    evidence: str | None = None
    recorded_by: str | None = None


@dataclass(frozen=True, slots=True)
class StoreBrandAssignmentItem:
    """店舗屋号割当の公開用読み取り結果。"""

    id: str
    store_id: str
    brand_name: str
    valid_from: date
    valid_to: date | None
    evidence: str | None
    recorded_at: datetime
    recorded_by: str | None = None
    catalog_brand_id: str | None = None


@dataclass(frozen=True, slots=True)
class CorporationStoreBrandItem:
    """法人が管理する店舗屋号。"""

    id: str
    corporation_id: str
    name: str


class StoreBrandCommandPort(Protocol):
    """店舗屋号の登録・切替・終了を実行する Inbound Port。"""

    def register_corporation_brand(
        self, corporation_id: str, name: str
    ) -> CorporationStoreBrandItem: ...

    def register_brand(
        self, store_id: str, data: RegisterStoreBrandInput
    ) -> StoreBrandAssignmentItem:
        """店舗に屋号適用期間を登録する。"""
        ...

    def switch_brand(self, store_id: str, data: SwitchStoreBrandInput) -> StoreBrandAssignmentItem:
        """切替日 D で旧屋号を終了し、新屋号を開始する。"""
        ...

    def end_brand(
        self, store_id: str, assignment_id: str | date, data: EndStoreBrandInput
    ) -> StoreBrandAssignmentItem:
        """指定日で屋号の適用期間を終了する。"""
        ...


class StoreBrandQueryPort(Protocol):
    """店舗屋号の一覧・履歴照会を担う Inbound Port。"""

    def list_corporation_brands(
        self, corporation_id: str
    ) -> tuple[CorporationStoreBrandItem, ...]: ...

    def list_brands(
        self,
        store_id: str,
        *,
        as_of: date | None = None,
        recorded_as_of: datetime | None = None,
    ) -> tuple[StoreBrandAssignmentItem, ...]:
        """店舗の屋号適用期間一覧（as_of / recorded_as_of 指定可）を取得する。"""
        ...

    def list_brand_history(
        self, store_id: str, assignment_id: str
    ) -> tuple[StoreBrandAssignmentItem, ...]:
        """指定された屋号割当の改訂履歴を記録日時昇順で取得する。"""
        ...


type DayExceptionKindValue = Literal["special_opening", "temporary_closure", "holiday"]
type OpeningStatusValue = Literal[
    "within_business_hours", "outside_hours", "temporary_closure", "holiday_rotation"
]
type PostingTopicValue = Literal[
    "opening_hours",
    "night_holiday_surcharge_hours",
    "dispensing_fee_schedule",
    "notified_facility_standards",
    "free_itemized_statement_including_zero_payment",
    "itemized_statement_opt_out",
    "online_eligibility_verification",
    "selected_medical_care",
    "combined_insurance_medical_expenses",
]


@dataclass(frozen=True, slots=True)
class StoreContactData:
    """店舗の電話・FAX・メール。"""

    phone: str | None = None
    fax: str | None = None
    email: str | None = None


@dataclass(frozen=True, slots=True)
class OpeningIntervalData:
    """日本時間の開始・終了時刻（HH:MM）。"""

    start: str
    end: str


@dataclass(frozen=True, slots=True)
class WeeklyOpeningHoursData:
    """ISO 曜日（月曜 1 から日曜 7）の通常営業時間。"""

    weekday: int
    intervals: tuple[OpeningIntervalData, ...]


@dataclass(frozen=True, slots=True)
class OpeningDayExceptionData:
    """特別営業・臨時休業・祝日例外の指定日と時間帯。"""

    on: date
    kind: DayExceptionKindValue
    intervals: tuple[OpeningIntervalData, ...] = ()


@dataclass(frozen=True, slots=True)
class HolidayRotationData:
    """休日輪番の指定日と時間帯。"""

    on: date
    intervals: tuple[OpeningIntervalData, ...]


@dataclass(frozen=True, slots=True)
class StoreScheduleData:
    """店舗の構造化営業日時。"""

    weekly: tuple[WeeklyOpeningHoursData, ...]
    exceptions: tuple[OpeningDayExceptionData, ...] = ()
    rotations: tuple[HolidayRotationData, ...] = ()


@dataclass(frozen=True, slots=True)
class PostingConfirmationData:
    """掲示項目ごとの薬局内外掲示・自局サイト掲載の確認結果。"""

    topic: PostingTopicValue
    premises_confirmed: bool
    website_confirmed: bool


@dataclass(frozen=True, slots=True)
class StorePostingsData:
    """店舗の掲示・掲載確認項目。"""

    confirmations: tuple[PostingConfirmationData, ...]


type StoreOperationInput = StoreContactData | StoreScheduleData | StorePostingsData


@dataclass(frozen=True, slots=True)
class StoreOperationRevisionInfo:
    """店舗運用情報の効力開始日と記録日時・監査情報。"""

    valid_from: date
    recorded_at: datetime
    evidence: str | None
    recorded_by: str | None


@dataclass(frozen=True, slots=True)
class StoreOperationView[T: StoreOperationInput]:
    """指定日時点で有効な運用情報と改訂の記録。"""

    revision: StoreOperationRevisionInfo
    data: T


@dataclass(frozen=True, slots=True)
class StoreOperationsView:
    """店舗の指定日時点の運用情報。未登録の項目は None。"""

    as_of: date
    contact: StoreOperationView[StoreContactData] | None
    schedule: StoreOperationView[StoreScheduleData] | None
    postings: StoreOperationView[StorePostingsData] | None


@dataclass(frozen=True, slots=True)
class StoreDayHoursView:
    """指定日の営業時間と、日時指定があればその日時の判定。"""

    on: date
    regular_intervals: tuple[OpeningIntervalData, ...]
    opening_intervals: tuple[OpeningIntervalData, ...]
    rotation_intervals: tuple[OpeningIntervalData, ...]
    exception_kind: DayExceptionKindValue | None
    status: OpeningStatusValue | None


class StoreOperationCommandPort(Protocol):
    """店舗運用情報の改訂を記録する公開契約。"""

    def record_operation(
        self,
        store_id: str,
        data: StoreOperationInput,
        *,
        valid_from: date | None,
        evidence: str | None,
        recorded_by: str,
    ) -> StoreOperationRevisionInfo: ...

    def record_operations(
        self,
        store_id: str,
        data: tuple[StoreOperationInput, ...],
        *,
        valid_from: date | None,
        evidence: str | None,
        recorded_by: str,
    ) -> tuple[StoreOperationRevisionInfo, ...]: ...


class StoreOperationQueryPort(Protocol):
    """店舗運用情報と指定日の営業日時を参照する公開契約。"""

    def get_operations(
        self, store_id: str, *, as_of: date | None, recorded_as_of: datetime | None
    ) -> StoreOperationsView: ...

    def get_hours_on(
        self, store_id: str, *, on: date, recorded_as_of: datetime | None
    ) -> StoreDayHoursView | None: ...

    def classify_hours_at(
        self, store_id: str, *, at: datetime, recorded_as_of: datetime | None
    ) -> StoreDayHoursView | None: ...


type FacilityLicenseKindValue = Literal[
    "pharmacy_opening", "narcotics_retail", "store_sales", "other"
]


@dataclass(frozen=True, slots=True)
class RegisterFacilityLicenseInput:
    """登録する行政許可世代の情報。"""

    kind: FacilityLicenseKindValue
    holder: str
    issuer: str
    number: str
    valid_from: date
    valid_to: date | None
    expires_on: date | None
    confirmed: bool
    predecessor_id: str | None
    evidence: str | None
    recorded_by: str


@dataclass(frozen=True, slots=True)
class FacilityLicenseItem:
    """指定記録時点で復元された行政許可世代。"""

    id: str
    store_id: str
    kind: FacilityLicenseKindValue
    holder: str
    issuer: str
    number: str
    valid_from: date
    valid_to: date | None
    expires_on: date | None
    confirmed: bool
    predecessor_id: str | None
    recorded_at: datetime
    evidence: str | None
    recorded_by: str | None


@dataclass(frozen=True, slots=True)
class NarcoticsRetailLicenseCheck:
    """麻薬調剤および摘要欄記載の許可判定。"""

    as_of: date
    allowed: bool
    license_number: str | None


class FacilityLicensePort(Protocol):
    """店舗の行政許可管理と時点照会の公開契約。"""

    def register_facility_license(
        self, store_id: str, data: RegisterFacilityLicenseInput
    ) -> FacilityLicenseItem: ...

    def confirm_facility_license(
        self,
        store_id: str,
        license_id: str | tuple[FacilityLicenseKindValue, str, date],
        *,
        confirmed: bool,
        evidence: str | None,
        recorded_by: str,
    ) -> FacilityLicenseItem: ...

    def list_facility_licenses(
        self, store_id: str, *, as_of: date | None, recorded_as_of: datetime | None
    ) -> tuple[FacilityLicenseItem, ...]: ...

    def check_narcotics_retail_license(
        self, store_id: str, *, as_of: date, recorded_as_of: datetime | None
    ) -> NarcoticsRetailLicenseCheck: ...


@dataclass(frozen=True, slots=True)
class RegisterInsuranceDesignationInput:
    """指定日と適用開始日を独立して記録するための入力。"""

    corporation_id: str | None
    prefecture: str
    fee_schedule: str
    institution: str
    designated_on: date
    valid_from: date
    valid_to: date | None
    predecessor_id: str | None
    evidence: str | None
    recorded_by: str


@dataclass(frozen=True, slots=True)
class InsuranceDesignationItem:
    """指定の指定記録時点の内容と電子証明書の確認状態。"""

    id: str
    store_id: str
    corporation_id: str
    prefecture: str
    fee_schedule: str
    institution: str
    code: str
    designated_on: date
    valid_from: date
    valid_to: date | None
    predecessor_id: str | None
    electronic_certificate_installed_at: datetime | None
    activated_at: datetime | None
    recorded_at: datetime
    evidence: str | None
    recorded_by: str | None


@dataclass(frozen=True, slots=True)
class StoreOperationalSnapshot:
    """指定日の店舗状態と営業・行政許可・保険薬局指定を復元した結果。"""

    as_of: date
    recorded_as_of: datetime | None
    store: StoreItem
    location: StoreLocationItem | None
    opening_hours: StoreDayHoursView | None
    facility_licenses: tuple[FacilityLicenseItem, ...]
    narcotics_retail_license: NarcoticsRetailLicenseCheck
    insurance_designation: InsuranceDesignationItem | None
    brand_name: str | None = None
    pharmacy_name: str = ""
    managing_pharmacist_staff_id: str | None = None
    managing_pharmacist_name: str | None = None
    confirmed_facility_standards: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.pharmacy_name:
            object.__setattr__(
                self,
                "pharmacy_name",
                format_pharmacy_name(self.brand_name, self.store.name),
            )


class InsuranceDesignationPort(Protocol):
    """指定・電子証明書・適用切替と基準日スナップショットの公開契約。"""

    def register_insurance_designation(
        self, store_id: str, data: RegisterInsuranceDesignationInput
    ) -> InsuranceDesignationItem: ...

    def complete_pending_designation(
        self,
        store_id: str,
        *,
        code: str,
        designated_on: date,
        valid_from: date,
        installed_at: datetime,
        evidence: str | None,
        recorded_by: str,
    ) -> InsuranceDesignationItem: ...

    def confirm_electronic_certificate(
        self,
        store_id: str,
        designation_id: str,
        *,
        installed_at: datetime,
        evidence: str | None,
        recorded_by: str,
    ) -> InsuranceDesignationItem: ...

    def activate_insurance_designation(
        self,
        store_id: str,
        designation_id: str,
        *,
        evidence: str | None,
        recorded_by: str,
    ) -> InsuranceDesignationItem: ...

    def list_insurance_designations(
        self,
        store_id: str,
        *,
        recorded_as_of: datetime | None,
    ) -> tuple[InsuranceDesignationItem, ...]: ...

    def get_operational_snapshot(
        self, store_id: str, *, as_of: date, recorded_as_of: datetime | None
    ) -> StoreOperationalSnapshot: ...


type PublicProgramKindValue = Literal[
    "public_assistance",
    "independence_support_mental",
    "independence_support_rehabilitation",
    "independence_support_development",
    "intractable_disease",
    "tuberculosis",
    "workers_compensation",
    "long_term_care",
    "other",
]


@dataclass(frozen=True, slots=True)
class RegisterPublicProgramDesignationInput:
    """登録する公費負担医療・労災・介護指定の情報。"""

    kind: PublicProgramKindValue
    number: str
    authority: str
    valid_from: date
    valid_to: date | None
    confirmed: bool
    predecessor_id: str | None
    evidence: str | None
    recorded_by: str


@dataclass(frozen=True, slots=True)
class UpdatePublicProgramDesignationInput:
    """公費負担医療・労災・介護指定の改訂情報。制度種別は変更しない。"""

    number: str
    authority: str
    valid_from: date
    valid_to: date | None
    confirmed: bool
    evidence: str | None
    recorded_by: str


@dataclass(frozen=True, slots=True)
class PublicProgramDesignationItem:
    """指定記録時点で復元された公費負担医療・労災・介護指定。"""

    id: str
    store_id: str
    corporation_id: str
    kind: PublicProgramKindValue
    number: str
    authority: str
    valid_from: date
    valid_to: date | None
    confirmed: bool
    predecessor_id: str | None
    recorded_at: datetime
    evidence: str | None
    recorded_by: str | None


class PublicProgramDesignationCommandPort(Protocol):
    """公費負担医療・労災・介護指定の登録・更新の公開契約。"""

    def register_public_program_designation(
        self,
        store_id: str,
        data: RegisterPublicProgramDesignationInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PublicProgramDesignationItem: ...

    def update_public_program_designation(
        self,
        store_id: str,
        designation_id: str,
        data: UpdatePublicProgramDesignationInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PublicProgramDesignationItem: ...


class PublicProgramDesignationQueryPort(Protocol):
    """公費負担医療・労災・介護指定の照会の公開契約。"""

    def list_public_program_designations(
        self,
        store_id: str,
        *,
        as_of: date | None,
        kind: PublicProgramKindValue | None,
        recorded_as_of: datetime | None,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[PublicProgramDesignationItem, ...]: ...

    def get_public_program_designation(
        self,
        store_id: str,
        designation_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PublicProgramDesignationItem: ...


type PharmacyRecognitionKindValue = Literal[
    "regional_partnership",
    "specialized_medical_partnership",
    "health_promotion_support",
    "other",
]

type PharmacyRecognitionStatusValue = Literal[
    "application_pending",
    "confirmed",
    "revoked",
]


@dataclass(frozen=True, slots=True)
class RegisterPharmacyRecognitionInput:
    """登録する薬局認定の情報。申請中（application_pending）で登録し、確認後に有効となる。"""

    kind: PharmacyRecognitionKindValue
    authority: str
    valid_from: date
    valid_to: date | None
    status: PharmacyRecognitionStatusValue
    predecessor_id: str | None
    evidence: str | None
    recorded_by: str


@dataclass(frozen=True, slots=True)
class UpdatePharmacyRecognitionInput:
    """薬局認定の改訂情報。認定区分は変更しない。根拠（認定機関・資料）が必須である。"""

    authority: str
    valid_from: date
    valid_to: date | None
    status: PharmacyRecognitionStatusValue
    evidence: str | None
    recorded_by: str


@dataclass(frozen=True, slots=True)
class ConfirmPharmacyRecognitionInput:
    """更新申請中（application_pending）の薬局認定を認定確認済みへ確定する情報。"""

    authority: str | None
    valid_from: date | None
    valid_to: date | None
    evidence: str | None
    recorded_by: str
    update_valid_to: bool = False


@dataclass(frozen=True, slots=True)
class PharmacyRecognitionItem:
    """記録時点で復元された薬局認定。申請中と認定確認済みを状態で区別する。"""

    id: str
    store_id: str
    corporation_id: str
    kind: PharmacyRecognitionKindValue
    authority: str
    valid_from: date
    valid_to: date | None
    status: PharmacyRecognitionStatusValue
    predecessor_id: str | None
    recorded_at: datetime
    evidence: str | None
    recorded_by: str | None


class PharmacyRecognitionCommandPort(Protocol):
    """薬局認定の登録・更新・認定確認の公開契約。"""

    def register_pharmacy_recognition(
        self,
        store_id: str,
        data: RegisterPharmacyRecognitionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacyRecognitionItem: ...

    def update_pharmacy_recognition(
        self,
        store_id: str,
        recognition_id: str,
        data: UpdatePharmacyRecognitionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacyRecognitionItem: ...

    def confirm_pharmacy_recognition(
        self,
        store_id: str,
        recognition_id: str,
        data: ConfirmPharmacyRecognitionInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacyRecognitionItem: ...


class PharmacyRecognitionQueryPort(Protocol):
    """薬局認定の照会の公開契約。"""

    def list_pharmacy_recognitions(
        self,
        store_id: str,
        *,
        as_of: date | None,
        kind: PharmacyRecognitionKindValue | None,
        status: PharmacyRecognitionStatusValue | None,
        recorded_as_of: datetime | None,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> tuple[PharmacyRecognitionItem, ...]: ...

    def get_pharmacy_recognition(
        self,
        store_id: str,
        recognition_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacyRecognitionItem: ...
