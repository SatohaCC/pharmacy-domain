"""保険薬局コード・指定の承継と適用切替の業務規則。"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import UTC, date

from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.identifiers import InsuranceDesignationId, StoreId


@dataclass(frozen=True, slots=True)
class InsurancePharmacyCode:
    """先頭ゼロを保持する都道府県・点数表区分・機関コード。"""

    prefecture: str
    fee_schedule: str
    institution: str

    def __post_init__(self) -> None:
        for name, value, length in (
            ("prefecture", self.prefecture, 2),
            ("fee_schedule", self.fee_schedule, 1),
            ("institution", self.institution, 7),
        ):
            if re.fullmatch(rf"[0-9]{{{length}}}", value) is None:
                raise DomainValidationError(
                    "保険薬局コードの各区分を所定の桁数の数字で指定してください。",
                    details={"field": name, "length": length},
                )

    @property
    def value(self) -> str:
        """レセプト等に渡す10桁コードを返す。"""
        return self.prefecture + self.fee_schedule + self.institution


@dataclass(frozen=True, slots=True)
class InsuranceDesignation:
    """店舗に対する保険薬局指定の改訂を表す。"""

    id: InsuranceDesignationId
    store_id: StoreId
    corporation_id: CorporationId
    code: InsurancePharmacyCode
    designated_on: date
    period: EffectiveDateRange
    recorded_at: AwareDatetime
    predecessor_id: InsuranceDesignationId | None = None
    electronic_certificate_installed_at: AwareDatetime | None = None
    activated_at: AwareDatetime | None = None

    def __post_init__(self) -> None:
        if self.predecessor_id == self.id:
            raise DomainValidationError(
                "同じ保険薬局指定を承継元に指定できません。", details={"field": "predecessor_id"}
            )
        if self.activated_at is not None and self.electronic_certificate_installed_at is None:
            raise DomainValidationError(
                "電子証明書を確認してから保険薬局コードを適用してください。",
                details={"field": "electronic_certificate_installed_at"},
            )

    def confirm_certificate(
        self, installed_at: AwareDatetime, *, now: AwareDatetime, recorded_at: AwareDatetime
    ) -> InsuranceDesignation:
        """実際にインストールした日時を保存する。"""
        if installed_at.value.astimezone(UTC) > now.value.astimezone(UTC):
            raise DomainValidationError(
                "電子証明書のインストール日時は現在以前を指定してください。",
                details={"field": "electronic_certificate_installed_at"},
            )
        if self.activated_at is not None:
            raise DomainConflictError("適用済みの指定のインストール日時は変更できません。")
        return replace(
            self, electronic_certificate_installed_at=installed_at, recorded_at=recorded_at
        )

    def activate(self, recorded_at: AwareDatetime) -> InsuranceDesignation:
        """確認済みの新指定を適用する。"""
        if self.activated_at is not None:
            raise DomainConflictError("この保険薬局指定は適用済みです。")
        return replace(self, activated_at=recorded_at, recorded_at=recorded_at)

    def is_applicable_on(self, day: date) -> bool:
        """指定日に適用するコードかどうかを返す。"""
        return self.activated_at is not None and self.period.contains(day)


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
