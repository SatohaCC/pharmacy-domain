"""店舗の物理拠点・屋号の永続化とバイテンポラル履歴復元テスト（SQLite）。"""

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from app.application.foundation.audit import AuditMetadata
from app.domain.corporate.identifiers import CorporationId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange
from app.domain.store.entities import PharmacyStore, StoreBrandAssignment, StoreLocation
from app.domain.store.identifiers import StoreBrandAssignmentId, StoreId, StoreLocationId
from app.domain.store.primitives import (
    StoreAddress,
    StoreBrandName,
    StoreBuildingSection,
    StoreName,
)
from app.domain.store.value_objects import (
    GeoCoordinates,
    StoreBusinessStatus,
    StoreLocationCompliance,
    StoreSystemInputStatus,
)
from app.infrastructure.persistence.audit import AuditContext
from app.infrastructure.persistence.database import create_app_engine
from app.infrastructure.persistence.store_brand_query import SqlAlchemyStoreBrandQueryGateway
from app.infrastructure.persistence.store_brand_repository import (
    SqlAlchemyStoreBrandAssignmentRepository,
)
from app.infrastructure.persistence.store_location_query import SqlAlchemyStoreLocationQueryGateway
from app.infrastructure.persistence.store_location_repository import (
    SqlAlchemyStoreLocationRepository,
)
from app.infrastructure.persistence.store_repository import SqlAlchemyStoreRepository

_ALEMBIC_INI = Path(__file__).resolve().parents[3] / "alembic.ini"


def test_locations_and_brands_preserve_append_only_revisions_and_bitemporal_queries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "store_loc_brand.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    alembic_cfg = Config(str(_ALEMBIC_INI))
    command.upgrade(alembic_cfg, "head")
    command.downgrade(alembic_cfg, "0012_store_corporation_events")
    command.upgrade(alembic_cfg, "head")

    engine = create_app_engine(str(db_path))
    t0 = AwareDatetime(datetime(2026, 1, 10, 9, 0, tzinfo=UTC))
    t1 = AwareDatetime(t0.value + timedelta(minutes=5))
    t2 = AwareDatetime(t1.value + timedelta(minutes=5))
    store_id = StoreId("store-1")

    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO corporations "
                    "(id, category, name, representative_name, corporate_number, address, "
                    "status, usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'corporation', '法人A', '代表', NULL, '東京都', "
                    "'active', 'active', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
                )
            )
            audit_ctx = AuditContext()
            store_repo = SqlAlchemyStoreRepository(conn, audit_ctx)
            store = PharmacyStore(
                id=store_id,
                name=StoreName("テスト薬局"),
                corporation_id=CorporationId("corp-1"),
                business_status=StoreBusinessStatus.OPEN,
                system_input_status=StoreSystemInputStatus.ENABLED,
                created_at=t0,
                updated_at=t0,
            )
            store_repo.add(store_id, store.register(effective_from=date(2026, 1, 1)))

            loc_repo = SqlAlchemyStoreLocationRepository(conn, audit_ctx)
            loc1 = StoreLocation(
                id=StoreLocationId("loc-1"),
                store_id=store_id,
                address=StoreAddress("東京都千代田区1-1"),
                section=StoreBuildingSection("1F"),
                coordinates=GeoCoordinates.from_optional(35.68, 139.76),
                compliance=StoreLocationCompliance(has_privacy_counter=True),
                period=EffectiveDateRange(date(2026, 1, 1)),
                recorded_at=t0,
            )
            audit_ctx.current = AuditMetadata(evidence="初回拠点", recorded_by="user-1")
            loc_repo.add(loc1)

            audit_ctx.current = AuditMetadata(evidence="設備確認", recorded_by="user-2")
            loc1_updated = loc1.update(
                address=loc1.address,
                section=StoreBuildingSection("1F-B"),
                coordinates=loc1.coordinates,
                compliance=StoreLocationCompliance(
                    has_privacy_counter=True,
                    is_smoke_free_premises=True,
                    is_independent_from_medical_institution=True,
                ),
                recorded_at=t1,
            )
            loc_repo.save(loc1_updated)

            audit_ctx.current = AuditMetadata(evidence="移転", recorded_by="user-3")
            loc1_closed = loc1_updated.close_at(date(2026, 4, 1), recorded_at=t2)
            loc2 = StoreLocation(
                id=StoreLocationId("loc-2"),
                store_id=store_id,
                address=StoreAddress("東京都渋谷区2-2"),
                section=None,
                coordinates=None,
                compliance=StoreLocationCompliance(is_smoke_free_premises=True),
                period=EffectiveDateRange(date(2026, 4, 1)),
                recorded_at=t2,
            )
            loc_repo.save(loc1_closed)
            loc_repo.add(loc2)

            brand_repo = SqlAlchemyStoreBrandAssignmentRepository(conn, audit_ctx)
            brand1 = StoreBrandAssignment(
                id=StoreBrandAssignmentId("brand-1"),
                store_id=store_id,
                brand_name=StoreBrandName("さくら薬局"),
                period=EffectiveDateRange(date(2026, 1, 1)),
                recorded_at=t0,
            )
            audit_ctx.current = AuditMetadata(evidence="屋号設定", recorded_by="user-1")
            brand_repo.add(brand1)
            audit_ctx.current = AuditMetadata(evidence="屋号切替", recorded_by="user-2")
            brand1_closed = brand1.end(end_date=date(2026, 4, 1), recorded_at=t1)
            brand2 = StoreBrandAssignment(
                id=StoreBrandAssignmentId("brand-2"),
                store_id=store_id,
                brand_name=StoreBrandName("ひまわり薬局"),
                period=EffectiveDateRange(date(2026, 4, 1)),
                recorded_at=t1,
            )
            brand_repo.save(brand1_closed)
            brand_repo.add(brand2)

        loc_query = SqlAlchemyStoreLocationQueryGateway(engine)
        # 基準日 2026-03-15 では loc-1 が有効
        march_locs = loc_query.list_locations(store_id, as_of=date(2026, 3, 15))
        assert [item.aggregate.id.value for item in march_locs] == ["loc-1"]
        assert march_locs[0].aggregate.period.valid_to == date(2026, 4, 1)

        # 記録時点 t1（移転前）では loc-1 は valid_to=None、loc-2 は存在しない
        before_relocate = loc_query.list_locations(
            store_id, as_of=date(2026, 4, 15), recorded_as_of=t1
        )
        assert [item.aggregate.id.value for item in before_relocate] == ["loc-1"]
        assert before_relocate[0].aggregate.period.valid_to is None
        assert before_relocate[0].aggregate.section == StoreBuildingSection("1F-B")

        # loc-1 の改訂履歴は 3 件すべて append-only で保持されている
        revisions = loc_query.list_revisions(store_id, StoreLocationId("loc-1"))
        assert len(revisions) == 3
        assert revisions[0][0].section == StoreBuildingSection("1F")
        assert revisions[0][1] == AuditMetadata(evidence="初回拠点", recorded_by="user-1")
        assert revisions[2][0].period.valid_to == date(2026, 4, 1)

        brand_query = SqlAlchemyStoreBrandQueryGateway(engine)
        march_brands = brand_query.list_brands(store_id, as_of=date(2026, 3, 15))
        assert [item.aggregate.brand_name.value for item in march_brands] == ["さくら薬局"]
        april_brands = brand_query.list_brands(store_id, as_of=date(2026, 4, 15))
        assert [item.aggregate.brand_name.value for item in april_brands] == ["ひまわり薬局"]
        before_switch_brands = brand_query.list_brands(
            store_id, as_of=date(2026, 4, 15), recorded_as_of=t0
        )
        assert [item.aggregate.brand_name.value for item in before_switch_brands] == ["さくら薬局"]
        assert len(brand_query.list_revisions(store_id, StoreBrandAssignmentId("brand-1"))) == 2
    finally:
        engine.dispose()
