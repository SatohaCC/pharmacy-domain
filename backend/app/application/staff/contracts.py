"""スタッフ管理の公開契約。"""

from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Protocol

from app.application.store.contracts import (
    StoreOperationRevisionInfo,
    StoreScheduleData,
)

type AdminRoleSelection = Literal["corporation_admin", "corporation_viewer", "none"]


@dataclass(frozen=True, slots=True)
class StaffInitialPermissionInput:
    """スタッフ登録時に管理者確認後に同時付与する直接操作権限入力。"""

    operation: Literal[
        "medication_history_read",
        "medication_history_write",
        "medication_history_confirm",
        "store_settings_manage",
        "personal_settings_manage",
    ]
    target_scope: Literal["corporation", "store", "self"]
    store_id: str | None = None
    conditions: dict[str, bool | str] | None = None
    valid_from: date | None = None
    valid_to: date | None = None


@dataclass(frozen=True, slots=True)
class StaffProfileInput:
    """編集できるスタッフ基本情報。"""

    family_name: str
    given_name: str
    contact: str | None = field(repr=False)
    valid_until: date | None = None
    update_valid_until: bool = False


@dataclass(frozen=True, slots=True)
class RegisterStaffInput:
    """スタッフとログインアカウントの登録入力。"""

    profile: StaffProfileInput
    login_id: str = field(repr=False)
    password: str = field(repr=False)
    email: str | None = field(default=None, repr=False)
    admin_role: AdminRoleSelection = "none"
    job_title_id: str | None = None
    managed_store_ids: tuple[str, ...] = ()
    initial_permissions: tuple[StaffInitialPermissionInput, ...] = ()


@dataclass(frozen=True, slots=True)
class StaffView:
    """スタッフ管理画面に公開する情報。"""

    id: str
    user_id: str
    family_name: str
    given_name: str
    contact: str | None
    active: bool
    valid_until: date | None = None


@dataclass(frozen=True, slots=True)
class VendorTenantUserSummary:
    """ベンダー横断検索で返す法人ユーザー概要。"""

    staff_id: str
    user_id: str
    corporation_id: str
    corporation_name: str
    corporation_key: str
    login_id: str | None
    email: str | None
    family_name: str
    given_name: str
    active: bool
    valid_until: date | None
    store_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True, repr=False)
class ResetStaffPasswordInput:
    """管理者によるスタッフパスワード再設定入力。"""

    password: str = field(repr=False)


class StaffPort(Protocol):
    """法人管理者向けスタッフ操作。"""

    def bootstrap_admin(
        self, actor_id: str, tenant_id: str, data: RegisterStaffInput
    ) -> StaffView: ...

    def list_staff(self, actor_id: str, tenant_id: str) -> tuple[StaffView, ...]: ...
    def list_vendor_staff(self, actor_id: str, tenant_id: str) -> tuple[StaffView, ...]: ...
    def search_vendor_tenant_users(
        self,
        actor_id: str,
        *,
        q: str | None = None,
        corporation_id: str | None = None,
        store_id: str | None = None,
    ) -> tuple[VendorTenantUserSummary, ...]: ...
    def register_vendor_staff(
        self, actor_id: str, tenant_id: str, data: RegisterStaffInput
    ) -> StaffView: ...
    def register(self, actor_id: str, tenant_id: str, data: RegisterStaffInput) -> StaffView: ...
    def update(
        self, actor_id: str, tenant_id: str, staff_id: str, data: StaffProfileInput
    ) -> StaffView: ...
    def deactivate(self, actor_id: str, tenant_id: str, staff_id: str) -> StaffView: ...
    def reset_password(
        self, actor_id: str, tenant_id: str, staff_id: str, data: ResetStaffPasswordInput
    ) -> StaffView: ...


@dataclass(frozen=True, slots=True)
class StaffRelationInput:
    """所属契約または店舗配属の登録・訂正入力。"""

    category: str
    valid_from: date
    valid_to: date | None
    store_id: str | None


@dataclass(frozen=True, slots=True)
class StaffRelationView:
    """指定記録時点における所属契約または店舗配属。"""

    id: str
    category: str
    valid_from: date
    valid_to: date | None
    recorded_at: datetime
    recorded_by: str | None
    store_id: str | None
    cancelled: bool = False


@dataclass(frozen=True, slots=True)
class StaffRelationHistoryView:
    """全期間の所属契約または店舗配属と、店舗・取消・改訂の情報。"""

    id: str
    category: str
    valid_from: date
    valid_to: date | None
    effective_valid_to: date | None
    recorded_at: datetime
    recorded_by: str | None
    store_id: str | None
    store_name: str | None
    cancelled: bool
    revision_count: int


@dataclass(frozen=True, slots=True)
class StaffAppointmentHistoryView:
    """全期間の管理薬剤師就任と店舗名。読み取り専用表示用。"""

    id: str
    store_id: str
    store_name: str | None
    valid_from: date
    valid_to: date | None
    recorded_at: datetime
    recorded_by: str | None


class StaffRelationsPort(Protocol):
    """スタッフの所属契約と店舗配属を操作する。"""

    def list_vendor_assignments(
        self, actor_id: str, tenant_id: str, staff_id: str, as_of: date
    ) -> tuple[StaffRelationView, ...]: ...

    def add_vendor_assignment(
        self, actor_id: str, tenant_id: str, staff_id: str, data: StaffRelationInput
    ) -> StaffRelationView: ...

    def list_relations(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
    ) -> tuple[StaffRelationView, ...]: ...

    def add(
        self, actor_id: str, tenant_id: str, staff_id: str, data: StaffRelationInput
    ) -> StaffRelationView: ...

    def correct(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        relation_id: str,
        data: StaffRelationInput,
    ) -> StaffRelationView: ...

    def end(
        self, actor_id: str, tenant_id: str, staff_id: str, relation_id: str, end_date: date
    ) -> StaffRelationView: ...

    def change(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        relation_id: str,
        data: StaffRelationInput,
    ) -> StaffRelationView: ...

    def list_relation_history(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        kind: Literal["assignment", "contract"] | None,
        include_cancelled: bool,
        recorded_as_of: datetime | None,
    ) -> tuple[StaffRelationHistoryView, ...]: ...

    def list_relation_revisions(
        self, actor_id: str, tenant_id: str, staff_id: str, relation_id: str
    ) -> tuple[StaffRelationView, ...]: ...

    def cancel_relation(
        self, actor_id: str, tenant_id: str, staff_id: str, relation_id: str
    ) -> StaffRelationView: ...

    def list_vendor_assignment_history(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        kind: Literal["assignment", "contract"] | None,
        include_cancelled: bool,
        recorded_as_of: datetime | None,
    ) -> tuple[StaffRelationHistoryView, ...]: ...

    def list_vendor_assignment_revisions(
        self, actor_id: str, corporation_id: str, staff_id: str, relation_id: str
    ) -> tuple[StaffRelationView, ...]: ...

    def correct_vendor_assignment(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        relation_id: str,
        data: StaffRelationInput,
    ) -> StaffRelationView: ...

    def end_vendor_assignment(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        relation_id: str,
        end_date: date,
    ) -> StaffRelationView: ...

    def change_vendor_assignment(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        relation_id: str,
        data: StaffRelationInput,
    ) -> StaffRelationView: ...

    def cancel_vendor_assignment(
        self, actor_id: str, corporation_id: str, staff_id: str, relation_id: str
    ) -> StaffRelationView: ...


@dataclass(frozen=True, slots=True)
class QualificationInput:
    """資格の登録・訂正入力。"""

    kind: str
    identifier: str = field(repr=False)
    experience_years: Decimal
    valid_from: date
    valid_to: date | None


@dataclass(frozen=True, slots=True)
class QualificationView:
    """指定時点の資格情報。"""

    id: str
    kind: str
    identifier: str = field(repr=False)
    experience_years: Decimal
    valid_from: date
    valid_to: date | None
    recorded_at: datetime
    recorded_by: str | None


class StaffQualificationsPort(Protocol):
    """スタッフの資格を操作する。"""

    def list_qualifications(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
    ) -> tuple[QualificationView, ...]: ...

    def save(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        qualification_id: str | None,
        data: QualificationInput,
    ) -> QualificationView: ...

    def list_vendor_qualifications(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
    ) -> tuple[QualificationView, ...]: ...

    def save_vendor_qualification(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        qualification_id: str | None,
        data: QualificationInput,
    ) -> QualificationView: ...


class StaffSchedulePort(Protocol):
    """4層権限モデルに基づき店舗単位の営業時間を参照・改訂する。"""

    def get(
        self, actor_id: str, tenant_id: str, store_id: str, day: date | None
    ) -> StoreScheduleData | None: ...
    def save(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        day: date | None,
        evidence: str | None,
        data: StoreScheduleData,
    ) -> StoreOperationRevisionInfo: ...


type ManagingPharmacistRequirementWarning = Literal[
    "pharmacy_experience", "weekly_hours", "continuous_tenure"
]


@dataclass(frozen=True, slots=True)
class StaffAppointmentInput:
    """就任期間と勤務条件を指定する。"""

    store_id: str
    valid_from: date
    valid_to: date | None
    tenure_from: date
    tenure_to: date | None
    weekly_hours: Decimal
    declaration: Literal["unreported", "declared", "confirmed"] | None
    grant_store_admin: bool = False


@dataclass(frozen=True, slots=True)
class StaffAppointmentView:
    """就任の改訂と記録者を表す。"""

    id: str
    data: StaffAppointmentInput
    recorded_at: datetime
    recorded_by: str | None
    requirement_warnings: tuple[ManagingPharmacistRequirementWarning, ...] = ()
    requirement_warning_messages: tuple[str, ...] = ()
    store_admin_granted: bool = False


@dataclass(frozen=True, slots=True)
class ManagingPharmacistCandidateView:
    staff_id: str
    name: str


@dataclass(frozen=True, slots=True)
class StoreManagingPharmacistHistoryView:
    id: str
    staff_id: str
    name: str
    valid_from: date
    valid_to: date | None
    recorded_at: datetime


@dataclass(frozen=True, slots=True)
class StoreManagingPharmacistView:
    """店舗設定画面の管理薬剤師タブ（候補と任命履歴、上限付き）。"""

    candidates: tuple[ManagingPharmacistCandidateView, ...]
    history: tuple[StoreManagingPharmacistHistoryView, ...]


class StaffAppointmentsPort(Protocol):
    """管理薬剤師就任の登録・改訂・照会を提供する。"""

    def assess_requirements(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        store_id: str,
        as_of: date,
        notification_status: FacilityNotificationStatus,
        recorded_as_of: datetime | None,
    ) -> ManagingPharmacistAssessment: ...

    def list_appointments(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        as_of: date,
        recorded_as_of: datetime | None,
    ) -> tuple[StaffAppointmentView, ...]: ...

    def save(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        appointment_id: str | None,
        data: StaffAppointmentInput,
    ) -> StaffAppointmentView: ...

    def list_appointment_history(
        self, actor_id: str, tenant_id: str, staff_id: str
    ) -> tuple[StaffAppointmentHistoryView, ...]: ...

    def list_vendor_appointment_history(
        self, actor_id: str, corporation_id: str, staff_id: str
    ) -> tuple[StaffAppointmentHistoryView, ...]: ...

    def get_store_managing_pharmacist(
        self, actor_id: str, tenant_id: str, store_id: str
    ) -> StoreManagingPharmacistView: ...

    def appoint_store_managing_pharmacist(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        staff_id: str,
        valid_from: date,
        valid_to: date | None,
        tenure_from: date,
        weekly_hours: Decimal,
    ) -> StoreManagingPharmacistHistoryView: ...


type FacilityNotificationStatus = Literal["notified", "not_notified"]


@dataclass(frozen=True, slots=True)
class ManagingPharmacistAssessment:
    """指定時点の届出適用と管理薬剤師要件の判定結果。"""

    as_of: date
    store_id: str
    status: Literal["not_applicable", "compliant", "non_compliant"]
    missing: tuple[
        Literal["appointment", "pharmacy_experience", "weekly_hours", "continuous_tenure"], ...
    ]


@dataclass(frozen=True, slots=True)
class WorkSpanData:
    """タイムゾーン付きの開始・終了日時。"""

    start: datetime
    end: datetime


@dataclass(frozen=True, slots=True)
class WorkRecordInput:
    """勤務予定・実績の登録内容。"""

    store_id: str
    kind: Literal["planned", "actual"]
    span: WorkSpanData
    breaks: tuple[WorkSpanData, ...]
    confirmed: bool


@dataclass(frozen=True, slots=True)
class WorkRecordView:
    """勤務の改訂と訂正理由・記録者。"""

    id: str
    data: WorkRecordInput
    recorded_at: datetime
    recorded_by: str | None
    correction_reason: str | None


class StaffAttendancePort(Protocol):
    """勤務の登録・訂正・照会を提供する。"""

    def current(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        recorded_as_of: datetime | None,
    ) -> tuple[WorkRecordView, ...]: ...

    def history(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        work_id: str,
    ) -> tuple[WorkRecordView, ...]: ...

    def save(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        work_id: str | None,
        data: WorkRecordInput,
        correction_reason: str | None,
    ) -> WorkRecordView: ...

    def confirm(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        work_id: str,
    ) -> WorkRecordView: ...

    def confirm_many(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        work_ids: tuple[str, ...],
    ) -> tuple[WorkRecordView, ...]: ...


@dataclass(frozen=True, slots=True)
class StaffFteInput:
    """制度の目的・版と対象期間、分母・丸め・対象資格を指定する。"""

    purpose: str
    rule_version: str
    period: WorkSpanData
    denominator_hours: Decimal
    decimal_places: int
    rounding: Literal["down", "half_up", "up"]
    recorded_as_of: datetime | None = None
    qualification_kinds: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class StaffFteContribution:
    """集計根拠となった確認済み実績の改訂とスタッフ別内訳。"""

    work_id: str
    staff_id: str
    staff_name: str
    qualification_kinds: tuple[str, ...]
    recorded_at: datetime
    net_work_seconds: Decimal


@dataclass(frozen=True, slots=True)
class StaffFteResult:
    """常勤換算の結果と、再現に必要な規則・時点・根拠。"""

    store_id: str
    input: StaffFteInput
    net_work_seconds: Decimal
    full_time_equivalents: Decimal
    contributions: tuple[StaffFteContribution, ...]


class StaffFtePort(Protocol):
    """確認済みの勤務実績から常勤換算を集計する。"""

    def calculate(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        data: StaffFteInput,
    ) -> StaffFteResult: ...


type StatutoryPostTypeLiteral = Literal["security_officer"]
type StatutoryPostScopeLiteral = Literal["corporation", "store"]


@dataclass(frozen=True, slots=True)
class AssignStatutoryPostInput:
    """法定・責任者ポスト就任・交代の入力契約。"""

    staff_id: str
    valid_from: date | None = None
    store_id: str | None = None


@dataclass(frozen=True, slots=True)
class StatutoryPostAssignmentView:
    """法定・責任者ポスト就任の公開表現。"""

    id: str
    post_type: StatutoryPostTypeLiteral
    scope_type: StatutoryPostScopeLiteral
    store_id: str | None
    staff_id: str
    user_id: str
    family_name: str | None
    given_name: str | None
    valid_from: date
    valid_to: date | None
    appointed_by: str
    appointed_at: datetime
    ended_by: str | None
    ended_at: datetime | None
    active: bool


class StatutoryPostPort(Protocol):
    """汎用の法定・責任者ポスト管理の Inbound Port。"""

    def list_posts(
        self,
        actor_id: str,
        tenant_id: str,
        *,
        post_type: StatutoryPostTypeLiteral | None = None,
        include_history: bool = False,
    ) -> tuple[StatutoryPostAssignmentView, ...]: ...

    def get_security_officer(
        self, actor_id: str, tenant_id: str
    ) -> StatutoryPostAssignmentView | None: ...

    def assign_post(
        self,
        actor_id: str,
        tenant_id: str,
        post_type: StatutoryPostTypeLiteral,
        input_data: AssignStatutoryPostInput,
    ) -> StatutoryPostAssignmentView: ...

    def clear_post(
        self,
        actor_id: str,
        tenant_id: str,
        post_type: StatutoryPostTypeLiteral,
        *,
        store_id: str | None = None,
    ) -> None: ...

    def list_vendor_posts(
        self,
        actor_id: str,
        corporation_id: str,
        *,
        post_type: StatutoryPostTypeLiteral | None = None,
        include_history: bool = False,
    ) -> tuple[StatutoryPostAssignmentView, ...]: ...

    def get_vendor_security_officer(
        self, actor_id: str, corporation_id: str
    ) -> StatutoryPostAssignmentView | None: ...

    def assign_vendor_post(
        self,
        actor_id: str,
        corporation_id: str,
        post_type: StatutoryPostTypeLiteral,
        input_data: AssignStatutoryPostInput,
    ) -> StatutoryPostAssignmentView: ...

    def clear_vendor_post(
        self,
        actor_id: str,
        corporation_id: str,
        post_type: StatutoryPostTypeLiteral,
        *,
        store_id: str | None = None,
    ) -> None: ...


ProfessionalDevelopmentCategoryLiteral = Literal[
    "certification_renewal", "training", "community_activity"
]
VerificationStatusLiteral = Literal["unverified", "verified", "rejected"]


@dataclass(frozen=True, slots=True)
class ProfessionalDevelopmentInput:
    """資格更新・研修・地域活動実績の登録・訂正入力。"""

    category: ProfessionalDevelopmentCategoryLiteral
    title: str
    organizer: str
    occurred_on: date
    valid_from: date
    valid_to: date | None
    evaluation_framework: str
    evidence_reference: str | None


@dataclass(frozen=True, slots=True)
class VerifyProfessionalDevelopmentInput:
    """実績・資格更新の確認状態更新入力。"""

    verification_status: Literal["verified", "rejected"]
    verification_note: str | None = None


@dataclass(frozen=True, slots=True)
class ProfessionalDevelopmentView:
    """資格更新・研修・地域活動実績の公開表現。"""

    id: str
    staff_id: str
    category: ProfessionalDevelopmentCategoryLiteral
    title: str
    organizer: str
    occurred_on: date
    valid_from: date
    valid_to: date | None
    evaluation_framework: str
    evidence_reference: str | None
    verification_status: VerificationStatusLiteral
    verified_by: str | None
    verified_at: datetime | None
    verification_note: str | None
    recorded_at: datetime
    recorded_by: str | None


class StaffProfessionalDevelopmentPort(Protocol):
    """スタッフの資格更新・研修・地域活動実績を管理する。"""

    def list_records(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        *,
        category: ProfessionalDevelopmentCategoryLiteral | None = None,
        verification_status: VerificationStatusLiteral | None = None,
        as_of: date | None = None,
        verified_only: bool = False,
        recorded_as_of: datetime | None = None,
    ) -> tuple[ProfessionalDevelopmentView, ...]: ...

    def list_my_records(
        self,
        actor_id: str,
        tenant_id: str,
        *,
        category: ProfessionalDevelopmentCategoryLiteral | None = None,
        verification_status: VerificationStatusLiteral | None = None,
        as_of: date | None = None,
        verified_only: bool = False,
        recorded_as_of: datetime | None = None,
    ) -> tuple[ProfessionalDevelopmentView, ...]: ...

    def register(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        data: ProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView: ...

    def register_my_record(
        self,
        actor_id: str,
        tenant_id: str,
        data: ProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView: ...

    def correct(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        record_id: str,
        data: ProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView: ...

    def correct_my_record(
        self,
        actor_id: str,
        tenant_id: str,
        record_id: str,
        data: ProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView: ...

    def verify(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        record_id: str,
        data: VerifyProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView: ...

    def list_vendor_records(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        *,
        category: ProfessionalDevelopmentCategoryLiteral | None = None,
        verification_status: VerificationStatusLiteral | None = None,
        as_of: date | None = None,
        verified_only: bool = False,
        recorded_as_of: datetime | None = None,
    ) -> tuple[ProfessionalDevelopmentView, ...]: ...

    def register_vendor_record(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        data: ProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView: ...

    def verify_vendor_record(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        record_id: str,
        data: VerifyProfessionalDevelopmentInput,
    ) -> ProfessionalDevelopmentView: ...


LeaveCategoryLiteral = Literal["maternity", "childcare", "caregiving"]


@dataclass(frozen=True, slots=True)
class StaffLeaveInput:
    """休業登録の入力。"""

    category: LeaveCategoryLiteral
    store_id: str
    start_date: date
    end_date: date | None = None


@dataclass(frozen=True, slots=True)
class RecordStaffReturnInput:
    """復職登録の入力。"""

    return_date: date
    return_store_id: str


@dataclass(frozen=True, slots=True)
class StaffLeaveView:
    """休業・復職記録の公開表現。"""

    id: str
    staff_id: str
    category: LeaveCategoryLiteral
    store_id: str
    start_date: date
    end_date: date | None
    return_date: date | None
    return_store_id: str | None
    recorded_at: datetime
    recorded_by: str | None


@dataclass(frozen=True, slots=True)
class TenureBasisView:
    """店舗別の合算在籍期間と算定根拠。"""

    store_id: str
    pre_leave_days: int
    post_return_days: int
    combined_days: int
    carried_over: bool
    basis: str


class StaffLeavePort(Protocol):
    """法人管理者がスタッフの休業・復職を登録・参照する。"""

    def list_records(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        *,
        recorded_as_of: datetime | None = None,
    ) -> tuple[StaffLeaveView, ...]: ...

    def register_leave(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        data: StaffLeaveInput,
    ) -> StaffLeaveView: ...

    def record_return(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        record_id: str,
        data: RecordStaffReturnInput,
    ) -> StaffLeaveView: ...

    def get_tenure_basis(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        store_id: str,
        as_of: date | None = None,
    ) -> TenureBasisView: ...

    def list_vendor_records(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        *,
        recorded_as_of: datetime | None = None,
    ) -> tuple[StaffLeaveView, ...]: ...

    def register_vendor_leave(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        data: StaffLeaveInput,
    ) -> StaffLeaveView: ...

    def record_vendor_return(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        record_id: str,
        data: RecordStaffReturnInput,
    ) -> StaffLeaveView: ...

    def get_vendor_tenure_basis(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        store_id: str,
        as_of: date | None = None,
    ) -> TenureBasisView: ...


type MissingFamilyPharmacistPersonRequirementLiteral = Literal[
    "weekly_hours",
    "store_tenure",
    "pharmacy_experience",
    "certified_pharmacist",
    "community_activity",
]
type MissingFamilyPharmacistStoreRequirementLiteral = Literal[
    "full_time_average_tenure",
    "managing_pharmacist_tenure",
]


@dataclass(frozen=True, slots=True)
class FamilyPharmacistAssessInput:
    """かかりつけ薬剤師要件の評価入力。"""

    store_id: str
    as_of: date


@dataclass(frozen=True, slots=True)
class StoredFamilyPharmacistAssessment:
    """永続化された要件評価と評価時点の入力・算定根拠。"""

    id: str
    staff_id: str
    store_id: str
    as_of: date
    weekly_hours: Decimal
    store_tenure_start: date
    experience_years: Decimal
    certified_pharmacist_verified: bool
    community_activity_verified: bool
    full_time_average_tenure_years: Decimal
    managing_pharmacist_tenure_years: Decimal
    person_missing: tuple[str, ...]
    store_missing: tuple[str, ...]
    unverified_evidence_ids: tuple[str, ...]
    tenure_basis: str
    finalized: bool
    recorded_at: datetime
    recorded_by: str


@dataclass(frozen=True, slots=True)
class FamilyPharmacistAssessmentView:
    """かかりつけ薬剤師要件評価の公開表現。"""

    id: str
    staff_id: str
    store_id: str
    as_of: date
    weekly_hours: Decimal
    store_tenure_start: date
    experience_years: Decimal
    certified_pharmacist_verified: bool
    community_activity_verified: bool
    full_time_average_tenure_years: Decimal
    managing_pharmacist_tenure_years: Decimal
    person_missing: tuple[MissingFamilyPharmacistPersonRequirementLiteral, ...]
    store_missing: tuple[MissingFamilyPharmacistStoreRequirementLiteral, ...]
    unverified_evidence_ids: tuple[str, ...]
    tenure_basis: str
    finalized: bool
    recorded_at: datetime
    recorded_by: str | None


class StaffFamilyPharmacistPort(Protocol):
    """かかりつけ薬剤師要件の評価・確定・参照を提供する。"""

    def assess(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        data: FamilyPharmacistAssessInput,
    ) -> FamilyPharmacistAssessmentView: ...

    def finalize(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        assessment_id: str,
    ) -> FamilyPharmacistAssessmentView: ...

    def get_assessment(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
        assessment_id: str,
    ) -> FamilyPharmacistAssessmentView: ...

    def list_assessments(
        self,
        actor_id: str,
        tenant_id: str,
        staff_id: str,
    ) -> tuple[FamilyPharmacistAssessmentView, ...]: ...

    def list_vendor_assessments(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
    ) -> tuple[FamilyPharmacistAssessmentView, ...]: ...

    def get_vendor_assessment(
        self,
        actor_id: str,
        corporation_id: str,
        staff_id: str,
        assessment_id: str,
    ) -> FamilyPharmacistAssessmentView: ...


PharmacistMovementKindLiteral = Literal[
    "hire", "resignation", "transfer", "managing_pharmacist_change"
]
PharmacistNoticeRecipientKindLiteral = Literal[
    "regional_bureau", "health_center", "public_assistance", "independence_support", "other"
]
PharmacistNoticeStatusLiteral = Literal["preparing", "submitted", "accepted", "returned"]


@dataclass(frozen=True, slots=True)
class DraftPharmacistNoticeInput:
    """薬剤師異動届出の下書き入力。"""

    staff_id: str
    store_id: str
    movement_kind: PharmacistMovementKindLiteral
    recipient_kind: PharmacistNoticeRecipientKindLiteral
    recipient: str
    effective_date: date
    submission_deadline: date
    submission_copy_refs: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class PharmacistNoticeItem:
    """薬剤師異動届出の公開読取結果。"""

    id: str
    staff_id: str
    store_id: str
    movement_kind: PharmacistMovementKindLiteral
    recipient_kind: PharmacistNoticeRecipientKindLiteral
    recipient: str
    effective_date: date
    submission_deadline: date
    status: PharmacistNoticeStatusLiteral
    submission_copy_refs: tuple[str, ...]
    submitted_at: datetime | None
    accepted_at: datetime | None
    returned_at: datetime | None
    return_reason: str | None
    history: tuple[str, ...]
    is_accepted: bool


@dataclass(frozen=True, slots=True)
class SubmitPharmacistNoticeInput:
    """薬剤師異動届出の提出入力。提出控えを固定する。"""

    submission_copy_refs: tuple[str, ...] | None = None


@dataclass(frozen=True, slots=True)
class ReturnPharmacistNoticeInput:
    """薬剤師異動届出の差戻し入力。"""

    return_reason: str


@dataclass(frozen=True, slots=True)
class ListPharmacistNoticesQuery:
    """薬剤師異動届出履歴の絞込条件。"""

    store_id: str | None = None
    staff_id: str | None = None
    movement_kind: PharmacistMovementKindLiteral | None = None
    recipient_kind: PharmacistNoticeRecipientKindLiteral | None = None
    status: PharmacistNoticeStatusLiteral | None = None


class PharmacistNoticeCommandPort(Protocol):
    """薬剤師異動届出の更新を実行する。"""

    def draft_notice(
        self,
        data: DraftPharmacistNoticeInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacistNoticeItem: ...

    def submit_notice(
        self,
        notice_id: str,
        data: SubmitPharmacistNoticeInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacistNoticeItem: ...

    def accept_notice(
        self,
        notice_id: str,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacistNoticeItem: ...

    def return_notice(
        self,
        notice_id: str,
        data: ReturnPharmacistNoticeInput,
        *,
        actor_user_id: str,
        scope_type: str,
        tenant_id: str | None,
    ) -> PharmacistNoticeItem: ...


class PharmacistNoticeQueryPort(Protocol):
    """薬剤師異動届出の履歴を参照する。"""

    def list_notices(
        self,
        query: ListPharmacistNoticesQuery,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> tuple[PharmacistNoticeItem, ...]: ...

    def get_notice(
        self,
        notice_id: str,
        *,
        scope_type: str,
        tenant_id: str | None,
        actor_user_id: str | None = None,
    ) -> PharmacistNoticeItem: ...
