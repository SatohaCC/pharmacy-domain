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
    role: str | None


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
    role: str | None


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


class StaffSchedulePort(Protocol):
    """店舗単位の営業時間権限と改訂を扱う。"""

    def set_access(
        self, actor_id: str, tenant_id: str, staff_id: str, store_id: str, *, enabled: bool
    ) -> None: ...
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


@dataclass(frozen=True, slots=True)
class StaffAppointmentView:
    """就任の改訂と記録者を表す。"""

    id: str
    data: StaffAppointmentInput
    recorded_at: datetime
    recorded_by: str | None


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


@dataclass(frozen=True, slots=True)
class StaffFteInput:
    """制度の目的・版と対象期間、分母・丸めを指定する。"""

    purpose: str
    rule_version: str
    period: WorkSpanData
    denominator_hours: Decimal
    decimal_places: int
    rounding: Literal["down", "half_up", "up"]
    recorded_as_of: datetime | None = None


@dataclass(frozen=True, slots=True)
class StaffFteContribution:
    """集計根拠となった確認済み実績の改訂。"""

    work_id: str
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
