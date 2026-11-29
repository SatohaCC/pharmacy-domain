"""店舗行政許可の追記改訂を SQLAlchemy で保存・復元する。"""

from datetime import date

from sqlalchemy import Connection, Engine, RowMapping, func, insert, select

from app.application.foundation.audit import AuditMetadata
from app.application.store.facility_license_ports import AuditedFacilityLicense
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import (
    FacilityLicense,
)
from app.domain.store.identifiers import FacilityLicenseId, StoreId
from app.domain.store.value_objects import (
    FacilityLicenseKind,
    StoreChangeKind,
)
from app.infrastructure.persistence.database import (
    facility_license_revisions_table,
    store_events_table,
)
from app.infrastructure.persistence.store_location_repository import parse_iso_utc, stored_time

_revisions = facility_license_revisions_table


def _hydrate(row: RowMapping) -> AuditedFacilityLicense:
    return (
        FacilityLicense(
            id=FacilityLicenseId(row["license_id"]),
            store_id=StoreId(row["store_id"]),
            kind=FacilityLicenseKind(row["kind"]),
            holder=row["holder"],
            issuer=row["issuer"],
            number=row["number"],
            period=EffectiveDateRange(row["valid_from"], row["valid_to"]),
            expires_on=row["expires_on"],
            confirmed=row["confirmed"],
            recorded_at=parse_iso_utc(row["recorded_at"]),
            predecessor_id=FacilityLicenseId(row["predecessor_id"])
            if row["predecessor_id"]
            else None,
        ),
        AuditMetadata(evidence=row["evidence"], recorded_by=row["recorded_by"]),
    )


class SqlAlchemyFacilityLicenseRepository:
    """各許可世代の最新改訂を取得し、書き込み時は行を追記する。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def list_current(
        self, store_id: StoreId, *, recorded_as_of: AwareDatetime | None = None
    ) -> tuple[AuditedFacilityLicense, ...]:
        """指定した記録時点までの改訂から各許可世代を復元する。"""
        cols = _revisions.c
        candidates = select(
            _revisions,
            func.row_number()
            .over(partition_by=cols.license_id, order_by=cols.recorded_at.desc())
            .label("rank"),
        ).where(cols.store_id == store_id.value)
        if recorded_as_of is not None:
            candidates = candidates.where(cols.recorded_at <= stored_time(recorded_as_of))
        ranked = candidates.subquery()
        stmt = (
            select(ranked)
            .where(ranked.c.rank == 1)
            .order_by(ranked.c.valid_from, ranked.c.license_id)
        )
        return tuple(_hydrate(row) for row in self._connection.execute(stmt).mappings())

    def append(self, license: FacilityLicense, audit: AuditMetadata) -> None:
        """店舗の書き込みトランザクション内で新しい改訂を保存する。"""
        self._connection.execute(
            insert(_revisions).values(
                license_id=license.id.value,
                store_id=license.store_id.value,
                kind=license.kind.value,
                holder=license.holder,
                issuer=license.issuer,
                number=license.number,
                valid_from=license.period.valid_from,
                valid_to=license.period.valid_to,
                expires_on=license.expires_on,
                confirmed=license.confirmed,
                predecessor_id=license.predecessor_id.value if license.predecessor_id else None,
                recorded_at=stored_time(license.recorded_at),
                evidence=audit.evidence,
                recorded_by=audit.recorded_by,
            )
        )


class SqlAlchemyFacilityLicenseQueryGateway:
    """店舗の登録を確認して許可世代の指定時点の状態を取得する。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_for_store(
        self,
        store_id: StoreId,
        *,
        as_of: date | None,
        recorded_as_of: AwareDatetime | None,
    ) -> tuple[AuditedFacilityLicense, ...] | None:
        """店舗の効力日と記録時点に合わせて許可を読み出す。"""
        cols = store_events_table.c
        registration = select(cols.sequence).where(
            cols.store_id == store_id.value, cols.kind == StoreChangeKind.REGISTRATION.value
        )
        if as_of is not None:
            registration = registration.where(cols.effective_date <= as_of)
        if recorded_as_of is not None:
            registration = registration.where(cols.recorded_at <= stored_time(recorded_as_of))
        with self._engine.connect() as connection:
            if connection.execute(registration).scalar_one_or_none() is None:
                return None
            return SqlAlchemyFacilityLicenseRepository(connection).list_current(
                store_id, recorded_as_of=recorded_as_of
            )
