"""法人テナントに属するスタッフの基本情報。"""

import itertools
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from decimal import Decimal

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.exceptions import InvalidPharmacistRegulatoryNoticeError
from app.domain.staff.identifiers import (
    FamilyPharmacistAssessmentId,
    PharmacistRegulatoryNoticeId,
    StaffId,
    StaffLeaveId,
)
from app.domain.staff.primitives import (
    DevelopmentTitle,
    EvaluationFramework,
    EvidenceReference,
    OrganizerName,
    QualificationIdentifier,
    QualificationKind,
    StaffContact,
    StaffNamePart,
    StaffRelationLabel,
    VerificationNote,
)
from app.domain.staff.value_objects import (
    DeclarationState,
    DevelopmentCategory,
    FamilyPharmacistRequirementInput,
    LeaveCategory,
    MissingFamilyPharmacistPersonRequirement,
    MissingFamilyPharmacistStoreRequirement,
    PharmacistMovementKind,
    PharmacistNoticeRecipientKind,
    PharmacistNoticeStatus,
    StatutoryPostScope,
    StatutoryPostType,
    VerificationStatus,
    WorkKind,
    WorkSpan,
)
from app.domain.store.identifiers import StoreId


@dataclass(frozen=True, slots=True)
class Staff:
    """ログイン主体と区別してスタッフの人物情報を保持する。"""

    id: StaffId
    corporation_id: CorporationId
    user_id: UserId
    family_name: StaffNamePart
    given_name: StaffNamePart
    contact: StaffContact | None
    active: bool = True

    def change_profile(
        self, family_name: StaffNamePart, given_name: StaffNamePart, contact: StaffContact | None
    ) -> Staff:
        """所属と対応するアカウントを維持したまま基本情報を更新する。"""
        return replace(self, family_name=family_name, given_name=given_name, contact=contact)

    def deactivate(self) -> Staff:
        """過去記録からの参照を維持したまま利用停止にする。"""
        return replace(self, active=False)


# 以下は `appointments.py` からの逐語移設である。
@dataclass(frozen=True, slots=True)
class StaffAppointment:
    """許可の世代をまたいで、同じ店舗への就任を保持する。"""

    id: str
    staff_id: StaffId
    store_id: StoreId
    period: EffectiveDateRange
    tenure: EffectiveDateRange
    weekly_hours: Decimal
    declaration: DeclarationState
    recorded_at: AwareDatetime

    def __post_init__(self) -> None:
        if not self.weekly_hours.is_finite() or self.weekly_hours < 0 or self.weekly_hours > 168:
            raise DomainValidationError(
                "週勤務時間は0時間以上168時間以下で指定してください。",
                details={"field": "weekly_hours"},
            )
        if not self.tenure.contains(self.period.valid_from) or (
            self.tenure.valid_to is not None
            and (self.period.valid_to is None or self.period.valid_to > self.tenure.valid_to)
        ):
            raise DomainValidationError(
                "就任期間は在籍期間内で指定してください。",
                details={"field": "valid_from"},
            )

    def conflicts_with(self, other: StaffAppointment) -> bool:
        """同じスタッフの別店舗への兼務に該当するかを判定する。"""
        return (
            self.staff_id == other.staff_id
            and self.store_id != other.store_id
            and self.period.overlaps(other.period)
        )

    def conflicts_on_store(self, other: StaffAppointment) -> bool:
        """同じ店舗での重複就任（1店舗1名専任違反）に該当するかを判定する。"""
        return (
            self.id != other.id
            and self.store_id == other.store_id
            and self.period.overlaps(other.period)
        )


# 以下は `attendance.py` からの逐語移設である。
@dataclass(frozen=True, slots=True)
class WorkRecord:
    """一つの勤務予定・実績の改訂。"""

    id: str
    staff_id: StaffId
    store_id: StoreId
    kind: WorkKind
    span: WorkSpan
    breaks: tuple[WorkSpan, ...]
    confirmed: bool
    recorded_at: AwareDatetime

    def __post_init__(self) -> None:
        if self.kind == WorkKind.PLANNED and self.confirmed:
            raise DomainValidationError("勤務予定を実績として確認することはできません。")
        ordered = tuple(sorted(self.breaks, key=lambda span: span.start))
        if any(item.start < self.span.start or item.end > self.span.end for item in ordered):
            raise DomainValidationError("休憩は勤務時間内で指定してください。")
        if any(a.overlaps(b) for a, b in itertools.pairwise(ordered)):
            raise DomainValidationError("休憩時間が重複しています。")
        object.__setattr__(self, "breaks", ordered)


# 以下は `relations.py` からの逐語移設である。
STANDARD_EMPLOYMENT_CATEGORIES: tuple[str, ...] = (
    "full_time",
    "part_time",
    "dispatch",
    "outsourced",
    "intern",
)
ASSIGNMENT_CATEGORIES: tuple[str, ...] = ("regular", "support", "intern", "other")


@dataclass(frozen=True, slots=True)
class StaffRelation:
    """一つの所属契約または配属の有効期間と内容。"""

    id: str
    staff_id: StaffId
    category: StaffRelationLabel
    period: EffectiveDateRange
    recorded_at: AwareDatetime
    store_id: StoreId | None = None
    cancelled: bool = False

    def __post_init__(self) -> None:
        if type(self.cancelled) is not bool:
            raise DomainValidationError(
                "取消状態は真偽値で指定してください。", details={"field": "cancelled"}
            )
        if self.store_id is not None and self.category.value in {"主配属", "副配属", "主", "副"}:
            raise DomainValidationError(
                "店舗配属に主・副の区分はありません。", details={"field": "category"}
            )

    def end(self, end_date: date, recorded_at: AwareDatetime) -> StaffRelation:
        """過去の改訂を保ったまま有効期間を終了する。"""
        if self.cancelled:
            raise DomainConflictError("取消済みの所属・配属は終了できません。")
        return replace(self, period=self.period.close_at(end_date), recorded_at=recorded_at)

    def cancel(self, recorded_at: AwareDatetime) -> StaffRelation:
        """誤登録として取消を表す新しい改訂を返す。有効期間は変更しない。"""
        if self.cancelled:
            raise DomainConflictError("取消済みの所属・配属は再度取り消せません。")
        return replace(self, cancelled=True, recorded_at=recorded_at)


# 以下は `statutory_posts.py` からの逐語移設である。
@dataclass(frozen=True, slots=True)
class StatutoryPostAssignment:
    """法人または店舗単位の法定・責任者ポスト就任記録。"""

    id: str
    tenant_id: TenantId
    post_type: StatutoryPostType
    scope_type: StatutoryPostScope
    store_id: StoreId | None
    staff_id: StaffId
    user_id: UserId
    valid_from: date
    valid_to: date | None
    appointed_by: UserId
    appointed_at: AwareDatetime
    ended_by: UserId | None = None
    ended_at: AwareDatetime | None = None

    def __post_init__(self) -> None:
        if self.scope_type != self.post_type.allowed_scope():
            raise DomainValidationError(
                f"ポスト {self.post_type.value} は "
                f"{self.scope_type.value} スコープで設定できません。",
                code="INVALID_STATUTORY_POST_SCOPE",
            )
        if self.scope_type == StatutoryPostScope.CORPORATION and self.store_id is not None:
            raise DomainValidationError(
                "法人単位の法定ポストには店舗IDを指定できません。",
                code="INVALID_STATUTORY_POST_SCOPE",
            )
        if self.scope_type == StatutoryPostScope.STORE and self.store_id is None:
            raise DomainValidationError(
                "店舗単位の法定ポストには店舗IDが必須です。",
                code="INVALID_STATUTORY_POST_SCOPE",
            )
        if self.valid_to is not None and self.valid_from > self.valid_to:
            raise DomainValidationError(
                "就任期間の終了日は開始日以降で指定してください。",
                code="INVALID_STATUTORY_POST_PERIOD",
            )

    def is_active(self) -> bool:
        """未終了で現在有効な就任かどうかを返す。"""
        return self.ended_at is None

    def end(
        self,
        *,
        actor_id: UserId,
        at: AwareDatetime,
        end_date: date | None = None,
    ) -> StatutoryPostAssignment:
        """就任を終了済みに遷移させる。"""
        if self.ended_at is not None:
            return self
        next_valid_to = max(self.valid_from, end_date) if end_date is not None else self.valid_to
        return replace(
            self,
            valid_to=next_valid_to,
            ended_by=actor_id,
            ended_at=at,
        )


# 以下は `leave.py` からの逐語移設である。署名が異なるためヘルパー名に `_leave` を付す。
def _validate_date_leave(value: date, *, field: str) -> None:
    """datetime（date のサブクラス）を除外し、純粋な date 型であることを検証する。"""
    if not isinstance(value, date) or isinstance(value, datetime):
        raise DomainValidationError(
            "休業日は日付で指定してください。",
            details={"field": field},
        )


@dataclass(frozen=True, slots=True)
class StaffLeaveRecord:
    """スタッフ一人の休業と復職を保持する記録。

    休業期間は ``start_date`` から終了日までを両端を含む期間として扱う。
    終了日は、復職済みの記録では復職日とし、復職前の記録では休業終了日とする。
    休業終了日も復職日も未定の場合は、期間は未終了（継続中）として扱う。
    """

    id: StaffLeaveId
    staff_id: StaffId
    category: LeaveCategory
    store_id: StoreId
    start_date: date
    end_date: date | None = None
    return_date: date | None = None
    return_store_id: StoreId | None = None
    recorded_at: AwareDatetime | None = None

    def __post_init__(self) -> None:
        _validate_date_leave(self.start_date, field="start_date")
        if self.end_date is not None:
            _validate_date_leave(self.end_date, field="end_date")
            if self.end_date < self.start_date:
                raise DomainValidationError(
                    "休業終了日は休業開始日以降の日付である必要があります。",
                    details={"field": "end_date"},
                )
        if self.return_date is not None:
            _validate_date_leave(self.return_date, field="return_date")
            if self.return_date < self.start_date:
                raise DomainValidationError(
                    "復職日は休業開始日以降の日付である必要があります。",
                    details={"field": "return_date"},
                )
        if (self.return_date is None) != (self.return_store_id is None):
            raise DomainValidationError(
                "復職日と復職先店舗は合わせて指定してください。",
                details={"field": "return_date"},
            )

    @property
    def effective_end_date(self) -> date | None:
        """期間判定で使う終了日を返す（未定なら ``None``）。"""
        if self.return_date is not None:
            return self.return_date
        return self.end_date

    @property
    def is_same_store_return(self) -> bool:
        """休業前の店舗と同一店舗への復職であるかを返す。"""
        return self.return_store_id is not None and self.return_store_id == self.store_id

    def record_return(self, return_date: date, return_store_id: StoreId) -> StaffLeaveRecord:
        """復職日と復職先店舗を記録した新しい記録を返す。"""
        if self.return_date is not None:
            raise DomainValidationError(
                "復職日はすでに記録されています。",
                details={"field": "return_date"},
            )
        return replace(self, return_date=return_date, return_store_id=return_store_id)

    def overlaps(self, other: StaffLeaveRecord) -> bool:
        """他の休業記録と期間が重なるかを判定する（両端を含むため境界日も重なる）。"""
        self_end = self.effective_end_date or date.max
        other_end = other.effective_end_date or date.max
        return self.start_date <= other_end and other.start_date <= self_end

    def conflicts_with(self, other: StaffLeaveRecord) -> bool:
        """同じスタッフの別の休業記録と期間が重なるかを判定する。"""
        return self.id != other.id and self.staff_id == other.staff_id and self.overlaps(other)

    def carries_over_tenure_to(self, store_id: StoreId) -> bool:
        """同一店舗への復職として店舗在籍期間の合算対象になるかを判定する。"""
        return self.is_same_store_return and store_id == self.store_id


# 以下は `family_pharmacist_assessment.py` からの逐語移設である。
@dataclass(frozen=True, slots=True)
class FamilyPharmacistAssessment:
    """本人・店舗の不足と未確認根拠を分離して保持する要件評価。"""

    id: FamilyPharmacistAssessmentId
    person_missing: tuple[MissingFamilyPharmacistPersonRequirement, ...]
    store_missing: tuple[MissingFamilyPharmacistStoreRequirement, ...]
    unverified_evidence_ids: tuple[str, ...]
    finalized: bool = False

    def __post_init__(self) -> None:
        if self.finalized and (
            self.person_missing or self.store_missing or self.unverified_evidence_ids
        ):
            raise DomainValidationError(
                "不足項目または未確認根拠がある評価は確定できません。",
                details={"assessment_id": self.id.value},
            )

    @classmethod
    def assess(
        cls,
        *,
        id: FamilyPharmacistAssessmentId,
        requirement_input: FamilyPharmacistRequirementInput,
    ) -> FamilyPharmacistAssessment:
        """確認済み入力から本人・店舗・未確認根拠を分けた評価を生成する。"""
        from app.domain.staff.services import evaluate_family_pharmacist_requirements

        person_missing, store_missing = evaluate_family_pharmacist_requirements(requirement_input)
        return cls(
            id=id,
            person_missing=person_missing,
            store_missing=store_missing,
            unverified_evidence_ids=requirement_input.unverified_evidence_ids,
        )

    def finalize(self) -> FamilyPharmacistAssessment:
        """不足と未確認根拠がなければ確定する。"""
        if self.finalized:
            raise DomainConflictError(
                "確定済みの評価は再確定できません。",
                details={"assessment_id": self.id.value},
            )
        if self.person_missing or self.store_missing or self.unverified_evidence_ids:
            raise DomainValidationError(
                "不足項目または未確認根拠があるため確定できません。",
                details={"assessment_id": self.id.value},
            )
        return replace(self, finalized=True)


# 以下は `professional_development.py` からの逐語移設である。
@dataclass(frozen=True, slots=True)
class ProfessionalDevelopmentRecord:
    """資格更新・研修・地域活動実績の一つの改訂。"""

    id: str
    staff_id: StaffId
    category: DevelopmentCategory
    title: DevelopmentTitle
    organizer: OrganizerName
    occurred_on: date
    period: EffectiveDateRange
    evaluation_framework: EvaluationFramework
    evidence_reference: EvidenceReference | None
    verification_status: VerificationStatus
    verified_by: UserId | None
    verified_at: AwareDatetime | None
    verification_note: VerificationNote | None
    recorded_at: AwareDatetime

    def __post_init__(self) -> None:
        if self.verification_status == VerificationStatus.VERIFIED:
            if self.evidence_reference is None:
                raise DomainValidationError(
                    "証憑（根拠）が未登録の実績は確認済みにできません。",
                    details={"field": "evidence_reference"},
                )
            if self.verified_by is None or self.verified_at is None:
                raise DomainValidationError(
                    "確認済みとする場合は確認者と確認日時が必要です。",
                    details={"field": "verification_status"},
                )
        elif self.verification_status == VerificationStatus.UNVERIFIED:
            if self.verified_by is not None or self.verified_at is not None:
                raise DomainValidationError(
                    "未確認状態では確認者および確認日時を設定できません。",
                    details={"field": "verification_status"},
                )
        elif self.verification_status == VerificationStatus.REJECTED and (
            self.verified_by is None or self.verified_at is None
        ):
            raise DomainValidationError(
                "差戻しとする場合は確認者と確認日時が必要です。",
                details={"field": "verification_status"},
            )

    def is_verified_at(self, target_date: date) -> bool:
        """指定日に有効かつ確認済みであるかを判定する（未確認実績は集計対象外）。"""
        return self.verification_status == VerificationStatus.VERIFIED and self.period.contains(
            target_date
        )


# 以下は `qualifications.py` からの逐語移設である。
@dataclass(frozen=True, slots=True)
class StaffQualification:
    """時点照会に使う資格の一つの改訂。"""

    id: str
    staff_id: StaffId
    kind: QualificationKind
    identifier: QualificationIdentifier
    experience_years: Decimal
    period: EffectiveDateRange
    recorded_at: AwareDatetime

    def __post_init__(self) -> None:
        if not self.experience_years.is_finite() or self.experience_years < 0:
            raise DomainValidationError(
                "経験年数は0以上の有限値を指定してください。",
                details={"field": "experience_years"},
            )


# 以下は `regulatory_notices.py` からの逐語移設である。
_MAX_NOTICE_TEXT_LENGTH = 512
_MAX_NOTICE_REF_LENGTH = 512


def _require_non_blank_notice(
    value: str, *, label: str, field_name: str, max_length: int = _MAX_NOTICE_TEXT_LENGTH
) -> str:
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise InvalidPharmacistRegulatoryNoticeError(
            f"{label}は空白を含まない文字列で指定してください。",
            details={"field": field_name},
        )
    if len(value) > max_length:
        raise InvalidPharmacistRegulatoryNoticeError(
            f"{label}は {max_length} 文字以内で指定してください。",
            details={"field": field_name},
        )
    return value


def _validate_notice_refs(refs: tuple[str, ...]) -> tuple[str, ...]:
    normalized = tuple(
        _require_non_blank_notice(
            ref,
            label="提出控え参照",
            field_name="submission_copy_refs",
            max_length=_MAX_NOTICE_REF_LENGTH,
        )
        for ref in refs
    )
    if len(set(normalized)) != len(normalized):
        raise InvalidPharmacistRegulatoryNoticeError(
            "提出控え参照は重複できません。",
            details={"field": "submission_copy_refs"},
        )
    return normalized


def _validate_date_notice(value: date, *, field_name: str, label: str) -> None:
    if not isinstance(value, date) or isinstance(value, datetime):
        raise InvalidPharmacistRegulatoryNoticeError(
            f"{label}は日付で指定してください。",
            details={"field": field_name},
        )


@dataclass(frozen=True, slots=True)
class PharmacistRegulatoryNotice:
    """一つの薬剤師異動に対し提出先ごとに提出・受理を追跡する行政届出。

    提出控えは提出時点で固定され、提出後は直接変更できない。
    差戻し後は新しい提出控えで再提出する。提出控えがない届出を受理済みにはしない。
    """

    id: PharmacistRegulatoryNoticeId
    staff_id: StaffId
    store_id: StoreId
    movement_kind: PharmacistMovementKind
    recipient_kind: PharmacistNoticeRecipientKind
    recipient: str
    effective_date: date
    submission_deadline: date
    status: PharmacistNoticeStatus
    created_at: AwareDatetime
    submission_copy_refs: tuple[str, ...] = ()
    submitted_at: AwareDatetime | None = None
    accepted_at: AwareDatetime | None = None
    returned_at: AwareDatetime | None = None
    return_reason: str | None = None
    _history: tuple[str, ...] = field(default=(), repr=False)

    def __post_init__(self) -> None:
        _validate_date_notice(self.effective_date, field_name="effective_date", label="異動発生日")
        _validate_date_notice(
            self.submission_deadline, field_name="submission_deadline", label="提出期限"
        )
        _require_non_blank_notice(self.recipient, label="提出先", field_name="recipient")
        object.__setattr__(
            self, "submission_copy_refs", _validate_notice_refs(tuple(self.submission_copy_refs))
        )
        if self.submission_deadline < self.effective_date:
            raise InvalidPharmacistRegulatoryNoticeError(
                "提出期限は異動発生日以降を指定してください。",
                details={"field": "submission_deadline"},
            )
        if self.status in (
            PharmacistNoticeStatus.SUBMITTED,
            PharmacistNoticeStatus.ACCEPTED,
            PharmacistNoticeStatus.RETURNED,
        ):
            if not self.submission_copy_refs:
                raise InvalidPharmacistRegulatoryNoticeError(
                    "提出後の届出には提出控えが必要です。",
                    details={"field": "submission_copy_refs"},
                )
            if self.submitted_at is None:
                raise InvalidPharmacistRegulatoryNoticeError(
                    "提出後の届出には提出日時が必要です。",
                    details={"field": "submitted_at"},
                )
        if self.status is PharmacistNoticeStatus.ACCEPTED and self.accepted_at is None:
            raise InvalidPharmacistRegulatoryNoticeError(
                "受理済みの届出には受理日時が必要です。",
                details={"field": "accepted_at"},
            )
        if self.status is PharmacistNoticeStatus.RETURNED:
            if self.returned_at is None:
                raise InvalidPharmacistRegulatoryNoticeError(
                    "差戻し済みの届出には差戻し日時が必要です。",
                    details={"field": "returned_at"},
                )
            if self.return_reason is None or not self.return_reason.strip():
                raise InvalidPharmacistRegulatoryNoticeError(
                    "差戻しには差戻し理由が必要です。",
                    details={"field": "return_reason"},
                )

    @classmethod
    def draft(
        cls,
        *,
        id: PharmacistRegulatoryNoticeId,
        staff_id: StaffId,
        store_id: StoreId,
        movement_kind: PharmacistMovementKind,
        recipient_kind: PharmacistNoticeRecipientKind,
        recipient: str,
        effective_date: date,
        submission_deadline: date,
        created_at: AwareDatetime,
        submission_copy_refs: tuple[str, ...] = (),
    ) -> PharmacistRegulatoryNotice:
        """準備中の届出を生成する。提出前は受理済みとして扱わない。"""
        return cls(
            id=id,
            staff_id=staff_id,
            store_id=store_id,
            movement_kind=movement_kind,
            recipient_kind=recipient_kind,
            recipient=recipient,
            effective_date=effective_date,
            submission_deadline=submission_deadline,
            status=PharmacistNoticeStatus.PREPARING,
            created_at=created_at,
            submission_copy_refs=tuple(submission_copy_refs),
        )

    @property
    def history(self) -> tuple[str, ...]:
        """遷移履歴を返す（提出・受理・差戻し・再提出の記録）。"""
        return self._history

    @property
    def movement_key(self) -> tuple[str, str, str]:
        """同一異動を束ねるキー（対象者・異動種別・発生日）を返す。"""
        return (self.staff_id.value, self.movement_kind.value, self.effective_date.isoformat())

    def _require_status(self, allowed: tuple[PharmacistNoticeStatus, ...], *, action: str) -> None:
        if self.status not in allowed:
            raise InvalidPharmacistRegulatoryNoticeError(
                f"{action}は現在の状態 ({self.status.value}) では実行できません。",
                details={
                    "notice_id": self.id.value,
                    "status": self.status.value,
                    "action": action,
                },
            )

    def submit(
        self,
        *,
        submitted_at: AwareDatetime,
        submission_copy_refs: tuple[str, ...] | None = None,
    ) -> PharmacistRegulatoryNotice:
        """準備中・差戻し中の届出を提出し、提出控えを固定する。"""
        self._require_status(
            (PharmacistNoticeStatus.PREPARING, PharmacistNoticeStatus.RETURNED),
            action="届出の提出",
        )
        if submitted_at.value < self.created_at.value:
            raise InvalidPharmacistRegulatoryNoticeError(
                "提出日時は作成日時以降を指定してください。",
                details={"field": "submitted_at"},
            )
        refs = (
            _validate_notice_refs(tuple(submission_copy_refs))
            if submission_copy_refs is not None
            else tuple(self.submission_copy_refs)
        )
        if not refs:
            raise InvalidPharmacistRegulatoryNoticeError(
                "届出の提出には提出控えを1件以上指定してください。",
                details={"field": "submission_copy_refs"},
            )
        is_resubmit = self.status is PharmacistNoticeStatus.RETURNED
        return replace(
            self,
            status=PharmacistNoticeStatus.SUBMITTED,
            submission_copy_refs=refs,
            submitted_at=submitted_at,
            accepted_at=None,
            returned_at=None,
            return_reason=None,
            _history=(*self._history, "resubmitted" if is_resubmit else "submitted"),
        )

    def accept(self, *, accepted_at: AwareDatetime) -> PharmacistRegulatoryNotice:
        """提出済みの届出を提出先の受理済みとして確定する。"""
        self._require_status((PharmacistNoticeStatus.SUBMITTED,), action="届出の受理")
        assert self.submitted_at is not None  # __post_init__ が保証する
        if accepted_at.value < self.submitted_at.value:
            raise InvalidPharmacistRegulatoryNoticeError(
                "受理日時は提出日時以降を指定してください。",
                details={"field": "accepted_at"},
            )
        if not self.submission_copy_refs:
            raise InvalidPharmacistRegulatoryNoticeError(
                "提出控えがない届出を受理済みとして扱えません。",
                details={"field": "submission_copy_refs"},
            )
        return replace(
            self,
            status=PharmacistNoticeStatus.ACCEPTED,
            accepted_at=accepted_at,
            _history=(*self._history, "accepted"),
        )

    def return_for_correction(
        self, *, returned_at: AwareDatetime, return_reason: str
    ) -> PharmacistRegulatoryNotice:
        """提出済みの届出を差戻し、差戻し理由を記録する。再提出まで提出控えは固定される。"""
        self._require_status((PharmacistNoticeStatus.SUBMITTED,), action="届出の差戻し")
        assert self.submitted_at is not None  # __post_init__ が保証する
        if returned_at.value < self.submitted_at.value:
            raise InvalidPharmacistRegulatoryNoticeError(
                "差戻し日時は提出日時以降を指定してください。",
                details={"field": "returned_at"},
            )
        reason = _require_non_blank_notice(
            return_reason, label="差戻し理由", field_name="return_reason"
        )
        return replace(
            self,
            status=PharmacistNoticeStatus.RETURNED,
            returned_at=returned_at,
            return_reason=reason,
            _history=(*self._history, "returned"),
        )

    def is_accepted(self) -> bool:
        """受理済みとして扱えるかを返す。提出控えがない届出は受理済みにしない。"""
        return self.status is PharmacistNoticeStatus.ACCEPTED and bool(self.submission_copy_refs)
