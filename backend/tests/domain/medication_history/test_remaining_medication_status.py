"""#831 残薬確認（RemainingMedicationStatus）ドメイン単体テスト。"""

from datetime import UTC, datetime, timedelta, timezone

import pytest

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.entities import RemainingMedicationStatus
from app.domain.medication_history.identifiers import (
    CareEventId,
    CarePatientId,
    RemainingMedicationStatusId,
)
from app.domain.medication_history.primitives import (
    NextConfirmationPlan,
    RemainingMedicationQuantity,
    RemainingMedicationReason,
)
from app.domain.medication_history.value_objects import FOOTER_KEYS
from app.domain.store.identifiers import StoreId

_JST = timezone(timedelta(hours=9))
_NOW_UTC = AwareDatetime(datetime(2027, 1, 15, 1, 0, 0, tzinfo=UTC))
_DEFAULT_QUANTITY = RemainingMedicationQuantity("7日分")
_DEFAULT_REASON = RemainingMedicationReason("飲み忘れが重なった")
_DEFAULT_PLAN = NextConfirmationPlan("次回調剤時に一包化の希望を確認する")


def _sample_status(
    *,
    confirmed: bool = True,
    has_remaining: bool | None = True,
    remaining_quantity: RemainingMedicationQuantity | None = _DEFAULT_QUANTITY,
    reason: RemainingMedicationReason | None = _DEFAULT_REASON,
    next_confirmation_plan: NextConfirmationPlan | None = _DEFAULT_PLAN,
) -> RemainingMedicationStatus:
    """検証用の残薬確認エンティティを組み立てる。"""
    return RemainingMedicationStatus(
        id=RemainingMedicationStatusId("rem-1"),
        tenant_id=TenantId("corp-a"),
        patient_id=CarePatientId("pat-1"),
        event_id=CareEventId("ev-1"),
        store_id=StoreId("store-a"),
        confirmed=confirmed,
        has_remaining=has_remaining,
        remaining_quantity=remaining_quantity,
        reason=reason,
        next_confirmation_plan=next_confirmation_plan,
        recorded_by=UserId("user-1"),
        recorded_at=_NOW_UTC,
    )


def test_remaining_medication_primitives_validate_length_and_controls() -> None:
    """AC-01 / AC-02 / INV-E1 / INV-T1: 残薬数・理由・次回確認計画の
    文字数上限と制御文字を検証する。"""
    # 正常境界: 残薬数は120文字以内・単一行、理由・次回確認計画は1000文字以内・改行可。
    qty = RemainingMedicationQuantity("あ" * 120)
    assert len(qty.value) == 120
    reason = RemainingMedicationReason("1行目: 朝分の飲み忘れ\n2行目: 外出時の携帯忘れ")
    assert "\n" in reason.value
    assert len(RemainingMedicationReason("い" * 1000).value) == 1000
    plan = NextConfirmationPlan("1行目: 次回お薬カレンダー提案\n2行目: 残数再計数")
    assert "\n" in plan.value
    assert len(NextConfirmationPlan("う" * 1000).value) == 1000

    # 異常境界: 上限超過・改行禁止違反（残薬数）・制御文字は拒否する。
    invalid_factories = (
        lambda: RemainingMedicationQuantity("あ" * 121),
        lambda: RemainingMedicationQuantity("7日分\n別薬3錠"),
        lambda: RemainingMedicationQuantity("7日分\x00"),
        lambda: RemainingMedicationQuantity("7日分\t"),
        lambda: RemainingMedicationReason("い" * 1001),
        lambda: RemainingMedicationReason("理由\x00含む"),
        lambda: RemainingMedicationReason("理由\t含む"),
        lambda: RemainingMedicationReason("理由\r含む"),
        lambda: NextConfirmationPlan("う" * 1001),
        lambda: NextConfirmationPlan("計画\x1b含む"),
        lambda: NextConfirmationPlan("計画\x00含む"),
    )
    for factory in invalid_factories:
        with pytest.raises(DomainValidationError):
            factory()


def test_remaining_medication_quantity_accepts_ideographic_space() -> None:
    """INV-T1: 全角スペース（U+3000）を含む残薬数を受理する。

    理由・次回確認計画と同じく制御文字（Cc）のみを拒否する基準に統一する。
    """
    qty = RemainingMedicationQuantity("３\u3000錠")
    assert qty.value == "３\u3000錠"

    # 単一行の制約は維持する: 改行・タブなどの制御文字は拒否する。
    with pytest.raises(DomainValidationError):
        RemainingMedicationQuantity("３錠\n朝用")
    with pytest.raises(DomainValidationError):
        RemainingMedicationQuantity("３錠\t朝用")


def test_remaining_medication_status_combination_invariants() -> None:
    """AC-01 / AC-02 / INV-E1 / INV-T1: 確認有無・残薬有無・残薬数・理由・次回確認計画の
    整合を検証する。"""
    # 正常3パターン: 確認済み(残薬あり・残薬なし)・未確認。
    confirmed_yes = _sample_status(
        confirmed=True,
        has_remaining=True,
        remaining_quantity=RemainingMedicationQuantity("5日分"),
        reason=RemainingMedicationReason("夕食後の飲み忘れ"),
        next_confirmation_plan=None,
    )
    assert confirmed_yes.confirmed is True
    assert confirmed_yes.has_remaining is True

    confirmed_no = _sample_status(
        confirmed=True,
        has_remaining=False,
        remaining_quantity=None,
        reason=None,
        next_confirmation_plan=None,
    )
    assert confirmed_no.confirmed is True
    assert confirmed_no.has_remaining is False

    unconfirmed = _sample_status(
        confirmed=False,
        has_remaining=None,
        remaining_quantity=None,
        reason=RemainingMedicationReason("家族来局のため自宅残数を把握できず"),
        next_confirmation_plan=NextConfirmationPlan("次回本人に残薬持参を依頼する"),
    )
    assert unconfirmed.confirmed is False
    assert unconfirmed.has_remaining is None

    # 異常パターン: 矛盾・必須欠落はすべて DomainValidationError で拒否する。
    invalid_factories = (
        # 確認済みなのに残薬有無が None
        lambda: _sample_status(
            confirmed=True,
            has_remaining=None,
            remaining_quantity=None,
            reason=RemainingMedicationReason("理由"),
            next_confirmation_plan=None,
        ),
        # 確認済み・残薬ありなのに残薬数が None
        lambda: _sample_status(
            confirmed=True,
            has_remaining=True,
            remaining_quantity=None,
            reason=RemainingMedicationReason("飲み忘れ"),
            next_confirmation_plan=None,
        ),
        # 確認済み・残薬ありなのに理由が None
        lambda: _sample_status(
            confirmed=True,
            has_remaining=True,
            remaining_quantity=RemainingMedicationQuantity("3日分"),
            reason=None,
            next_confirmation_plan=None,
        ),
        # 確認済み・残薬なしなのに残薬数が指定されている
        lambda: _sample_status(
            confirmed=True,
            has_remaining=False,
            remaining_quantity=RemainingMedicationQuantity("0日分"),
            reason=None,
            next_confirmation_plan=None,
        ),
        # 未確認なのに残薬有無が True / False
        lambda: _sample_status(
            confirmed=False,
            has_remaining=True,
            remaining_quantity=None,
            reason=RemainingMedicationReason("家族来局"),
            next_confirmation_plan=NextConfirmationPlan("次回確認"),
        ),
        lambda: _sample_status(
            confirmed=False,
            has_remaining=False,
            remaining_quantity=None,
            reason=RemainingMedicationReason("家族来局"),
            next_confirmation_plan=NextConfirmationPlan("次回確認"),
        ),
        # 未確認なのに残薬数が指定されている
        lambda: _sample_status(
            confirmed=False,
            has_remaining=None,
            remaining_quantity=RemainingMedicationQuantity("2日分"),
            reason=RemainingMedicationReason("家族来局"),
            next_confirmation_plan=NextConfirmationPlan("次回確認"),
        ),
        # 未確認なのに理由が None
        lambda: _sample_status(
            confirmed=False,
            has_remaining=None,
            remaining_quantity=None,
            reason=None,
            next_confirmation_plan=NextConfirmationPlan("次回確認"),
        ),
        # 未確認なのに次回確認計画が None
        lambda: _sample_status(
            confirmed=False,
            has_remaining=None,
            remaining_quantity=None,
            reason=RemainingMedicationReason("家族来局"),
            next_confirmation_plan=None,
        ),
    )
    for factory in invalid_factories:
        with pytest.raises(DomainValidationError):
            factory()


def test_remaining_medication_status_validate_not_future_reception_boundary() -> None:
    """AC-03 / INV-E3 / INV-D1 / INV-T1: 現在時刻等価は受理し、+1秒の未来受付と
    未実施予定を拒否する。"""
    status = _sample_status()
    jst_equal = AwareDatetime(datetime(2027, 1, 15, 10, 0, 0, tzinfo=_JST))

    # 現在時刻と等価（UTC / JST）は受理する。
    status.validate_not_future_reception(_NOW_UTC, _NOW_UTC)
    status.validate_not_future_reception(jst_equal, _NOW_UTC)

    # +1秒の未来受付は FUTURE_DATETIME_NOT_ALLOWED で拒否する。
    future_reception = AwareDatetime(_NOW_UTC.value + timedelta(seconds=1))
    with pytest.raises(DomainValidationError) as future_exc:
        status.validate_not_future_reception(future_reception, _NOW_UTC)
    assert future_exc.value.code == "FUTURE_DATETIME_NOT_ALLOWED"

    # 未実施予定イベントも FUTURE_DATETIME_NOT_ALLOWED で拒否する。
    with pytest.raises(DomainValidationError) as scheduled_exc:
        status.validate_not_future_reception(_NOW_UTC, _NOW_UTC, is_scheduled_only=True)
    assert scheduled_exc.value.code == "FUTURE_DATETIME_NOT_ALLOWED"


def test_footer_keys_includes_remaining_medication() -> None:
    """AC-01 / INV-C1: フッター8項目（remaining_medication 含む）が定義されていること。"""
    assert "remaining_medication" in FOOTER_KEYS
    assert FOOTER_KEYS == (
        "timeline",
        "summary",
        "inquiry",
        "prescription_matrix",
        "medication_usage_history",
        "lab_result",
        "prescription_audit",
        "remaining_medication",
    )
