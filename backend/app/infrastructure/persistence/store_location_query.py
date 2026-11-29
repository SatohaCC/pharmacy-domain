"""SQLAlchemy を用いた StoreLocationQueryGateway 実装。"""

from datetime import UTC, date

from sqlalchemy import Connection, Engine, func, or_, select

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import StoreLocation
from app.domain.store.identifiers import StoreId, StoreLocationId
from app.domain.store.value_objects import StoreLocationRevision
from app.infrastructure.persistence.database import (
    store_location_revisions_table as revs,
)
from app.infrastructure.persistence.database import (
    store_locations_table as locs,
)
from app.infrastructure.persistence.database import (
    stores_table,
)
from app.infrastructure.persistence.store_location_repository import (
    parse_iso_utc,
    row_to_location_revision,
    row_to_store_location,
    stored_time,
)


def load_store_locations(
    connection: Connection,
    store_id: StoreId,
    *,
    as_of: date | None,
    recorded_as_of: AwareDatetime | None,
) -> tuple[AuditedAggregate[StoreLocation], ...]:
    """既存の読み取りトランザクションで物理拠点の履歴を復元する。"""
    latest = select(
        revs.c.location_id,
        func.max(revs.c.recorded_at).label("recorded_at"),
    ).group_by(revs.c.location_id)
    if recorded_as_of is not None:
        latest = latest.where(revs.c.recorded_at <= stored_time(recorded_as_of))
    ranked = latest.subquery()

    stmt = (
        select(
            locs.c.store_id,
            revs.c.location_id.label("id"),
            revs.c.address,
            revs.c.section,
            revs.c.latitude,
            revs.c.longitude,
            revs.c.has_privacy_counter,
            revs.c.is_smoke_free_premises,
            revs.c.is_independent_from_medical_institution,
            revs.c.valid_from,
            revs.c.valid_to,
            revs.c.recorded_at,
            revs.c.evidence,
            revs.c.recorded_by,
        )
        .select_from(locs.join(revs, revs.c.location_id == locs.c.id))
        .join(
            ranked,
            (ranked.c.location_id == revs.c.location_id)
            & (ranked.c.recorded_at == revs.c.recorded_at),
        )
        .where(locs.c.store_id == store_id.value)
    )
    if as_of is not None:
        stmt = stmt.where(
            revs.c.valid_from <= as_of,
            or_(revs.c.valid_to.is_(None), revs.c.valid_to > as_of),
        )
    stmt = stmt.order_by(revs.c.valid_from.asc(), revs.c.recorded_at.asc(), locs.c.id.asc())

    rows = connection.execute(stmt).mappings().all()

    results: list[AuditedAggregate[StoreLocation]] = []
    for row in rows:
        loc = row_to_store_location(row)
        rec_at = parse_iso_utc(str(row["recorded_at"])).value.astimezone(UTC)
        audit = AuditMetadata(
            evidence=str(row["evidence"]) if row["evidence"] is not None else None,
            recorded_by=str(row["recorded_by"]) if row["recorded_by"] is not None else None,
        )
        results.append(AuditedAggregate(aggregate=loc, audit_by_recorded_at={rec_at: audit}))
    return tuple(results)


class SqlAlchemyStoreLocationQueryGateway:
    """物理拠点の時点照会と改訂履歴照会を担うクエリゲートウェイ実装。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def store_exists(self, store_id: StoreId) -> bool:
        """対象店舗が存在するかを返す。"""
        stmt = select(stores_table.c.id).where(stores_table.c.id == store_id.value).limit(1)
        with self._engine.connect() as connection:
            return connection.execute(stmt).first() is not None

    def list_locations(
        self,
        store_id: StoreId,
        *,
        as_of: date | None = None,
        recorded_as_of: AwareDatetime | None = None,
    ) -> tuple[AuditedAggregate[StoreLocation], ...]:
        """店舗の物理拠点一覧（有効日・記録時点絞り込み可）を返す。"""
        with self._engine.connect() as connection:
            return load_store_locations(
                connection, store_id, as_of=as_of, recorded_as_of=recorded_as_of
            )

    def list_revisions(
        self, store_id: StoreId, location_id: StoreLocationId
    ) -> tuple[tuple[StoreLocationRevision, AuditMetadata], ...]:
        """指定物理拠点の改訂履歴と監査メタデータを記録日時昇順で返す。"""
        stmt = (
            select(revs)
            .select_from(locs.join(revs, revs.c.location_id == locs.c.id))
            .where(locs.c.store_id == store_id.value, locs.c.id == location_id.value)
            .order_by(revs.c.recorded_at.asc())
        )
        with self._engine.connect() as connection:
            rows = connection.execute(stmt).mappings().all()
        return tuple(row_to_location_revision(row) for row in rows)
