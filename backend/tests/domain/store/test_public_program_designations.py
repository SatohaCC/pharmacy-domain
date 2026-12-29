"""公費・労災・介護指定の制度別期間と重複拒否のドメインテスト。"""

from dataclasses import replace
from datetime import UTC, date, datetime

import pytest

from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import PublicProgramDesignation
from app.domain.store.identifiers import PublicProgramDesignationId, StoreId
from app.domain.store.primitives import (
    PublicProgramAuthority,
    PublicProgramDesignationNumber,
)
from app.domain.store.services import validate_public_program_no_overlap
from app.domain.store.value_objects import PublicProgramKind

_STORE = StoreId("store-1")
_RECORDED = AwareDatetime(datetime(2026, 1, 1, tzinfo=UTC))
_START = date(2026, 4, 1)


def _designation(
    designation_id: str = "designation-1",
    kind: PublicProgramKind = PublicProgramKind.PUBLIC_ASSISTANCE,
    valid_from: date = _START,
    valid_to: date | None = None,
    confirmed: bool = True,
) -> PublicProgramDesignation:
    return PublicProgramDesignation(
        id=PublicProgramDesignationId(designation_id),
        store_id=_STORE,
        corporation_id=CorporationId("corp-a"),
        kind=kind,
        number=PublicProgramDesignationNumber("12345678"),
        authority=PublicProgramAuthority("東京都福祉保健局"),
        period=EffectiveDateRange(valid_from, valid_to),
        confirmed=confirmed,
        recorded_at=_RECORDED,
    )


def test_same_kind_overlapping_period_is_rejected() -> None:
    """同一制度で期間が重なる指定は拒否し、別制度は重なっても許可する。"""
    existing = _designation()

    with pytest.raises(DomainConflictError, match="重複"):
        validate_public_program_no_overlap(
            _designation("designation-2", valid_from=date(2026, 5, 1)), (existing,)
        )

    # 別制度は同じ期間でも登録できる。
    validate_public_program_no_overlap(
        _designation(
            "designation-3",
            kind=PublicProgramKind.WORKERS_COMPENSATION,
            valid_from=date(2026, 5, 1),
        ),
        (existing,),
    )
    # 切替日が一致する場合は半開区間で重ならない。
    validate_public_program_no_overlap(
        _designation("designation-4", valid_from=date(2027, 4, 1)),
        (_designation(valid_to=date(2027, 4, 1)),),
    )


def test_effective_designation_requires_confirmed_and_period() -> None:
    """基準日時点で確認済みかつ適用期間内の指定だけを有効とする。"""
    designation = _designation(valid_to=date(2027, 4, 1))

    assert designation.is_valid_on(_START)
    assert not designation.is_valid_on(date(2027, 4, 1))  # 半開区間の終了日は含まない
    assert designation.is_effective_on(_START)
    assert not designation.is_effective_on(date(2027, 4, 1))
    assert not replace(designation, confirmed=False).is_effective_on(_START)
    assert not designation.is_effective_on(date(2026, 3, 31))


def test_supersession_closes_old_period() -> None:
    """更新・承継では旧指定の適用を切替日で終了する。"""
    old = _designation()
    switch = date(2027, 4, 1)
    successor = _designation("designation-2", valid_from=switch)
    successor = replace(successor, predecessor_id=old.id)

    closed = old.supersede_with(successor)

    assert closed.period.valid_to == switch
    assert closed.is_effective_on(date(2027, 3, 31))
    assert not closed.is_effective_on(switch)
    assert successor.is_effective_on(switch)


def test_empty_number_and_authority_are_rejected() -> None:
    """制度ごとの必須情報である指定番号と根拠機関が欠ける場合は拒否する。"""
    with pytest.raises(DomainValidationError):
        PublicProgramDesignationNumber("")
    with pytest.raises(DomainValidationError):
        PublicProgramAuthority("   ")
