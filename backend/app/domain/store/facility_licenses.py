"""店舗の行政許可世代、有効期間、麻薬小売業免許の参照規則。"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import date, timedelta
from enum import StrEnum

from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.identifiers import FacilityLicenseId, StoreId


class FacilityLicenseKind(StrEnum):
    """店舗に紐づく行政許可の種別。"""

    PHARMACY_OPENING = "pharmacy_opening"
    NARCOTICS_RETAIL = "narcotics_retail"
    STORE_SALES = "store_sales"
    OTHER = "other"


@dataclass(frozen=True, slots=True)
class FacilityLicense:
    """一つの店舗に紐づく許可世代の指定記録時点での状態。"""

    id: FacilityLicenseId
    store_id: StoreId
    kind: FacilityLicenseKind
    holder: str
    issuer: str
    number: str
    period: EffectiveDateRange
    expires_on: date | None
    confirmed: bool
    recorded_at: AwareDatetime
    predecessor_id: FacilityLicenseId | None = None

    def __post_init__(self) -> None:
        for name, raw, max_length in (
            ("holder", self.holder, 200),
            ("issuer", self.issuer, 200),
            ("number", self.number, 100),
        ):
            value = raw.strip()
            if (
                not value
                or len(value) > max_length
                or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
            ):
                raise DomainValidationError(
                    "行政許可の必須項目の長さまたは文字を確認してください。",
                    details={"field": name, "max_length": max_length},
                )
            object.__setattr__(self, name, value)
        if self.expires_on is not None and self.expires_on < self.period.valid_from:
            raise DomainValidationError(
                "有効期限は有効開始日以降の日付を指定してください。",
                details={"field": "expires_on"},
            )
        if self.kind is FacilityLicenseKind.NARCOTICS_RETAIL and self.expires_on is None:
            raise DomainValidationError(
                "麻薬小売業免許には有効期限が必要です。",
                details={"field": "expires_on"},
            )
        if type(self.confirmed) is not bool:
            raise DomainValidationError(
                "確認状態は真偽値で指定してください。", details={"field": "confirmed"}
            )
        if self.id == self.predecessor_id:
            raise DomainValidationError("同じ許可を更新元に指定できません。")

    @property
    def active_period(self) -> EffectiveDateRange:
        """書類の期限日を含む有効期間を半開区間に変換する。"""
        if self.expires_on is None or self.expires_on == date.max:
            return self.period
        expiry_end = self.expires_on + timedelta(days=1)
        end = min(self.period.valid_to, expiry_end) if self.period.valid_to else expiry_end
        return EffectiveDateRange(self.period.valid_from, end)

    def is_valid_on(self, as_of: date) -> bool:
        """対象日が許可の適用期間内かつ期限内かを判定する。"""
        return self.active_period.contains(as_of)

    def supersede_with(self, successor: FacilityLicense) -> FacilityLicense:
        """同一店舗・同一種別の後継世代で旧世代の適用を終了する。"""
        switch_date = successor.period.valid_from
        if (
            successor.predecessor_id != self.id
            or successor.store_id != self.store_id
            or successor.kind is not self.kind
            or switch_date <= self.period.valid_from
        ):
            raise DomainValidationError(
                "更新元は同一店舗・同一種別の先行する許可を指定してください。",
                details={"field": "predecessor_id"},
            )
        if not self.period.contains(switch_date):
            return self
        return replace(
            self, period=self.period.close_at(switch_date), recorded_at=successor.recorded_at
        )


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
