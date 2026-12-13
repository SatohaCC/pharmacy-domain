"""スタッフの資格更新・研修・地域活動実績のドメインモデル。"""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum

from app.domain.auth.identifiers import UserId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime, NonEmptyString
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.identifiers import StaffId


class DevelopmentCategory(StrEnum):
    """研修・地域活動・認定資格更新の区分。"""

    CERTIFICATION_RENEWAL = "certification_renewal"
    TRAINING = "training"
    COMMUNITY_ACTIVITY = "community_activity"


class VerificationStatus(StrEnum):
    """実績・資格更新の根拠確認状態。"""

    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    REJECTED = "rejected"


class DevelopmentTitle(NonEmptyString):
    """研修名・認定資格名・地域活動名。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 150:
            raise DomainValidationError(
                "実績または資格更新の名称は150文字以内の表示可能な文字列で指定してください。",
                details={"field": "title"},
            )


class OrganizerName(NonEmptyString):
    """主催者または認定機関の名称。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 150:
            raise DomainValidationError(
                "主催者・認定機関は150文字以内の表示可能な文字列で指定してください。",
                details={"field": "organizer"},
            )


class EvaluationFramework(NonEmptyString):
    """実績を利用する評価制度の区分名。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 100:
            raise DomainValidationError(
                "利用する評価制度は100文字以内の表示可能な文字列で指定してください。",
                details={"field": "evaluation_framework"},
            )


class EvidenceReference(NonEmptyString):
    """証憑番号・保管場所・URL などの根拠情報。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 255:
            raise DomainValidationError(
                "証憑情報は255文字以内の表示可能な文字列で指定してください。",
                details={"field": "evidence_reference"},
            )


class VerificationNote(NonEmptyString):
    """確認または差戻し時の補足メモ。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 500:
            raise DomainValidationError(
                "確認メモは500文字以内の表示可能な文字列で指定してください。",
                details={"field": "verification_note"},
            )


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
