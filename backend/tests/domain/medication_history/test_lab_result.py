"""#829 検査値（LabResult）ドメインモデルの単体テスト。"""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import (
    DomainAuthorizationError,
    DomainConflictError,
    DomainValidationError,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.entities import LabResult
from app.domain.medication_history.identifiers import (
    CarePatientId,
    LabResultId,
    LabResultSeriesId,
)
from app.domain.medication_history.primitives import (
    LabItemName,
    LabResultSource,
    LabResultUnit,
    RevisionReason,
)
from app.domain.medication_history.value_objects import (
    INITIAL_LAB_ITEMS,
    LabMeasuredValue,
    normalize_lab_item_name,
)
from app.domain.store.identifiers import StoreId

_CREATED_AT = AwareDatetime(datetime(2027, 1, 15, 1, 0, 0, tzinfo=UTC))
_CORRECTED_AT = AwareDatetime(datetime(2027, 1, 15, 2, 0, 0, tzinfo=UTC))


def _initial_lab_result(*, measured_on: date = date(2027, 1, 15)) -> LabResult:
    """検証用の初回検査値エンティティ（revision=1）を組み立てる。"""
    return LabResult(
        id=LabResultId("lab-1"),
        series_id=LabResultSeriesId("lab-1"),
        revision=1,
        supersedes_id=None,
        tenant_id=TenantId("corp-a"),
        patient_id=CarePatientId("pat-1"),
        store_id=StoreId("store-a"),
        item_name=LabItemName("eGFR"),
        lab_item_name=None,
        measured_value=LabMeasuredValue(Decimal("58.2")),
        unit=LabResultUnit("mL/min/1.73m2"),
        measured_on=measured_on,
        source=LabResultSource("検査結果用紙"),
        correction_reason=None,
        origin_created_at=_CREATED_AT,
        recorded_by=UserId("user-1"),
        recorded_at=_CREATED_AT,
    )


def test_initial_lab_items_contain_egfr_cr_hba1c() -> None:
    """AC-02: 初期検査値項目として eGFR・Cr・HbA1c が定義されている。"""
    assert [item.name for item in INITIAL_LAB_ITEMS] == ["eGFR", "Cr", "HbA1c"]
    assert all(item.unit for item in INITIAL_LAB_ITEMS)


@pytest.mark.parametrize(
    "factory",
    [
        lambda: LabItemName("あ" * 61),
        lambda: LabItemName("eGFR\n改行"),
        lambda: LabResultUnit("u" * 31),
        lambda: LabResultUnit("mg/dL\t"),
        lambda: LabResultSource("出" * 121),
        lambda: LabResultSource("検査結果\x00用紙"),
    ],
)
def test_lab_primitives_reject_overlong_and_non_printable(factory: object) -> None:
    """AC-02 / INV-E2: 項目名・単位・出典の文字数上限超過や制御文字を拒否する。"""
    assert callable(factory)
    with pytest.raises(DomainValidationError):
        factory()


def test_lab_measured_value_validates_range_precision_and_formats_canonically() -> None:
    """AC-03 / INV-E2: 0以上・有限・小数4桁以内の数値を正規化フォーマットし、不正値を拒否する。"""
    assert LabMeasuredValue(Decimal("0")).format_canonical() == "0"
    assert LabMeasuredValue(Decimal("58.2")).format_canonical() == "58.2"
    assert LabMeasuredValue(Decimal("0.0001")).format_canonical() == "0.0001"
    assert LabMeasuredValue(Decimal("1000000")).format_canonical() == "1000000"

    for invalid in (
        Decimal("-0.1"),
        Decimal("1000000.0001"),
        Decimal("1.23456"),
        Decimal("NaN"),
        Decimal("Infinity"),
        Decimal("-Infinity"),
    ):
        with pytest.raises(DomainValidationError):
            LabMeasuredValue(invalid)


def test_normalize_lab_item_name_absorbs_width_case_and_whitespace() -> None:
    """INV-S1: 検査項目名の重複判定キーは文字幅・空白・大小文字の揺れを吸収する。"""
    assert normalize_lab_item_name("eGFR") == normalize_lab_item_name(" ｅＧＦＲ ")
    assert normalize_lab_item_name("Hb A1c") == normalize_lab_item_name("hba1c")
    assert normalize_lab_item_name("eGFR") != normalize_lab_item_name("Cr")


def test_lab_result_rejects_future_measured_on_and_allows_today_jst() -> None:
    """AC-03 / INV-E3 / INV-D1: JST 当日は受理し、翌日（未来日）は拒否する。"""
    today_jst = date(2027, 1, 15)
    today_record = _initial_lab_result(measured_on=today_jst)
    today_record.validate_not_future(today_jst)

    future_record = _initial_lab_result(measured_on=date(2027, 1, 16))
    with pytest.raises(DomainValidationError):
        future_record.validate_not_future(today_jst)


def test_lab_result_revision_invariants_and_append_only_correction() -> None:
    """AC-03 / INV-S1 / INV-A1: 追記型訂正の不変条件・版競合・記録元店舗制限・未来日を検証する。"""
    # 初回行（revision=1）に supersedes_id や correction_reason がある不正構成は拒否する。
    with pytest.raises(DomainValidationError):
        LabResult(
            id=LabResultId("lab-bad-1"),
            series_id=LabResultSeriesId("lab-bad-1"),
            revision=1,
            supersedes_id=LabResultId("lab-prev"),
            tenant_id=TenantId("corp-a"),
            patient_id=CarePatientId("pat-1"),
            store_id=StoreId("store-a"),
            item_name=LabItemName("eGFR"),
            lab_item_name=None,
            measured_value=LabMeasuredValue(Decimal("58.2")),
            unit=LabResultUnit("mL/min/1.73m2"),
            measured_on=date(2027, 1, 15),
            source=LabResultSource("検査結果用紙"),
            correction_reason=None,
            origin_created_at=_CREATED_AT,
            recorded_by=UserId("user-1"),
            recorded_at=_CREATED_AT,
        )

    # 訂正行（revision=2）で supersedes_id または correction_reason が欠落した不正構成は拒否する。
    with pytest.raises(DomainValidationError):
        LabResult(
            id=LabResultId("lab-bad-2"),
            series_id=LabResultSeriesId("lab-1"),
            revision=2,
            supersedes_id=None,
            tenant_id=TenantId("corp-a"),
            patient_id=CarePatientId("pat-1"),
            store_id=StoreId("store-a"),
            item_name=LabItemName("eGFR"),
            lab_item_name=None,
            measured_value=LabMeasuredValue(Decimal("60.0")),
            unit=LabResultUnit("mL/min/1.73m2"),
            measured_on=date(2027, 1, 15),
            source=LabResultSource("検査結果用紙"),
            correction_reason=None,
            origin_created_at=_CREATED_AT,
            recorded_by=UserId("user-1"),
            recorded_at=_CORRECTED_AT,
        )

    original = _initial_lab_result()
    today_jst = date(2027, 1, 15)

    # 正常な追記型訂正: 原行は変更せず revision=2 の新レコードを返す。
    corrected = original.correct(
        new_id=LabResultId("lab-2"),
        actor_store_id=StoreId("store-a"),
        expected_revision=1,
        item_name=LabItemName("eGFR"),
        lab_item_name=None,
        measured_value=LabMeasuredValue(Decimal("61.4")),
        unit=LabResultUnit("mL/min/1.73m2"),
        measured_on=date(2027, 1, 15),
        source=LabResultSource("医療機関連携"),
        reason=RevisionReason("転記誤りの訂正"),
        recorded_by=UserId("user-2"),
        recorded_at=_CORRECTED_AT,
        today_jst=today_jst,
    )
    assert corrected.id == LabResultId("lab-2")
    assert corrected.series_id == original.series_id
    assert corrected.revision == 2
    assert corrected.supersedes_id == original.id
    assert corrected.origin_created_at == original.origin_created_at
    assert corrected.measured_value == LabMeasuredValue(Decimal("61.4"))
    assert corrected.correction_reason == RevisionReason("転記誤りの訂正")
    assert original.revision == 1
    assert original.measured_value == LabMeasuredValue(Decimal("58.2"))

    # 他店舗からの訂正は認可違反として拒否する。
    with pytest.raises(DomainAuthorizationError):
        original.correct(
            new_id=LabResultId("lab-other-store"),
            actor_store_id=StoreId("store-b"),
            expected_revision=1,
            item_name=LabItemName("eGFR"),
            lab_item_name=None,
            measured_value=LabMeasuredValue(Decimal("61.4")),
            unit=LabResultUnit("mL/min/1.73m2"),
            measured_on=date(2027, 1, 15),
            source=LabResultSource("医療機関連携"),
            reason=RevisionReason("他店舗訂正の試み"),
            recorded_by=UserId("user-2"),
            recorded_at=_CORRECTED_AT,
            today_jst=today_jst,
        )

    # 古い expected_revision は競合として拒否する。
    with pytest.raises(DomainConflictError):
        corrected.correct(
            new_id=LabResultId("lab-stale"),
            actor_store_id=StoreId("store-a"),
            expected_revision=1,
            item_name=LabItemName("eGFR"),
            lab_item_name=None,
            measured_value=LabMeasuredValue(Decimal("62.0")),
            unit=LabResultUnit("mL/min/1.73m2"),
            measured_on=date(2027, 1, 15),
            source=LabResultSource("医療機関連携"),
            reason=RevisionReason("古い版での訂正"),
            recorded_by=UserId("user-2"),
            recorded_at=_CORRECTED_AT,
            today_jst=today_jst,
        )

    # 訂正時の未来検査日指定は拒否する。
    with pytest.raises(DomainValidationError):
        original.correct(
            new_id=LabResultId("lab-future"),
            actor_store_id=StoreId("store-a"),
            expected_revision=1,
            item_name=LabItemName("eGFR"),
            lab_item_name=None,
            measured_value=LabMeasuredValue(Decimal("61.4")),
            unit=LabResultUnit("mL/min/1.73m2"),
            measured_on=date(2027, 1, 16),
            source=LabResultSource("医療機関連携"),
            reason=RevisionReason("未来日への訂正"),
            recorded_by=UserId("user-2"),
            recorded_at=_CORRECTED_AT,
            today_jst=today_jst,
        )
