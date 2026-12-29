"""SQLAlchemy による保険薬局指定の永続化と店舗スナップショット取得。"""

from datetime import date

from sqlalchemy import Connection, Engine, RowMapping, func, insert, select

from app.application.foundation.audit import AuditMetadata
from app.application.store.insurance_designation_ports import (
    AuditedDesignation,
    StoreOperationalSnapshotData,
)
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import InsuranceDesignation
from app.domain.store.identifiers import StoreId
from app.domain.store.primitives import (
    InsurancePharmacyCode,
)
from app.domain.store.value_objects import (
    StoreSchedule,
)
from app.infrastructure.persistence.database import insurance_designation_revisions_table
from app.infrastructure.persistence.facility_license_repository import (
    SqlAlchemyFacilityLicenseRepository,
)
from app.infrastructure.persistence.store_brand_query import (
    load_effective_brand_names_by_store_id,
)
from app.infrastructure.persistence.store_location_query import load_store_locations
from app.infrastructure.persistence.store_location_repository import parse_iso_utc, stored_time
from app.infrastructure.persistence.store_operation_repository import load_effective_operations
from app.infrastructure.persistence.store_repository import load_store_history

_revisions = insurance_designation_revisions_table


def _timestamp(raw: str | None) -> AwareDatetime | None:
    return parse_iso_utc(raw) if raw is not None else None


def _hydrate(row: RowMapping) -> AuditedDesignation:
    predecessor = row["predecessor_id"]
    return (
        InsuranceDesignation(
            id=row["designation_id"],
            store_id=StoreId(row["store_id"]),
            corporation_id=CorporationId(row["corporation_id"]),
            code=InsurancePharmacyCode(row["prefecture"], row["fee_schedule"], row["institution"]),
            period=EffectiveDateRange(row["valid_from"], row["valid_to"]),
            designated_on=row["designated_on"],
            recorded_at=parse_iso_utc(row["recorded_at"]),
            predecessor_id=predecessor if predecessor is not None else None,
            electronic_certificate_installed_at=_timestamp(row["certificate_at"]),
            activated_at=_timestamp(row["activated_at"]),
        ),
        AuditMetadata(evidence=row["evidence"], recorded_by=row["recorded_by"]),
    )


class SqlAlchemyInsuranceDesignationRepository:
    """指定の最新改訂と追記を扱う。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def get(self, designation_id: str) -> AuditedDesignation | None:
        """指定 ID の最新改訂を店舗をまたいで取得する。"""
        cols = _revisions.c
        stmt = (
            select(_revisions)
            .where(cols.designation_id == designation_id)
            .order_by(cols.recorded_at.desc())
            .limit(1)
        )
        row = self._connection.execute(stmt).mappings().one_or_none()
        return _hydrate(row) if row is not None else None

    def list_for_store(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None = None
    ) -> tuple[AuditedDesignation, ...]:
        """各指定の記録時点に対応した改訂を取得する。"""
        cols = _revisions.c
        candidates = select(
            _revisions,
            func.row_number()
            .over(partition_by=cols.designation_id, order_by=cols.recorded_at.desc())
            .label("rank"),
        ).where(cols.store_id == store_id.value)
        if recorded_as_of is not None:
            candidates = candidates.where(cols.recorded_at <= stored_time(recorded_as_of))
        ranked = candidates.subquery()
        statement = (
            select(ranked)
            .where(ranked.c.rank == 1)
            .order_by(ranked.c.valid_from, ranked.c.designation_id)
        )
        return tuple(_hydrate(row) for row in self._connection.execute(statement).mappings())

    def append(self, item: InsuranceDesignation, audit: AuditMetadata) -> None:
        """既存の改訂を保持したまま新しい改訂を保存する。"""
        certificate = item.electronic_certificate_installed_at
        activated = item.activated_at
        self._connection.execute(
            insert(_revisions).values(
                designation_id=item.id,
                store_id=item.store_id.value,
                corporation_id=item.corporation_id.value,
                prefecture=item.code.prefecture,
                fee_schedule=item.code.fee_schedule,
                institution=item.code.institution,
                designated_on=item.designated_on,
                valid_from=item.period.valid_from,
                valid_to=item.period.valid_to,
                predecessor_id=item.predecessor_id if item.predecessor_id else None,
                certificate_at=stored_time(certificate) if certificate else None,
                activated_at=stored_time(activated) if activated else None,
                recorded_at=stored_time(item.recorded_at),
                evidence=audit.evidence,
                recorded_by=audit.recorded_by,
            )
        )


class SqlAlchemyInsuranceDesignationQueryGateway:
    """履歴の読み取りを同一トランザクション内にまとめる。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_for_store(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None
    ) -> tuple[AuditedDesignation, ...] | None:
        """店舗が存在する場合に指定一覧を返す。"""
        with self._engine.connect() as connection:
            history = load_store_history(connection, store_id)
            if history is None or (
                recorded_as_of is not None
                and history.aggregate.events[0].recorded_at.value > recorded_as_of.value
            ):
                return None
            return SqlAlchemyInsuranceDesignationRepository(connection).list_for_store(
                store_id, recorded_as_of=recorded_as_of
            )

    def get_snapshot(
        self, store_id: StoreId, *, as_of: date, recorded_as_of: AwareDatetime | None
    ) -> StoreOperationalSnapshotData | None:
        """指定時点の構成データを同じ DB スナップショットで読む。"""
        with self._engine.connect() as connection:
            if connection.dialect.name == "postgresql":
                connection.execution_options(isolation_level="REPEATABLE READ")
            history = load_store_history(connection, store_id)
            if history is None:
                return None
            store = history.aggregate.snapshot_at(as_of, recorded_as_of)
            if store is None:
                return None
            operations = load_effective_operations(
                connection, store_id, as_of=as_of, recorded_as_of=recorded_as_of
            )
            schedule = next(
                (item.data for item, _ in operations if isinstance(item.data, StoreSchedule)), None
            )
            return StoreOperationalSnapshotData(
                store=store,
                location=next(
                    iter(
                        load_store_locations(
                            connection, store_id, as_of=as_of, recorded_as_of=recorded_as_of
                        )
                    ),
                    None,
                ),
                schedule=schedule,
                licenses=SqlAlchemyFacilityLicenseRepository(connection).list_current(
                    store_id, recorded_as_of=recorded_as_of
                ),
                designations=SqlAlchemyInsuranceDesignationRepository(connection).list_for_store(
                    store_id, recorded_as_of=recorded_as_of
                ),
                brand_name=load_effective_brand_names_by_store_id(
                    connection, [store_id.value], as_of=as_of, recorded_as_of=recorded_as_of
                ).get(store_id.value),
            )
