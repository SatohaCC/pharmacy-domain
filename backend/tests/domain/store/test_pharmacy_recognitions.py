"""薬局認定の申請中と認定確認済みの分離・期間重複拒否のドメインテスト。"""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import PharmacyRecognition
from app.domain.store.identifiers import PharmacyRecognitionId, StoreId
from app.domain.store.primitives import PharmacyRecognitionAuthority
from app.domain.store.services import validate_pharmacy_recognition_no_overlap
from app.domain.store.value_objects import PharmacyRecognitionKind, PharmacyRecognitionStatus

_STORE = StoreId("store-1")
_RECORDED = AwareDatetime(datetime(2026, 1, 1, tzinfo=UTC))
_START = date(2026, 4, 1)


def _recognition(
    recognition_id: str = "recognition-1",
    kind: PharmacyRecognitionKind = PharmacyRecognitionKind.REGIONAL_PARTNERSHIP,
    valid_from: date = _START,
    valid_to: date | None = None,
    status: PharmacyRecognitionStatus = PharmacyRecognitionStatus.CONFIRMED,
) -> PharmacyRecognition:
    return PharmacyRecognition(
        id=PharmacyRecognitionId(recognition_id),
        store_id=_STORE,
        corporation_id=CorporationId("corp-a"),
        kind=kind,
        authority=PharmacyRecognitionAuthority("都道府県知事"),
        period=EffectiveDateRange(valid_from, valid_to),
        status=status,
        recorded_at=_RECORDED,
    )


def test_pending_and_revoked_are_not_effective() -> None:
    """申請中と失効は認定期間内でも認定として有効に扱わない（AC-01）。"""
    confirmed = _recognition(valid_to=date(2028, 4, 1))

    assert confirmed.is_valid_on(_START)
    assert confirmed.is_effective_at(_START)
    assert not confirmed.is_effective_at(date(2028, 4, 1))  # 半開区間の終了日は含まない
    assert not confirmed.is_effective_at(date(2026, 3, 31))

    pending = replace(confirmed, status=PharmacyRecognitionStatus.APPLICATION_PENDING)
    assert pending.is_valid_on(_START)
    assert not pending.is_effective_at(_START)

    revoked = replace(confirmed, status=PharmacyRecognitionStatus.REVOKED)
    assert not revoked.is_effective_at(_START)


def test_confirmed_overlap_rejected_but_pending_allowed() -> None:
    """確認済み同士の期間重複は拒否し、申請中の先行記録と別区分は許可する（AC-02）。"""
    existing = _recognition()

    with pytest.raises(DomainConflictError, match="重複"):
        validate_pharmacy_recognition_no_overlap(
            _recognition("recognition-2", valid_from=date(2027, 4, 1)), (existing,)
        )

    # 申請中（更新申請）は確認済み認定と期間が重なっても先行して記録できる。
    validate_pharmacy_recognition_no_overlap(
        _recognition(
            "recognition-3",
            valid_from=date(2028, 4, 1),
            status=PharmacyRecognitionStatus.APPLICATION_PENDING,
        ),
        (existing,),
    )
    # 失効も確認済み認定とは重複判定に含めない。
    validate_pharmacy_recognition_no_overlap(
        _recognition(
            "recognition-4",
            valid_from=date(2027, 4, 1),
            status=PharmacyRecognitionStatus.REVOKED,
        ),
        (existing,),
    )
    # 別区分は同じ期間でも登録できる。
    validate_pharmacy_recognition_no_overlap(
        _recognition(
            "recognition-5",
            kind=PharmacyRecognitionKind.HEALTH_PROMOTION_SUPPORT,
            valid_from=date(2026, 5, 1),
        ),
        (existing,),
    )
    # 切替日が一致する場合は半開区間で重ならない。
    validate_pharmacy_recognition_no_overlap(
        _recognition("recognition-6", valid_from=date(2027, 4, 1)),
        (_recognition(valid_to=date(2027, 4, 1)),),
    )


def test_supersession_closes_old_period() -> None:
    """確定した後継認定で旧認定の認定期間を切替日で終了する（AC-01）。"""
    old = _recognition()
    switch = date(2028, 4, 1)
    successor = replace(_recognition("recognition-2", valid_from=switch), predecessor_id=old.id)

    closed = old.supersede_with(successor)

    assert closed.period.valid_to == switch
    assert closed.is_effective_at(date(2028, 3, 31))
    assert not closed.is_effective_at(switch)
    assert successor.is_effective_at(switch)


def test_empty_authority_is_rejected() -> None:
    """認定機関（根拠）が欠ける場合は拒否する。"""
    with pytest.raises(DomainValidationError):
        PharmacyRecognitionAuthority("   ")
