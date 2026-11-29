"""法人別の店舗屋号を保存する。"""

from sqlalchemy import Connection, insert, select
from sqlalchemy.exc import IntegrityError

from app.application.store.contracts import CorporationStoreBrandItem
from app.domain.foundation.exceptions import DomainConflictError
from app.infrastructure.persistence.database import (
    corporation_store_brands_table as brands,
)
from app.infrastructure.persistence.database import store_brand_catalog_links_table


class SqlAlchemyCorporationStoreBrandRepository:
    """法人別の店舗屋号と割当の参照を記録する。"""

    def __init__(self, connection: Connection) -> None:
        self._connection = connection

    def get(self, brand_id: str) -> CorporationStoreBrandItem | None:
        """指定された屋号を取得する。"""
        row = (
            self._connection.execute(select(brands).where(brands.c.id == brand_id))
            .mappings()
            .one_or_none()
        )
        if row is None:
            return None
        return CorporationStoreBrandItem(
            str(row["id"]), str(row["corporation_id"]), str(row["name"])
        )

    def add(self, brand: CorporationStoreBrandItem) -> None:
        """同じ法人に屋号を一つ登録する。"""
        try:
            self._connection.execute(
                insert(brands).values(
                    id=brand.id, corporation_id=brand.corporation_id, name=brand.name
                )
            )
        except IntegrityError as exc:
            raise DomainConflictError("この法人には同じ屋号が登録されています。") from exc

    def link(self, assignment_id: str, brand_id: str) -> None:
        """店舗への適用記録と屋号を紐づける。"""
        self._connection.execute(
            insert(store_brand_catalog_links_table).values(
                assignment_id=assignment_id, catalog_brand_id=brand_id
            )
        )

    def linked_brand_id(self, assignment_id: str) -> str | None:
        """すでに割り当てられているカタログ上の屋号を取得する。"""
        links = store_brand_catalog_links_table
        value = self._connection.scalar(
            select(links.c.catalog_brand_id).where(links.c.assignment_id == assignment_id)
        )
        return str(value) if value is not None else None
