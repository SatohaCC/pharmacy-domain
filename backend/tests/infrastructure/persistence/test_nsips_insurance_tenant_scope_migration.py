"""Alembic 0072 -> 0073（insurance 外部IDの法人スコープ一意制約）の往復検証（#1077）。"""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from app.infrastructure.persistence.database import create_app_engine

_ALEMBIC_INI = Path(__file__).resolve().parents[3] / "alembic.ini"


def _seed_tenant_stores_and_patient(
    conn: sa.Connection,
    *,
    tenant_id: str,
    corp_key: str,
    store_ids: tuple[str, ...],
    patient_id: str,
    public_ref: str,
) -> None:
    conn.execute(
        sa.text(
            "INSERT INTO corporations "
            "(id, corporation_key, category, name, representative_name, address, "
            "status, usage_status, created_at, updated_at) "
            "VALUES (:tid, :ckey, 'corporation', 'テスト法人', '', '', "
            "'active', 'active', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
        ),
        {"tid": tenant_id, "ckey": corp_key},
    )
    for store_id in store_ids:
        conn.execute(
            sa.text(
                "INSERT INTO stores "
                "(id, corporation_id, name, business_status, system_input_status, "
                "created_at, updated_at) "
                "VALUES (:sid, :tid, 'テスト店舗', 'open', 'enabled', "
                "'2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
            ),
            {"sid": store_id, "tid": tenant_id},
        )
    conn.execute(
        sa.text(
            "INSERT INTO care_patient_profiles "
            "(tenant_id, patient_id, allergies, adverse_reactions, public_ref) "
            "VALUES (:tid, :pid, '[]', '[]', :pref)"
        ),
        {"tid": tenant_id, "pid": patient_id, "pref": public_ref},
    )


def test_migration_0072_to_0073_enforces_tenant_scoped_insurance_uniqueness(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """AC-01/AC-02: insurance は法人スコープ一意、rececon は店舗スコープ維持、往復可能。"""
    db_path = tmp_path / "nsips_insurance_scope.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0072_nsips_spec_alignment")
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            _seed_tenant_stores_and_patient(
                conn,
                tenant_id="corp-a",
                corp_key="CORPA1",
                store_ids=("store-a1", "store-a2"),
                patient_id="pat-a1",
                public_ref="pat_0000000000a1",
            )
            _seed_tenant_stores_and_patient(
                conn,
                tenant_id="corp-b",
                corp_key="CORPB1",
                store_ids=("store-b1",),
                patient_id="pat-b1",
                public_ref="pat_0000000000b1",
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "0073_nsips_insurance_tenant_scope")
    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO care_patient_external_ids "
                    "(tenant_id, store_id, kind, ref_a, ref_b, patient_id, created_at) "
                    "VALUES ('corp-a', 'store-a1', 'insurance', '1234', '567890', 'pat-a1', "
                    "'2026-02-01T00:00:00+00:00')"
                )
            )
            # 同一法人・別店舗・同一保険証は拒否される
            with pytest.raises(IntegrityError):
                conn.execute(
                    sa.text(
                        "INSERT INTO care_patient_external_ids "
                        "(tenant_id, store_id, kind, ref_a, ref_b, patient_id, created_at) "
                        "VALUES ('corp-a', 'store-a2', 'insurance', '1234', '567890', 'pat-a1', "
                        "'2026-02-01T00:00:00+00:00')"
                    )
                )
            # 別法人・同一保険証は許可される
            conn.execute(
                sa.text(
                    "INSERT INTO care_patient_external_ids "
                    "(tenant_id, store_id, kind, ref_a, ref_b, patient_id, created_at) "
                    "VALUES ('corp-b', 'store-b1', 'insurance', '1234', '567890', 'pat-b1', "
                    "'2026-02-01T00:00:00+00:00')"
                )
            )
            # rececon は店舗スコープを維持し、同一法人・別店舗で同じ値を登録できる
            conn.execute(
                sa.text(
                    "INSERT INTO care_patient_external_ids "
                    "(tenant_id, store_id, kind, ref_a, ref_b, patient_id, created_at) "
                    "VALUES ('corp-a', 'store-a1', 'rececon', 'P001', '', 'pat-a1', "
                    "'2026-02-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_patient_external_ids "
                    "(tenant_id, store_id, kind, ref_a, ref_b, patient_id, created_at) "
                    "VALUES ('corp-a', 'store-a2', 'rececon', 'P001', '', 'pat-a1', "
                    "'2026-02-01T00:00:00+00:00')"
                )
            )
    finally:
        engine_after.dispose()

    command.downgrade(cfg, "0072_nsips_spec_alignment")
    engine_down = create_app_engine(str(db_path))
    try:
        with engine_down.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO care_patient_external_ids "
                    "(tenant_id, store_id, kind, ref_a, ref_b, patient_id, created_at) "
                    "VALUES ('corp-a', 'store-a2', 'insurance', '1234', '567890', 'pat-a1', "
                    "'2026-02-01T00:00:00+00:00')"
                )
            )
    finally:
        engine_down.dispose()

    # 既存重複データがある状態での upgrade は明示的に拒否する
    with pytest.raises(RuntimeError, match="insurance"):
        command.upgrade(cfg, "0073_nsips_insurance_tenant_scope")
