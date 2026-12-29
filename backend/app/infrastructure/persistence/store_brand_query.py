"""SQLAlchemy を用いた StoreBrandQueryGateway 実装。"""

from collections.abc import Sequence
from datetime import UTC, date

import sqlalchemy as sa
from sqlalchemy import Engine, func, or_, select

from app.application.foundation.audit import AuditedAggregate, AuditMetadata
from app.application.store.contracts import CorporationStoreBrandItem
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.entities import StoreBrandAssignment
from app.domain.store.exceptions import StoreCorporationNotFoundError
from app.domain.store.identifiers import StoreId
from app.domain.store.value_objects import StoreBrandAssignmentRevision
from app.infrastructure.persistence.database import (
    corporation_store_brands_table as brands,
)
from app.infrastructure.persistence.database import (
    corporations_table,
    stores_table,
)
from app.infrastructure.persistence.database import (
    store_brand_assignment_revisions_table as revs,
)
from app.infrastructure.persistence.database import (
    store_brand_assignments_table as assigns,
)
from app.infrastructure.persistence.database import (
    store_brand_catalog_links_table as links,
)
from app.infrastructure.persistence.store_brand_repository import (
    row_to_brand_revision,
    row_to_store_brand,
)
from app.infrastructure.persistence.store_location_repository import parse_iso_utc, stored_time


def load_effective_brand_names_by_store_id(
    connection: sa.Connection,
    store_ids: Sequence[str],
    *,
    as_of: date,
    recorded_as_of: AwareDatetime | None = None,
) -> dict[str, str]:
    """指定日・記録時点で有効な屋号名を店舗 ID ごとに返す。"""
    if not store_ids:
        return {}
    latest = select(
        revs.c.assignment_id,
        func.max(revs.c.recorded_at).label("recorded_at"),
    ).group_by(revs.c.assignment_id)
    if recorded_as_of is not None:
        latest = latest.where(revs.c.recorded_at <= stored_time(recorded_as_of))
    ranked = latest.subquery()
    stmt = (
        select(assigns.c.store_id, revs.c.brand_name)
        .select_from(assigns.join(revs, revs.c.assignment_id == assigns.c.id))
        .join(
            ranked,
            (ranked.c.assignment_id == revs.c.assignment_id)
            & (ranked.c.recorded_at == revs.c.recorded_at),
        )
        .where(
            assigns.c.store_id.in_(list(store_ids)),
            revs.c.valid_from <= as_of,
            or_(revs.c.valid_to.is_(None), revs.c.valid_to > as_of),
        )
        .order_by(revs.c.valid_from.desc(), revs.c.recorded_at.desc())
    )
    result: dict[str, str] = {}
    for row in connection.execute(stmt).mappings():
        sid = str(row["store_id"])
        if sid not in result:
            result[sid] = str(row["brand_name"])
    return result


class SqlAlchemyStoreBrandQueryGateway:
    """店舗屋号の時点照会と改訂履歴照会を担うクエリゲートウェイ実装。"""

    def __init__(self, engine: Engine) -> None:
        self._engine = engine

    def list_corporation_brands(self, corporation_id: str) -> tuple[CorporationStoreBrandItem, ...]:
        """法人が登録した屋号を名前順に返す。"""
        with self._engine.connect() as connection:
            if (
                connection.scalar(
                    select(corporations_table.c.id).where(corporations_table.c.id == corporation_id)
                )
                is None
            ):
                raise StoreCorporationNotFoundError(corporation_id)
            rows = connection.execute(
                select(brands)
                .where(brands.c.corporation_id == corporation_id)
                .order_by(brands.c.name)
            ).mappings()
            return tuple(
                CorporationStoreBrandItem(str(row["id"]), corporation_id, str(row["name"]))
                for row in rows
            )

    def store_exists(self, store_id: StoreId) -> bool:
        """対象店舗が存在するかを返す。"""
        stmt = select(stores_table.c.id).where(stores_table.c.id == store_id.value).limit(1)
        with self._engine.connect() as connection:
            return connection.execute(stmt).first() is not None

    def list_brands(
        self,
        store_id: StoreId,
        *,
        as_of: date | None = None,
        recorded_as_of: AwareDatetime | None = None,
    ) -> tuple[AuditedAggregate[StoreBrandAssignment], ...]:
        """店舗の屋号割当一覧（有効日・記録時点絞り込み可）を返す。"""
        latest = select(
            revs.c.assignment_id,
            func.max(revs.c.recorded_at).label("recorded_at"),
        ).group_by(revs.c.assignment_id)
        if recorded_as_of is not None:
            latest = latest.where(revs.c.recorded_at <= stored_time(recorded_as_of))
        ranked = latest.subquery()

        stmt = (
            select(
                assigns.c.store_id,
                revs.c.assignment_id.label("id"),
                revs.c.brand_name,
                revs.c.valid_from,
                revs.c.valid_to,
                revs.c.recorded_at,
                revs.c.evidence,
                revs.c.recorded_by,
                links.c.catalog_brand_id,
            )
            .select_from(
                assigns.join(revs, revs.c.assignment_id == assigns.c.id).outerjoin(
                    links, links.c.assignment_id == assigns.c.id
                )
            )
            .join(
                ranked,
                (ranked.c.assignment_id == revs.c.assignment_id)
                & (ranked.c.recorded_at == revs.c.recorded_at),
            )
            .where(assigns.c.store_id == store_id.value)
        )
        if as_of is not None:
            stmt = stmt.where(
                revs.c.valid_from <= as_of,
                or_(revs.c.valid_to.is_(None), revs.c.valid_to > as_of),
            )
        stmt = stmt.order_by(revs.c.valid_from.asc(), revs.c.recorded_at.asc(), assigns.c.id.asc())

        with self._engine.connect() as connection:
            rows = connection.execute(stmt).mappings().all()

        results: list[AuditedAggregate[StoreBrandAssignment]] = []
        for row in rows:
            assignment = row_to_store_brand(row)
            rec_at = parse_iso_utc(str(row["recorded_at"])).value.astimezone(UTC)
            audit = AuditMetadata(
                evidence=str(row["evidence"]) if row["evidence"] is not None else None,
                recorded_by=str(row["recorded_by"]) if row["recorded_by"] is not None else None,
            )
            results.append(
                AuditedAggregate(aggregate=assignment, audit_by_recorded_at={rec_at: audit})
            )
        return tuple(results)

    def list_revisions(
        self, store_id: StoreId, assignment_id: str
    ) -> tuple[tuple[StoreBrandAssignmentRevision, AuditMetadata], ...]:
        """指定屋号割当の改訂履歴と監査メタデータを記録日時昇順で返す。"""
        stmt = (
            select(revs, links.c.catalog_brand_id)
            .select_from(
                assigns.join(revs, revs.c.assignment_id == assigns.c.id).outerjoin(
                    links, links.c.assignment_id == assigns.c.id
                )
            )
            .where(assigns.c.store_id == store_id.value, assigns.c.id == assignment_id)
            .order_by(revs.c.recorded_at.asc())
        )
        with self._engine.connect() as connection:
            rows = connection.execute(stmt).mappings().all()
        return tuple(row_to_brand_revision(row) for row in rows)
