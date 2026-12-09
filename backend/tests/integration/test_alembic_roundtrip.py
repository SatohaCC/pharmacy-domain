"""Alembic 全マイグレーションリビジョンの upgrade -> downgrade -> upgrade 往復検証。"""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import inspect

from app.infrastructure.persistence.database import create_app_engine, migration_connection

_BACKEND_DIR = Path(__file__).resolve().parents[2]
_ALEMBIC_INI = _BACKEND_DIR / "alembic.ini"


def _build_alembic_config() -> Config:
    config = Config(str(_ALEMBIC_INI))
    config.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))
    return config


def _inspect_schema(db_path: Path) -> tuple[set[str], tuple[str, ...]]:
    engine = create_app_engine(str(db_path))
    try:
        with engine.connect() as connection:
            tables = set(inspect(connection).get_table_names())
            heads = MigrationContext.configure(connection).get_current_heads()
            return tables, heads
    finally:
        engine.dispose()


def test_alembic_full_roundtrip_upgrade_downgrade_upgrade(tmp_path: Path) -> None:
    """空 DB から全リビジョンを head まで適用し、base へ戻して再適用しても一致すること。"""
    db_path = tmp_path / "alembic_roundtrip.db"
    config = _build_alembic_config()
    expected_heads = tuple(ScriptDirectory.from_config(config).get_heads())

    engine = create_app_engine(str(db_path))
    try:
        with migration_connection(engine) as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
    finally:
        engine.dispose()

    initial_tables, initial_heads = _inspect_schema(db_path)
    assert initial_heads == expected_heads
    assert "alembic_version" in initial_tables
    assert len(initial_tables) > 1

    engine = create_app_engine(str(db_path))
    try:
        with migration_connection(engine) as connection:
            config.attributes["connection"] = connection
            command.downgrade(config, "base")
    finally:
        engine.dispose()

    base_tables, base_heads = _inspect_schema(db_path)
    assert base_heads == ()
    assert base_tables <= {"alembic_version"}

    engine = create_app_engine(str(db_path))
    try:
        with migration_connection(engine) as connection:
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
    finally:
        engine.dispose()

    reapplied_tables, reapplied_heads = _inspect_schema(db_path)
    assert reapplied_heads == expected_heads
    assert reapplied_tables == initial_tables
