"""保険薬局指定の登録・確認・適用と店舗スナップショットのユースケース。"""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, date, datetime

from app.application.foundation.ports import Clock, IdGenerator
from app.application.store.contracts import (
    InsuranceDesignationItem,
    NarcoticsRetailLicenseCheck,
    RegisterInsuranceDesignationInput,
    StoreDayHoursView,
    StoreOperationalSnapshot,
    format_pharmacy_name,
)
from app.application.store.facility_license_service import to_facility_license_item
from app.application.store.insurance_designation_ports import (
    AuditedDesignation,
    InsuranceDesignationQueryGateway,
    InsuranceDesignationUnitOfWorkFactory,
)
from app.application.store.location_mappers import to_store_location_item
from app.application.store.mappers import (
    next_recorded_at,
    parse_recorded_cutoff,
    store_audit_metadata,
    to_application_error,
    to_store_item,
)
from app.application.store.operation_mappers import to_interval_data
from app.domain.foundation.exceptions import DomainConflictError, DomainError, DomainNotFoundError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import InsuranceDesignation
from app.domain.store.exceptions import (
    InvalidStoreUpdateError,
    StoreNotFoundError,
)
from app.domain.store.identifiers import StoreId
from app.domain.store.primitives import (
    InsurancePharmacyCode,
)
from app.domain.store.services import (
    narcotics_retail_number,
    switch_insurance_designation,
)
from app.domain.store.value_objects import (
    StoreSchedule,
)

type _DesignationChange = Callable[
    [InsuranceDesignation, tuple[InsuranceDesignation, ...], AwareDatetime, AwareDatetime],
    tuple[InsuranceDesignation, InsuranceDesignation | None],
]


def _item(audited: AuditedDesignation) -> InsuranceDesignationItem:
    item, audit = audited
    predecessor = item.predecessor_id
    certificate = item.electronic_certificate_installed_at
    activated = item.activated_at
    return InsuranceDesignationItem(
        id=item.id,
        store_id=item.store_id.value,
        corporation_id=item.corporation_id.value,
        prefecture=item.code.prefecture,
        fee_schedule=item.code.fee_schedule,
        institution=item.code.institution,
        code=item.code.value,
        designated_on=item.designated_on,
        valid_from=item.period.valid_from,
        valid_to=item.period.valid_to,
        predecessor_id=predecessor if predecessor else None,
        electronic_certificate_installed_at=certificate.value.astimezone(UTC)
        if certificate
        else None,
        activated_at=activated.value.astimezone(UTC) if activated else None,
        recorded_at=item.recorded_at.value.astimezone(UTC),
        evidence=audit.evidence,
        recorded_by=audit.recorded_by,
    )


def _hours(day: date, schedule: StoreSchedule | None) -> StoreDayHoursView | None:
    if schedule is None:
        return None
    hours = schedule.hours_on(day)
    return StoreDayHoursView(
        on=day,
        regular_intervals=to_interval_data(hours.regular_intervals),
        opening_intervals=to_interval_data(hours.opening_intervals),
        rotation_intervals=to_interval_data(hours.rotation_intervals),
        exception_kind=hours.exception_kind,
        status=None,
    )


def _record_after(
    now: AwareDatetime, existing: tuple[AuditedDesignation, ...], floor: AwareDatetime
) -> AwareDatetime:
    previous = max(
        (floor, *(item.recorded_at for item, _ in existing)),
        key=lambda timestamp: timestamp.value.astimezone(UTC),
    )
    return next_recorded_at(now, previous)


class InsuranceDesignationService:
    """指定を追記管理し、同じ効力日・記録時点で店舗情報を復元する。"""

    def __init__(
        self,
        uow_factory: InsuranceDesignationUnitOfWorkFactory,
        gateway: InsuranceDesignationQueryGateway,
        clock: Clock,
        id_generator: IdGenerator,
    ) -> None:
        self._uow = uow_factory
        self._gateway = gateway
        self._clock = clock
        self._ids = id_generator

    def register_insurance_designation(
        self, store_id: str, data: RegisterInsuranceDesignationInput
    ) -> InsuranceDesignationItem:
        """既存の指定を参照する登録を行い、適用開始は保留する。"""
        try:
            target = StoreId(store_id)
            predecessor = data.predecessor_id if data.predecessor_id else None
            code = InsurancePharmacyCode(data.prefecture, data.fee_schedule, data.institution)
            audit = store_audit_metadata(data.evidence, data.recorded_by)
            with self._uow() as uow:
                store = uow.stores.get(target)
                if store is None:
                    raise StoreNotFoundError(store_id)
                if uow.stores.get_at(target, data.valid_from) is None:
                    raise InvalidStoreUpdateError(
                        "店舗の登録開始日より前の日付は指定できません。",
                        details={"field": "valid_from"},
                    )
                if (
                    data.corporation_id is not None
                    and data.corporation_id != store.corporation_id.value
                ):
                    raise InvalidStoreUpdateError(
                        "現在の開設者と異なる法人には保険薬局指定を登録できません。",
                        details={"field": "corporation_id"},
                    )
                if predecessor is not None and uow.designations.get(predecessor) is None:
                    raise DomainNotFoundError("指定された承継元が見つかりません。")
                # 承継参照は既存の指定に限り、登録後は変えられないため循環しない。
                recorded_at = _record_after(
                    AwareDatetime(self._clock.now()),
                    uow.designations.list_for_store(target),
                    store.updated_at,
                )
                item = InsuranceDesignation(
                    id=self._ids.new_id(),
                    store_id=target,
                    corporation_id=store.corporation_id,
                    code=code,
                    designated_on=data.designated_on,
                    period=EffectiveDateRange(data.valid_from, data.valid_to),
                    predecessor_id=predecessor,
                    recorded_at=recorded_at,
                )
                uow.designations.append(item, audit)
                uow.commit()
        except DomainError as exc:
            raise to_application_error(exc) from exc
        return _item((item, audit))

    def complete_pending_designation(
        self,
        store_id: str,
        *,
        code: str,
        designated_on: date,
        valid_from: date,
        installed_at: datetime,
        evidence: str | None,
        recorded_by: str,
    ) -> InsuranceDesignationItem:
        """準備中の指定を業務項目で特定し、証明書の確認と切替を一度に記録する。"""

        def complete(
            target: InsuranceDesignation,
            others: tuple[InsuranceDesignation, ...],
            now: AwareDatetime,
            recorded_at: AwareDatetime,
        ) -> tuple[InsuranceDesignation, InsuranceDesignation | None]:
            installed = parse_recorded_cutoff(installed_at)
            confirmed = target.confirm_certificate(installed, now=now, recorded_at=recorded_at)
            return switch_insurance_designation(confirmed, others, recorded_at)

        return self._change(
            store_id,
            evidence,
            recorded_by,
            complete,
            matches=lambda item: (
                item.activated_at is None
                and item.code.value == code
                and item.designated_on == designated_on
                and item.period.valid_from == valid_from
            ),
        )

    def confirm_electronic_certificate(
        self,
        store_id: str,
        designation_id: str,
        *,
        installed_at: datetime,
        evidence: str | None,
        recorded_by: str,
    ) -> InsuranceDesignationItem:
        """適用前の指定に電子証明書の実際の導入日時を追記する。"""

        def confirm(
            target: InsuranceDesignation,
            others: tuple[InsuranceDesignation, ...],
            now: AwareDatetime,
            recorded_at: AwareDatetime,
        ) -> tuple[InsuranceDesignation, None]:
            installed = parse_recorded_cutoff(installed_at)
            return target.confirm_certificate(installed, now=now, recorded_at=recorded_at), None

        return self._change(
            store_id, evidence, recorded_by, confirm, matches=lambda item: item.id == designation_id
        )

    def activate_insurance_designation(
        self,
        store_id: str,
        designation_id: str,
        *,
        evidence: str | None,
        recorded_by: str,
    ) -> InsuranceDesignationItem:
        """電子証明書を確認済みの指定に切り替える。"""

        def activate(
            target: InsuranceDesignation,
            others: tuple[InsuranceDesignation, ...],
            now: AwareDatetime,
            recorded_at: AwareDatetime,
        ) -> tuple[InsuranceDesignation, InsuranceDesignation | None]:
            return switch_insurance_designation(target, others, recorded_at)

        return self._change(
            store_id,
            evidence,
            recorded_by,
            activate,
            matches=lambda item: item.id == designation_id,
        )

    def _change(
        self,
        store_id: str,
        evidence: str | None,
        recorded_by: str,
        change: _DesignationChange,
        *,
        matches: Callable[[InsuranceDesignation], bool],
    ) -> InsuranceDesignationItem:
        try:
            target_id = StoreId(store_id)
            audit = store_audit_metadata(evidence, recorded_by)
            with self._uow() as uow:
                store = uow.stores.get(target_id)
                if store is None:
                    raise StoreNotFoundError(store_id)
                existing = uow.designations.list_for_store(target_id)
                items = tuple(item for item, _ in existing)
                targets = tuple(item for item in items if matches(item))
                if not targets:
                    raise DomainNotFoundError("指定された保険薬局指定が見つかりません。")
                if len(targets) != 1:
                    raise DomainConflictError("更新対象の保険薬局指定を一意に特定できません。")
                now = AwareDatetime(self._clock.now())
                updated, closed = change(
                    targets[0],
                    items,
                    now,
                    _record_after(now, existing, store.created_at),
                )
                if closed is not None:
                    uow.designations.append(closed, audit)
                uow.designations.append(updated, audit)
                uow.commit()
        except DomainError as exc:
            raise to_application_error(exc) from exc
        return _item((updated, audit))

    def list_insurance_designations(
        self, store_id: str, *, recorded_as_of: datetime | None
    ) -> tuple[InsuranceDesignationItem, ...]:
        """未適用も含めた指定の一覧を取得する。"""
        try:
            cutoff = parse_recorded_cutoff(recorded_as_of) if recorded_as_of is not None else None
            items = self._gateway.list_for_store(StoreId(store_id), recorded_as_of=cutoff)
            if items is None:
                raise StoreNotFoundError(store_id)
        except DomainError as exc:
            raise to_application_error(exc) from exc
        return tuple(map(_item, items))

    def get_operational_snapshot(
        self,
        store_id: str,
        *,
        as_of: date,
        recorded_as_of: datetime | None,
    ) -> StoreOperationalSnapshot:
        """同じ時点の店舗・開設者・営業日時・有効許可・適用コードを返す。"""
        try:
            target = StoreId(store_id)
            cutoff = parse_recorded_cutoff(recorded_as_of) if recorded_as_of is not None else None
            data = self._gateway.get_snapshot(target, as_of=as_of, recorded_as_of=cutoff)
            if data is None:
                raise StoreNotFoundError(store_id)
        except DomainError as exc:
            raise to_application_error(exc) from exc

        number = narcotics_retail_number(target, as_of, (item for item, _ in data.licenses))
        designation = next(
            (item for item in data.designations if item[0].is_applicable_on(as_of)), None
        )
        store_item = replace(
            to_store_item(data.store),
            brand_name=data.brand_name,
            pharmacy_name=format_pharmacy_name(data.brand_name, data.store.name.value),
        )
        return StoreOperationalSnapshot(
            as_of=as_of,
            recorded_as_of=cutoff.value.astimezone(UTC) if cutoff is not None else None,
            store=store_item,
            brand_name=data.brand_name,
            pharmacy_name=store_item.pharmacy_name,
            location=(
                to_store_location_item(
                    data.location.aggregate,
                    audit=data.location.audit_for(data.location.aggregate.recorded_at),
                )
                if data.location is not None
                else None
            ),
            opening_hours=_hours(as_of, data.schedule),
            facility_licenses=tuple(
                to_facility_license_item(item, audit)
                for item, audit in data.licenses
                if item.is_valid_on(as_of)
            ),
            narcotics_retail_license=NarcoticsRetailLicenseCheck(as_of, number is not None, number),
            insurance_designation=_item(designation) if designation else None,
        )
