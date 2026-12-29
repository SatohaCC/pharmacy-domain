"""資格更新・研修・地域活動実績ドメインモデルの単体テスト。"""

from datetime import UTC, date, datetime

import pytest

from app.domain.auth.identifiers import UserId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.staff.entities import ProfessionalDevelopmentRecord
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import (
    DevelopmentTitle,
    EvaluationFramework,
    EvidenceReference,
    OrganizerName,
)
from app.domain.staff.value_objects import (
    DevelopmentCategory,
    VerificationStatus,
)


def _now() -> AwareDatetime:
    return AwareDatetime(datetime(2026, 4, 1, 9, 0, tzinfo=UTC))


def test_verified_record_requires_evidence_reference() -> None:
    with pytest.raises(DomainValidationError, match="証憑（根拠）が未登録"):
        ProfessionalDevelopmentRecord(
            id="pd-1",
            staff_id=StaffId("staff-1"),
            category=DevelopmentCategory.TRAINING,
            title=DevelopmentTitle("地域包括ケア学術研修"),
            organizer=OrganizerName("日本薬剤師会"),
            occurred_on=date(2026, 3, 15),
            period=EffectiveDateRange(date(2026, 3, 15), date(2027, 3, 15)),
            evaluation_framework=EvaluationFramework("かかりつけ薬剤師"),
            evidence_reference=None,
            verification_status=VerificationStatus.VERIFIED,
            verified_by=UserId("admin-1"),
            verified_at=_now(),
            verification_note=None,
            recorded_at=_now(),
        )


def test_unverified_record_rejects_verifier_metadata() -> None:
    with pytest.raises(DomainValidationError, match="未確認状態では確認者"):
        ProfessionalDevelopmentRecord(
            id="pd-2",
            staff_id=StaffId("staff-1"),
            category=DevelopmentCategory.COMMUNITY_ACTIVITY,
            title=DevelopmentTitle("地域健康教室"),
            organizer=OrganizerName("地域薬剤師会"),
            occurred_on=date(2026, 3, 20),
            period=EffectiveDateRange(date(2026, 3, 20), None),
            evaluation_framework=EvaluationFramework("地域支援体制加算"),
            evidence_reference=EvidenceReference("EVID-001"),
            verification_status=VerificationStatus.UNVERIFIED,
            verified_by=UserId("admin-1"),
            verified_at=_now(),
            verification_note=None,
            recorded_at=_now(),
        )


def test_is_verified_at_excludes_unverified_and_out_of_period_records() -> None:
    unverified = ProfessionalDevelopmentRecord(
        id="pd-3",
        staff_id=StaffId("staff-1"),
        category=DevelopmentCategory.TRAINING,
        title=DevelopmentTitle("未確認研修"),
        organizer=OrganizerName("研修機構"),
        occurred_on=date(2026, 3, 1),
        period=EffectiveDateRange(date(2026, 3, 1), date(2027, 3, 1)),
        evaluation_framework=EvaluationFramework("かかりつけ薬剤師"),
        evidence_reference=EvidenceReference("EVID-002"),
        verification_status=VerificationStatus.UNVERIFIED,
        verified_by=None,
        verified_at=None,
        verification_note=None,
        recorded_at=_now(),
    )
    verified = ProfessionalDevelopmentRecord(
        id="pd-4",
        staff_id=StaffId("staff-1"),
        category=DevelopmentCategory.CERTIFICATION_RENEWAL,
        title=DevelopmentTitle("認定薬剤師更新"),
        organizer=OrganizerName("研修認証機構"),
        occurred_on=date(2026, 3, 1),
        period=EffectiveDateRange(date(2026, 3, 1), date(2027, 3, 1)),
        evaluation_framework=EvaluationFramework("かかりつけ薬剤師"),
        evidence_reference=EvidenceReference("CERT-999"),
        verification_status=VerificationStatus.VERIFIED,
        verified_by=UserId("admin-1"),
        verified_at=_now(),
        verification_note=None,
        recorded_at=_now(),
    )

    assert not unverified.is_verified_at(date(2026, 4, 1))
    assert verified.is_verified_at(date(2026, 4, 1))
    assert not verified.is_verified_at(date(2027, 3, 1))
