"""Alembic 0063 -> 0064 マイグレーション（既存フッター設定への過去処方マトリクス補完）のテスト。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.infrastructure.persistence.database import create_app_engine

_ALEMBIC_INI = Path(__file__).resolve().parents[3] / "alembic.ini"

_OLD_THREE_ITEMS: list[dict[str, object]] = [
    {"key": "inquiry", "visible": True},
    {"key": "timeline", "visible": True},
    {"key": "summary", "visible": False},
]
_OLD_TWO_ITEMS: list[dict[str, object]] = [
    {"key": "timeline", "visible": True},
    {"key": "summary", "visible": True},
]
_COMPLETE_FOUR_ITEMS: list[dict[str, object]] = [
    {"key": "timeline", "visible": True},
    {"key": "summary", "visible": True},
    {"key": "inquiry", "visible": True},
    {"key": "prescription_matrix", "visible": False},
]


def _as_list(raw: object) -> list[dict[str, object]] | None:
    if raw is None:
        return None
    if isinstance(raw, str):
        parsed: object = json.loads(raw)
        raw = parsed
    if not isinstance(raw, list):
        return None
    return [item for item in raw if isinstance(item, dict)]


def _latest_revision(connection: sa.Connection, store_id: str | None) -> dict[str, object] | None:
    row = connection.execute(
        sa.text(
            "SELECT sequence, version, store_id, checklists, footer_display, recorded_by "
            "FROM care_settings_revisions "
            "WHERE tenant_id = 'corp-1' AND store_id IS :store_id "
            "ORDER BY sequence DESC LIMIT 1"
        ).bindparams(sa.bindparam("store_id", value=store_id))
    ).one_or_none()
    return dict(row._mapping) if row is not None else None


def test_migration_0063_to_0064_complements_existing_footer_settings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """既存設定の最新改訂と個人設定へ過去処方マトリクス（表示ON）を補完し、履歴と補完済み設定は壊さない。"""
    db_path = tmp_path / "prescription_matrix_footer_migration.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0063_store_settings_masters_footer")
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, corporation_key, category, name, representative_name, address, "
                    "status, usage_status, created_at, updated_at) "
                    "VALUES ('corp-1', 'ABC123', 'corporation', 'テスト法人', '', '', "
                    "'active', 'active', '2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
                )
            )
            for store_id in ("store-1", "store-2"):
                conn.execute(
                    sa.text(
                        "INSERT INTO stores "
                        "(id, corporation_id, name, business_status, system_input_status, "
                        "created_at, updated_at) "
                        "VALUES (:store_id, 'corp-1', 'テスト店舗', 'open', 'enabled', "
                        "'2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
                    ),
                    {"store_id": store_id},
                )
            conn.execute(
                sa.text(
                    "INSERT INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                    "password_hash, created_at, updated_at, must_change_password, token_version) "
                    "VALUES ('user-1', NULL, 'tester-1', 'テスト職員', 'tenant', 'corp-1', "
                    "'active', 'hash', "
                    "'2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00', 0, 0)"
                )
            )
            revisions: list[tuple[int, str, str | None, list[dict[str, object]] | None]] = [
                (1, "v-old-1", "store-1", _OLD_THREE_ITEMS),
                (2, "v-old-2", "store-1", _OLD_TWO_ITEMS),
                (3, "v-corp-1", None, None),
                (4, "v-store-2", "store-2", _COMPLETE_FOUR_ITEMS),
            ]
            for sequence, version, revision_store_id, footer in revisions:
                conn.execute(
                    sa.text(
                        "INSERT INTO care_settings_revisions "
                        "(sequence, version, tenant_id, store_id, checklists, "
                        "nsips_change_policy, store_masters, footer_display, "
                        "recorded_by, recorded_at) "
                        "VALUES (:sequence, :version, 'corp-1', :store_id, '{}', "
                        "NULL, NULL, :footer_display, 'user-1', '2026-01-01T00:00:00+00:00')"
                    ),
                    {
                        "sequence": sequence,
                        "version": version,
                        "store_id": revision_store_id,
                        "footer_display": None if footer is None else json.dumps(footer),
                    },
                )
            conn.execute(
                sa.text(
                    "INSERT INTO care_personal_settings "
                    "(tenant_id, user_id, history_order, footer_display) "
                    "VALUES ('corp-1', 'user-1', 'newest_first', :footer_display)"
                ),
                {"footer_display": json.dumps(_OLD_THREE_ITEMS)},
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "0064_prescription_matrix_footer")

    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            personal_raw = conn.execute(
                sa.text(
                    "SELECT footer_display FROM care_personal_settings "
                    "WHERE tenant_id = 'corp-1' AND user_id = 'user-1'"
                )
            ).scalar_one()
            assert _as_list(personal_raw) == [
                *_OLD_THREE_ITEMS,
                {"key": "prescription_matrix", "visible": True},
            ]

            # 店舗スコープ: 最新改訂の複製（追記専用のため新改訂）へ末尾補完され、旧改訂は不変。
            latest_store1 = _latest_revision(conn, "store-1")
            assert latest_store1 is not None
            assert latest_store1["version"] != "v-old-2"
            assert latest_store1["recorded_by"] == "user-1"
            checklists_raw = latest_store1["checklists"]
            checklists_parsed = (
                json.loads(checklists_raw) if isinstance(checklists_raw, str) else checklists_raw
            )
            assert checklists_parsed == {}
            assert _as_list(latest_store1["footer_display"]) == [
                *_OLD_TWO_ITEMS,
                {"key": "prescription_matrix", "visible": True},
            ]
            old_rows = conn.execute(
                sa.text(
                    "SELECT version, footer_display FROM care_settings_revisions "
                    "WHERE store_id = 'store-1' ORDER BY sequence"
                )
            ).all()
            assert [row.version for row in old_rows] == [
                "v-old-1",
                "v-old-2",
                latest_store1["version"],
            ]
            assert _as_list(old_rows[0].footer_display) == _OLD_THREE_ITEMS
            assert _as_list(old_rows[1].footer_display) == _OLD_TWO_ITEMS

            # 法人スコープ（フッター未設定）と補完済み店舗スコープは新規改訂を作らない。
            latest_corp = _latest_revision(conn, None)
            assert latest_corp is not None
            assert latest_corp["version"] == "v-corp-1"
            assert _as_list(latest_corp["footer_display"]) is None
            latest_store2 = _latest_revision(conn, "store-2")
            assert latest_store2 is not None
            assert latest_store2["version"] == "v-store-2"
            assert _as_list(latest_store2["footer_display"]) == _COMPLETE_FOUR_ITEMS
    finally:
        engine_after.dispose()

    command.downgrade(cfg, "0063_store_settings_masters_footer")
    engine_down = create_app_engine(str(db_path))
    try:
        with engine_down.connect() as conn:
            personal_raw = conn.execute(
                sa.text(
                    "SELECT footer_display FROM care_personal_settings "
                    "WHERE tenant_id = 'corp-1' AND user_id = 'user-1'"
                )
            ).scalar_one()
            assert _as_list(personal_raw) == _OLD_THREE_ITEMS
            latest_store1 = _latest_revision(conn, "store-1")
            assert latest_store1 is not None
            assert _as_list(latest_store1["footer_display"]) == _OLD_TWO_ITEMS
    finally:
        engine_down.dispose()

    # 再適用しても補完が復元される。
    command.upgrade(cfg, "0064_prescription_matrix_footer")
    engine_again = create_app_engine(str(db_path))
    try:
        with engine_again.connect() as conn:
            personal_raw = conn.execute(
                sa.text(
                    "SELECT footer_display FROM care_personal_settings "
                    "WHERE tenant_id = 'corp-1' AND user_id = 'user-1'"
                )
            ).scalar_one()
            assert _as_list(personal_raw) == [
                *_OLD_THREE_ITEMS,
                {"key": "prescription_matrix", "visible": True},
            ]
    finally:
        engine_again.dispose()
