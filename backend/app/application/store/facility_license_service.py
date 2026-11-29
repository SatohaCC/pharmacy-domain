"""行政許可の世代登録、確認改訂、時点照会、免許番号ガード。"""

from dataclasses import replace
from datetime import UTC, date, datetime
from typing import cast

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.ports import Clock, IdGenerator
from app.application.store.contracts import (
    FacilityLicenseItem,
    FacilityLicenseKindValue,
    NarcoticsRetailLicenseCheck,
    RegisterFacilityLicenseInput,
)
from app.application.store.facility_license_ports import (
    AuditedFacilityLicense,
    FacilityLicenseQueryGateway,
    FacilityLicenseUnitOfWorkFactory,
)
from app.application.store.mappers import (
    next_recorded_at,
    parse_recorded_cutoff,
    store_audit_metadata,
    to_application_error,
)
from app.domain.foundation.exceptions import DomainConflictError, DomainError, DomainNotFoundError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import (
    FacilityLicense,
)
from app.domain.store.exceptions import InvalidStoreUpdateError, StoreNotFoundError
from app.domain.store.identifiers import StoreId
from app.domain.store.repositories import StoreRepository
from app.domain.store.services import (
    narcotics_retail_number,
    validate_license_period,
)
from app.domain.store.value_objects import (
    FacilityLicenseKind,
)


def to_facility_license_item(license: FacilityLicense, audit: AuditMetadata) -> FacilityLicenseItem:
    """行政許可の状態と監査情報を公開契約に変換する。"""
    return FacilityLicenseItem(
        id=license.id,
        store_id=license.store_id.value,
        kind=cast(FacilityLicenseKindValue, license.kind.value),
        holder=license.holder,
        issuer=license.issuer,
        number=license.number,
        valid_from=license.period.valid_from,
        valid_to=license.period.valid_to,
        expires_on=license.expires_on,
        confirmed=license.confirmed,
        predecessor_id=license.predecessor_id if license.predecessor_id else None,
        recorded_at=license.recorded_at.value.astimezone(UTC),
        evidence=audit.evidence,
        recorded_by=audit.recorded_by,
    )


def _require_store(stores: StoreRepository, store_id: StoreId) -> AwareDatetime:
    store = stores.get(store_id)
    if store is None:
        raise StoreNotFoundError(store_id.value)
    return store.created_at


def _find_license(items: dict[str, FacilityLicense], target: str) -> FacilityLicense:
    license = items.get(target)
    if license is None:
        raise DomainNotFoundError(
            "指定された行政許可が見つかりません。", details={"license_id": target}
        )
    return license


class FacilityLicenseService:
    """操作ごとにトランザクションを開き、行政許可を店舗単位で扱う。"""

    def __init__(
        self,
        uow_factory: FacilityLicenseUnitOfWorkFactory,
        gateway: FacilityLicenseQueryGateway,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow = uow_factory
        self._gateway = gateway
        self._clock = clock
        self._ids = id_generator

    def _recorded_at(
        self, existing: tuple[AuditedFacilityLicense, ...], registered_at: AwareDatetime
    ) -> AwareDatetime:
        previous = max(
            (license.recorded_at for license, _ in existing),
            key=lambda timestamp: timestamp.value.astimezone(UTC),
            default=registered_at,
        )
        return next_recorded_at(AwareDatetime(self._clock.now()), previous)

    def register_facility_license(
        self, store_id: str, data: RegisterFacilityLicenseInput
    ) -> FacilityLicenseItem:
        """許可を登録し、更新元が指定された場合は必要に応じて旧世代を閉じる。"""
        try:
            target = StoreId(store_id)
            audit = store_audit_metadata(data.evidence, data.recorded_by)
            with self._uow() as uow:
                registered_at = _require_store(uow.stores, target)
                if uow.stores.get_at(target, data.valid_from) is None:
                    raise InvalidStoreUpdateError(
                        "店舗の登録開始日より前の日付は指定できません。",
                        details={"field": "valid_from"},
                    )
                existing = uow.licenses.list_current(target)
                licenses = {item.id: item for item, _ in existing}
                predecessor_id = data.predecessor_id if data.predecessor_id else None
                new = FacilityLicense(
                    id=self._ids.new_id(),
                    store_id=target,
                    kind=FacilityLicenseKind(data.kind),
                    holder=data.holder,
                    issuer=data.issuer,
                    number=data.number,
                    period=EffectiveDateRange(data.valid_from, data.valid_to),
                    expires_on=data.expires_on,
                    confirmed=data.confirmed,
                    recorded_at=self._recorded_at(existing, registered_at),
                    predecessor_id=predecessor_id,
                )
                old = None
                closed = None
                if predecessor_id is not None:
                    old = _find_license(licenses, predecessor_id)
                    if any(item.predecessor_id == predecessor_id for item in licenses.values()):
                        raise DomainConflictError("指定された許可には後継世代が登録済みです。")
                    closed = old.supersede_with(new)
                    licenses[predecessor_id] = closed
                validate_license_period(new, licenses.values())
                if closed is not None and closed != old:
                    uow.licenses.append(closed, audit)
                uow.licenses.append(new, audit)
                uow.commit()
            return to_facility_license_item(new, audit)
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def confirm_facility_license(
        self,
        store_id: str,
        license_id: str | tuple[FacilityLicenseKindValue, str, date],
        *,
        confirmed: bool,
        evidence: str | None,
        recorded_by: str,
    ) -> FacilityLicenseItem:
        """指定の許可世代の確認状態を追記改訂する。"""
        try:
            target = StoreId(store_id)
            audit = store_audit_metadata(evidence, recorded_by)
            with self._uow() as uow:
                registered_at = _require_store(uow.stores, target)
                existing = uow.licenses.list_current(target)
                if isinstance(license_id, str):
                    license = _find_license({item.id: item for item, _ in existing}, license_id)
                else:
                    matches = [
                        item
                        for item, _ in existing
                        if (item.kind.value, item.number, item.period.valid_from) == license_id
                    ]
                    if len(matches) != 1:
                        if not matches:
                            raise DomainNotFoundError("指定された行政許可が見つかりません。")
                        raise DomainConflictError("更新する行政許可を一意に特定できません。")
                    license = matches[0]
                updated = replace(
                    license,
                    confirmed=confirmed,
                    recorded_at=self._recorded_at(existing, registered_at),
                )
                uow.licenses.append(updated, audit)
                uow.commit()
            return to_facility_license_item(updated, audit)
        except DomainError as exc:
            raise to_application_error(exc) from exc

    def list_facility_licenses(
        self, store_id: str, *, as_of: date | None, recorded_as_of: datetime | None
    ) -> tuple[FacilityLicenseItem, ...]:
        """期間指定がなければ、各世代を指定記録時点の状態で取得する。"""
        _, items = self._read(store_id, as_of, recorded_as_of)
        return tuple(
            to_facility_license_item(item, audit)
            for item, audit in items
            if as_of is None or item.is_valid_on(as_of)
        )

    def check_narcotics_retail_license(
        self, store_id: str, *, as_of: date, recorded_as_of: datetime | None
    ) -> NarcoticsRetailLicenseCheck:
        """指定日に両業務で参照できる免許番号があるかを判定する。"""
        target, items = self._read(store_id, as_of, recorded_as_of)
        number = narcotics_retail_number(target, as_of, (item for item, _ in items))
        return NarcoticsRetailLicenseCheck(as_of, allowed=number is not None, license_number=number)

    def _read(
        self, store_id: str, as_of: date | None, recorded_as_of: datetime | None
    ) -> tuple[StoreId, tuple[AuditedFacilityLicense, ...]]:
        try:
            target = StoreId(store_id)
            cutoff = parse_recorded_cutoff(recorded_as_of) if recorded_as_of is not None else None
            items = self._gateway.list_for_store(target, as_of=as_of, recorded_as_of=cutoff)
            if items is None:
                raise StoreNotFoundError(store_id)
        except DomainError as exc:
            raise to_application_error(exc) from exc
        return target, items
