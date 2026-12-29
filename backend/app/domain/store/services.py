"""店舗の複数の業務記録を扱うドメインサービス。"""

from collections.abc import Iterable
from dataclasses import replace
from datetime import date

from app.domain.foundation.exceptions import DomainConflictError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import (
    FacilityLicense,
    InsuranceDesignation,
    PharmacyRecognition,
    PublicProgramDesignation,
    StoreBrandAssignment,
    StoreLocation,
)
from app.domain.store.exceptions import (
    InvalidPharmacyRecognitionTransitionError,
    OverlappingPharmacyRecognitionPeriodError,
    OverlappingPublicProgramPeriodError,
    OverlappingStoreBrandPeriodError,
    OverlappingStoreLocationPeriodError,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import FacilityLicenseKind, PharmacyRecognitionStatus


def validate_license_period(new: FacilityLicense, existing: Iterable[FacilityLicense]) -> None:
    """同一店舗の同一種別の有効な世代を一つに保つ。その他の許可は番号ごとに管理する。"""
    if any(
        old.store_id == new.store_id
        and old.kind is new.kind
        and (new.kind is not FacilityLicenseKind.OTHER or old.number == new.number)
        and old.active_period.overlaps(new.active_period)
        for old in existing
    ):
        raise DomainConflictError(
            "同じ種別の許可の有効期間が既存の許可と重複しています。",
            details={"field": "valid_from"},
        )


def narcotics_retail_number(
    store_id: StoreId, as_of: date, licenses: Iterable[FacilityLicense]
) -> str | None:
    """有効かつ確認済みの麻薬小売業免許番号が一意に決まるときだけ返す。"""
    eligible = [
        item.number
        for item in licenses
        if item.store_id == store_id
        and item.kind is FacilityLicenseKind.NARCOTICS_RETAIL
        and item.confirmed
        and item.is_valid_on(as_of)
    ]
    return eligible[0] if len(eligible) == 1 else None


def switch_insurance_designation(
    target: InsuranceDesignation,
    existing: Iterable[InsuranceDesignation],
    recorded_at: AwareDatetime,
) -> tuple[InsuranceDesignation, InsuranceDesignation | None]:
    """新指定を適用し、切替前まで適用する旧指定の終了改訂を返す。"""
    activated = target.activate(recorded_at)
    overlapping = [
        item
        for item in existing
        if item.id != target.id
        and item.store_id == target.store_id
        and item.activated_at is not None
        and item.period.overlaps(target.period)
    ]
    if not overlapping:
        return activated, None
    if len(overlapping) != 1:
        raise DomainConflictError("適用期間が複数の指定と重複しています。")
    previous = overlapping[0]
    if previous.period.valid_from >= target.period.valid_from:
        raise DomainConflictError("保険薬局指定の適用期間が既存の指定と重複しています。")
    closed = replace(
        previous, period=previous.period.close_at(target.period.valid_from), recorded_at=recorded_at
    )
    return activated, closed


def validate_store_location_no_overlap(
    candidate: StoreLocation, existing: Iterable[StoreLocation]
) -> None:
    """同一店舗内で物理拠点の利用期間が重複しないことを検証する。"""
    for other in existing:
        if other.id == candidate.id:
            continue
        if candidate.period.overlaps(other.period):
            raise OverlappingStoreLocationPeriodError()


def validate_public_program_no_overlap(
    candidate: PublicProgramDesignation, existing: Iterable[PublicProgramDesignation]
) -> None:
    """同一店舗・同一制度の指定の適用期間が重複しないことを検証する。"""
    for other in existing:
        if other.id == candidate.id:
            continue
        if (
            other.store_id == candidate.store_id
            and other.kind is candidate.kind
            and candidate.period.overlaps(other.period)
        ):
            raise OverlappingPublicProgramPeriodError()


def validate_pharmacy_recognition_no_overlap(
    candidate: PharmacyRecognition, existing: Iterable[PharmacyRecognition]
) -> None:
    """同一店舗・同一認定区分の確認済み認定の認定期間が重複しないことを検証する。

    申請中（application_pending）と失効（revoked）は認定として有効でないため、
    確認済み認定同士の重複判定には含めない。更新申請を先行して記録できる。
    """
    if candidate.status is not PharmacyRecognitionStatus.CONFIRMED:
        return
    for other in existing:
        if other.id == candidate.id:
            continue
        if (
            other.store_id == candidate.store_id
            and other.kind is candidate.kind
            and other.status is PharmacyRecognitionStatus.CONFIRMED
            and candidate.period.overlaps(other.period)
        ):
            raise OverlappingPharmacyRecognitionPeriodError()


_ALLOWED_PHARMACY_RECOGNITION_TRANSITIONS: dict[
    PharmacyRecognitionStatus, frozenset[PharmacyRecognitionStatus]
] = {
    PharmacyRecognitionStatus.APPLICATION_PENDING: frozenset(
        {
            PharmacyRecognitionStatus.APPLICATION_PENDING,
            PharmacyRecognitionStatus.CONFIRMED,
            PharmacyRecognitionStatus.REVOKED,
        }
    ),
    PharmacyRecognitionStatus.CONFIRMED: frozenset(
        {PharmacyRecognitionStatus.CONFIRMED, PharmacyRecognitionStatus.REVOKED}
    ),
    PharmacyRecognitionStatus.REVOKED: frozenset({PharmacyRecognitionStatus.REVOKED}),
}


def validate_pharmacy_recognition_status_transition(
    current: PharmacyRecognitionStatus, new: PharmacyRecognitionStatus
) -> None:
    """薬局認定の改訂で許可される状態遷移かを検証する。

    認定確認済みを申請中へ戻す操作と、失効からの復活は認めない。
    認定の終了は失効への遷移で行い、確定の取消しには使わない。
    """
    if new in _ALLOWED_PHARMACY_RECOGNITION_TRANSITIONS[current]:
        return
    raise InvalidPharmacyRecognitionTransitionError(
        "指定された状態へは遷移できません。",
        details={"current_status": current.value, "new_status": new.value},
    )


def validate_store_brand_no_overlap(
    candidate: StoreBrandAssignment, existing: Iterable[StoreBrandAssignment]
) -> None:
    """同一店舗内で屋号の適用期間が重複しないことを検証する。"""
    for other in existing:
        if other.id == candidate.id:
            continue
        if candidate.period.overlaps(other.period):
            raise OverlappingStoreBrandPeriodError()
