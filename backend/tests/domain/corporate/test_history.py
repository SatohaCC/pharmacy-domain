"""法人履歴の有効期間と記録日時の境界を検証する。"""

from datetime import UTC, date, datetime
from typing import Any, cast, get_type_hints

import pytest

from app.domain.corporate.entities import (
    Corporation,
    CorporationHistory,
    project_current_corporation,
    snapshot_for_revision,
)
from app.domain.corporate.exceptions import InvalidCorporationTransitionError
from app.domain.corporate.identifiers import CorporationId
from app.domain.corporate.primitives import CorporateAddress, CorporationName
from app.domain.corporate.value_objects import (
    CorporationCategory,
    CorporationChangeKind,
    CorporationStatus,
    CorporationUsageStatus,
    _validate_status_change_kinds,
    status_change_kind_for,
)
from app.domain.foundation import AwareDatetime, EffectiveDateRange


def test_later_bounded_correction_only_changes_its_visible_interval() -> None:
    initial_time = AwareDatetime(datetime(2026, 1, 1, tzinfo=UTC))
    correction_time = AwareDatetime(datetime(2026, 1, 3, tzinfo=UTC))
    start = date(2025, 1, 1)
    correction_start = date(2025, 3, 1)
    correction_end = date(2025, 4, 1)
    corp = Corporation.register(
        id=CorporationId("corporation"),
        category=CorporationCategory.CORPORATION,
        name=CorporationName("当初の名称"),
        corporate_number=None,
        address=CorporateAddress(""),
        recorded_at=initial_time,
    )
    registered = corp.registration(EffectiveDateRange(start))
    correction = corp.correct_history(
        baseline=snapshot_for_revision(corp, registered),
        recorded_at=correction_time,
        name=CorporationName("訂正した名称"),
        valid_from=correction_start,
        valid_to=correction_end,
        update_valid_to=True,
    )

    corrected_corp = CorporationHistory(corp.after_recording(correction), (registered, correction))
    old_view = corrected_corp.snapshot_at(correction_start, initial_time)
    before = corrected_corp.snapshot_at(date(2025, 2, 28))
    corrected = corrected_corp.snapshot_at(correction_start)
    after = corrected_corp.snapshot_at(correction_end)

    assert old_view is not None and old_view.period == EffectiveDateRange(start)
    assert before is not None and before.period == EffectiveDateRange(start, correction_start)
    assert corrected is not None and corrected.name.value == "訂正した名称"
    assert after is not None and after.period == EffectiveDateRange(correction_end)
    assert after.name == CorporationName("当初の名称")


@pytest.mark.parametrize(
    ("target_status", "expected_kind"),
    [
        (CorporationStatus.DISSOLVED, CorporationChangeKind.DISSOLUTION),
        (CorporationStatus.MERGED_OUT, CorporationChangeKind.MERGER),
    ],
)
def test_change_status_records_aligned_corporation_and_history_snapshot(
    target_status: CorporationStatus,
    expected_kind: CorporationChangeKind,
) -> None:
    initial_time = AwareDatetime(datetime(2026, 1, 1, tzinfo=UTC))
    transition_time = AwareDatetime(datetime(2026, 2, 1, tzinfo=UTC))
    start = date(2025, 1, 1)
    effective_date = date(2025, 4, 1)
    original = Corporation.register(
        id=CorporationId("corp-1"),
        category=CorporationCategory.CORPORATION,
        name=CorporationName("株式会社さくら薬局"),
        corporate_number=None,
        address=CorporateAddress("東京都新宿区"),
        recorded_at=initial_time,
        usage_status=CorporationUsageStatus.ACTIVE,
    )

    registered = original.registration(EffectiveDateRange(start))
    revision = original.change_status(
        target_status,
        baseline=snapshot_for_revision(original, registered),
        effective_date=effective_date,
        recorded_at=transition_time,
        surviving_corporation_id=(
            CorporationId("corp-2") if target_status == CorporationStatus.MERGED_OUT else None
        ),
    )

    updated = original.after_recording(revision)
    assert updated.status == target_status
    assert updated.usage_status == CorporationUsageStatus.SUSPENDED
    assert updated.updated_at == transition_time
    assert revision.kind == expected_kind
    assert revision.kind.is_status_change is True
    assert revision.status == target_status
    assert revision.usage_status == CorporationUsageStatus.SUSPENDED
    assert revision.recorded_at == transition_time

    history = CorporationHistory(updated, (registered, revision))
    restored = history.snapshot_at(effective_date)
    assert restored is not None
    assert restored.kind == expected_kind
    assert restored.status == target_status
    assert restored.usage_status == CorporationUsageStatus.SUSPENDED


def test_status_change_kind_mapping_validation_and_change_kind_requirements() -> None:
    assert status_change_kind_for(CorporationStatus.ACTIVE) is None
    assert status_change_kind_for(CorporationStatus.DISSOLVED) is CorporationChangeKind.DISSOLUTION
    assert status_change_kind_for(CorporationStatus.MERGED_OUT) is CorporationChangeKind.MERGER

    with pytest.raises(ValueError, match="未定義"):
        status_change_kind_for(cast(Any, "unknown"))

    with pytest.raises(ValueError, match="未定義"):
        _validate_status_change_kinds({CorporationStatus.ACTIVE: None})

    with pytest.raises(ValueError, match="状態変更ではない履歴種別"):
        _validate_status_change_kinds(
            {
                CorporationStatus.ACTIVE: None,
                CorporationStatus.DISSOLVED: CorporationChangeKind.PROFILE,
                CorporationStatus.MERGED_OUT: CorporationChangeKind.MERGER,
            }
        )

    new_member = cast(Any, CorporationChangeKind)._new_member_
    with pytest.raises(TypeError, match="is_status_change"):
        new_member(CorporationChangeKind, "broken")

    with pytest.raises(TypeError, match="is_status_change"):
        new_member(CorporationChangeKind, "broken", "yes")

    initial_time = AwareDatetime(datetime(2026, 1, 1, tzinfo=UTC))
    corp = Corporation.register(
        id=CorporationId("corp-1"),
        category=CorporationCategory.CORPORATION,
        name=CorporationName("株式会社さくら薬局"),
        corporate_number=None,
        address=CorporateAddress("東京都新宿区"),
        recorded_at=initial_time,
    )
    with pytest.raises(InvalidCorporationTransitionError):
        corp.change_status(
            CorporationStatus.ACTIVE,
            baseline=None,
            effective_date=date(2025, 2, 1),
            recorded_at=AwareDatetime(datetime(2026, 2, 1, tzinfo=UTC)),
            surviving_corporation_id=None,
        )


def test_corporation_history_type_hints_resolve_at_runtime() -> None:
    """CorporationHistory と投影関数の型ヒントが実行時に解決できる。"""
    hints = get_type_hints(CorporationHistory)
    assert hints["corporation"] is Corporation
    assert get_type_hints(project_current_corporation)["corporation"] is Corporation
    assert get_type_hints(snapshot_for_revision)["corporation"] is Corporation
