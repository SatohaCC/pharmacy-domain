"""定期行政報告と医療安全点検のドメイン単体テスト。"""

from datetime import date, datetime

import pytest

from app.domain.facility_compliance.entities import (
    MedicalSafetyInspection,
    PeriodicRegulatoryReport,
)
from app.domain.facility_compliance.exceptions import InvalidPeriodicReportError
from app.domain.facility_compliance.identifiers import (
    MedicalSafetyInspectionId,
    PeriodicRegulatoryReportId,
)
from app.domain.facility_compliance.value_objects import (
    MedicalSafetyInspectionItem,
    MedicalSafetyInspectionItemResult,
    PeriodicReportKind,
    PeriodicReportStatus,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.identifiers import StoreId


def _at(raw: str) -> AwareDatetime:
    return AwareDatetime(datetime.fromisoformat(raw))


def _draft(kind: PeriodicReportKind = PeriodicReportKind.G_MIS) -> PeriodicRegulatoryReport:
    return PeriodicRegulatoryReport.draft(
        id=PeriodicRegulatoryReportId("report-001"),
        kind=kind,
        store_id=StoreId("store-1"),
        target_period_start=date(2025, 4, 1),
        target_period_end=date(2026, 3, 31),
        submission_deadline=date(2026, 5, 31),
        recipient="地方厚生局",
        created_at=_at("2026-04-01T00:00:00+00:00"),
        submission_copy_refs=("copy-draft-1",),
    )


def test_submit_requires_submission_copy_and_freezes_it() -> None:
    """提出には提出控えが必要であり、提出後は直接変更できないことを検証する。"""
    draft = _draft()

    # Act
    submitted = draft.submit(
        submitted_at=_at("2026-05-01T00:00:00+00:00"),
        submission_copy_refs=("copy-final-1",),
    )

    # Assert
    assert submitted.status is PeriodicReportStatus.SUBMITTED
    assert submitted.submission_copy_refs == ("copy-final-1",)
    assert submitted.is_accepted() is False
    with pytest.raises(InvalidPeriodicReportError):
        submitted.submit(
            submitted_at=_at("2026-05-02T00:00:00+00:00"),
            submission_copy_refs=("copy-changed",),
        )

    with pytest.raises(InvalidPeriodicReportError):
        _draft().submit(
            submitted_at=_at("2026-05-01T00:00:00+00:00"),
            submission_copy_refs=(),
        )


def test_return_resubmit_and_accept_flow() -> None:
    """差戻し（理由必須）から再提出して受理する遷移を検証する。"""
    submitted = _draft(PeriodicReportKind.NARCOTICS_ANNUAL).submit(
        submitted_at=_at("2026-05-01T00:00:00+00:00")
    )

    with pytest.raises(InvalidPeriodicReportError):
        submitted.return_for_correction(
            returned_at=_at("2026-05-10T00:00:00+00:00"), return_reason=" "
        )

    returned = submitted.return_for_correction(
        returned_at=_at("2026-05-10T00:00:00+00:00"), return_reason="対象期間の誤り"
    )
    assert returned.status is PeriodicReportStatus.RETURNED
    assert returned.return_reason == "対象期間の誤り"
    assert returned.is_accepted() is False

    resubmitted = returned.submit(
        submitted_at=_at("2026-05-20T00:00:00+00:00"),
        submission_copy_refs=("copy-fixed-2",),
    )
    assert resubmitted.history == ("submitted", "returned", "resubmitted")

    accepted = resubmitted.accept(accepted_at=_at("2026-05-25T00:00:00+00:00"))
    assert accepted.status is PeriodicReportStatus.ACCEPTED
    assert accepted.is_accepted() is True
    assert accepted.history == ("submitted", "returned", "resubmitted", "accepted")


def test_invalid_period_and_double_submit_are_rejected() -> None:
    """対象期間の逆転と二重提出を拒否することを検証する。"""
    with pytest.raises(InvalidPeriodicReportError):
        PeriodicRegulatoryReport.draft(
            id=PeriodicRegulatoryReportId("report-002"),
            kind=PeriodicReportKind.JULY_PERIODIC,
            store_id=StoreId("store-1"),
            target_period_start=date(2026, 3, 31),
            target_period_end=date(2025, 4, 1),
            submission_deadline=date(2026, 7, 31),
            recipient="保健所",
            created_at=_at("2026-04-01T00:00:00+00:00"),
        )

    submitted = _draft().submit(submitted_at=_at("2026-05-01T00:00:00+00:00"))
    with pytest.raises(InvalidPeriodicReportError):
        submitted.submit(submitted_at=_at("2026-05-02T00:00:00+00:00"))
    with pytest.raises(InvalidPeriodicReportError):
        submitted.accept(accepted_at=_at("2026-04-01T00:00:00+00:00"))


def test_medical_safety_inspection_validation_and_non_compliance() -> None:
    """医療安全点検の項目検証と不適合検出を検証する。"""
    inspection = MedicalSafetyInspection(
        id=MedicalSafetyInspectionId("inspection-001"),
        store_id=StoreId("store-1"),
        target_period_start=date(2026, 4, 1),
        target_period_end=date(2026, 6, 30),
        inspected_at=_at("2026-07-01T00:00:00+00:00"),
        inspected_by="manager-1",
        guideline_ref="医療安全管理指針2026",
        items=(
            MedicalSafetyInspectionItem(
                item_code="safety-01",
                item_name="インシデント報告手順",
                result=MedicalSafetyInspectionItemResult.COMPLIANT,
            ),
            MedicalSafetyInspectionItem(
                item_code="safety-02",
                item_name="手順書の周知",
                result=MedicalSafetyInspectionItemResult.NON_COMPLIANT,
                note="掲示が未実施",
            ),
        ),
        procedure_refs=("手順書-01",),
        findings=("周知不足を是正すること",),
    )
    assert inspection.has_non_compliance() is True
    assert [item.item_code for item in inspection.non_compliant_items()] == ["safety-02"]

    with pytest.raises(InvalidPeriodicReportError):
        MedicalSafetyInspection(
            id=MedicalSafetyInspectionId("inspection-002"),
            store_id=StoreId("store-1"),
            target_period_start=date(2026, 4, 1),
            target_period_end=date(2026, 6, 30),
            inspected_at=_at("2026-07-01T00:00:00+00:00"),
            inspected_by="manager-1",
            guideline_ref="医療安全管理指針2026",
            items=(),
        )

    with pytest.raises(InvalidPeriodicReportError):
        MedicalSafetyInspection(
            id=MedicalSafetyInspectionId("inspection-003"),
            store_id=StoreId("store-1"),
            target_period_start=date(2026, 4, 1),
            target_period_end=date(2026, 6, 30),
            inspected_at=_at("2026-07-01T00:00:00+00:00"),
            inspected_by="manager-1",
            guideline_ref="医療安全管理指針2026",
            items=(
                MedicalSafetyInspectionItem(
                    item_code="safety-01",
                    item_name="手順",
                    result=MedicalSafetyInspectionItemResult.COMPLIANT,
                ),
                MedicalSafetyInspectionItem(
                    item_code="safety-01",
                    item_name="手順2",
                    result=MedicalSafetyInspectionItemResult.COMPLIANT,
                ),
            ),
        )
