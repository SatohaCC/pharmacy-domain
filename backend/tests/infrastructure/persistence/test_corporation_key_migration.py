"""Alembic 0027 -> 0028 マイグレーション（法人Key追加・既存移行・可逆性）のテスト。"""

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from sqlalchemy.exc import IntegrityError

from app.infrastructure.persistence.database import create_app_engine

_ALEMBIC_INI = Path(__file__).resolve().parents[3] / "alembic.ini"


def test_migration_0027_to_0028_populates_unique_corporation_keys_and_downgrades(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    db_path = tmp_path / "corp_key_migration.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0027_care_settings_and_events")
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, category, name, representative_name, corporate_number, address, "
                    "status, usage_status, created_at, updated_at) "
                    "VALUES "
                    "('corp-1', 'corporation', '薬局1', '代表1', NULL, '', 'active', "
                    "'active', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00'), "
                    "('corp-2', 'individual', '薬局2', '代表2', NULL, '', 'active', "
                    "'active', '2026-01-01T00:01:00+00:00', '2026-01-01T00:01:00+00:00')"
                )
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "head")
    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            rows = (
                conn.execute(sa.text("SELECT id, corporation_key FROM corporations ORDER BY id"))
                .mappings()
                .all()
            )
            keys = [str(r["corporation_key"]) for r in rows]
            assert len(keys) == 2
            assert len(set(keys)) == 2
            for key in keys:
                assert len(key) == 6
                assert key.isalnum()
                assert key == key.upper()

        with pytest.raises(IntegrityError), engine_after.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, corporate_number, "
                    "address, status, usage_status, created_at, updated_at) "
                    "VALUES "
                    "('corp-dup', :dup_key, 'corporation', '重複', '代表', NULL, '', "
                    "'active', 'active', '2026-01-02T00:00:00+00:00', '2026-01-02T00:00:00+00:00')"
                ),
                {"dup_key": keys[0]},
            )
    finally:
        engine_after.dispose()

    command.downgrade(cfg, "0027_care_settings_and_events")
    engine_down = create_app_engine(str(db_path))
    try:
        inspector = sa.inspect(engine_down)
        columns = {col["name"] for col in inspector.get_columns("corporations")}
        assert "corporation_key" not in columns
    finally:
        engine_down.dispose()
