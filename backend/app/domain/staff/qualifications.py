"""スタッフの資格情報と有効期間。"""

from dataclasses import dataclass
from decimal import Decimal

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime, MaskedPiiString, NonEmptyString
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.identifiers import StaffId


class QualificationKind(NonEmptyString):
    """資格を分類する名称。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 100:
            raise DomainValidationError("資格種別を確認してください。", details={"field": "kind"})


class QualificationIdentifier(MaskedPiiString):
    """資格の登録番号等を表す。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 100:
            raise DomainValidationError(
                "資格の識別情報を確認してください。", details={"field": "identifier"}
            )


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
