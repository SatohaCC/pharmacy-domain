"""Alembic 0066 -> 0067 マイグレーション（処方監査テーブル作成とフッター補完）のテスト。"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.infrastructure.persistence.database import create_app_engine

_ALEMBIC_INI = Path(__file__).resolve().parents[3] / "alembic.ini"

_OLD_SIX_ITEMS: list[dict[str, object]] = [
    {"key": "inquiry", "visible": True},
    {"key": "timeline", "visible": True},
    {"key": "summary", "visible": False},
    {"key": "prescription_matrix", "visible": True},
    {"key": "medication_usage_history", "visible": True},
    {"key": "lab_result", "visible": True},
]
_OLD_FIVE_ITEMS: list[dict[str, object]] = [
    {"key": "timeline", "visible": True},
    {"key": "summary", "visible": True},
    {"key": "prescription_matrix", "visible": False},
    {"key": "medication_usage_history", "visible": True},
    {"key": "lab_result", "visible": True},
]
_COMPLETE_SEVEN_ITEMS: list[dict[str, object]] = [
    {"key": "timeline", "visible": True},
    {"key": "summary", "visible": True},
    {"key": "inquiry", "visible": True},
    {"key": "prescription_matrix", "visible": True},
    {"key": "medication_usage_history", "visible": True},
    {"key": "lab_result", "visible": True},
    {"key": "prescription_audit", "visible": False},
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


def _latest_revision(
    connection: sa.Connection, tenant_id: str, store_id: str | None
) -> dict[str, object] | None:
    row = connection.execute(
        sa.text(
            "SELECT sequence, version, store_id, checklists, footer_display, recorded_by "
            "FROM care_settings_revisions "
            "WHERE tenant_id = :tenant_id AND store_id IS :store_id "
            "ORDER BY sequence DESC LIMIT 1"
        ).bindparams(
            sa.bindparam("tenant_id", value=tenant_id),
            sa.bindparam("store_id", value=store_id),
        )
    ).one_or_none()
    return dict(row._mapping) if row is not None else None


def test_migration_0066_to_0067_creates_prescription_audits_and_complements_footer_settings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """処方監査・疑義照会テーブルを作成し、既存フッター設定へ処方監査（表示ON）を補完・往復復元する。"""
    db_path = tmp_path / "prescription_audits_footer_migration.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    cfg = Config(str(_ALEMBIC_INI))

    command.upgrade(cfg, "0066_lab_results_and_footer")
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            for corp_id, corp_key in (("corp-1", "ABC123"), ("corp-2", "XYZ789")):
                conn.execute(
                    sa.text(
                        "INSERT INTO corporations "
                        "(id, corporation_key, category, name, representative_name, address, "
                        "status, usage_status, created_at, updated_at) "
                        "VALUES (:corp_id, :corp_key, 'corporation', 'テスト法人', '', '', "
                        "'active', 'active', "
                        "'2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00')"
                    ),
                    {"corp_id": corp_id, "corp_key": corp_key},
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
            for user_id, login_id, corp_id in (
                ("user-1", "tester-1", "corp-1"),
                ("user-2", "tester-2", "corp-1"),
                ("user-3", "tester-3", "corp-2"),
            ):
                conn.execute(
                    sa.text(
                        "INSERT INTO auth_users "
                        "(id, email, login_id, display_name, affiliation_type, tenant_id, status, "
                        "password_hash, created_at, updated_at, "
                        "must_change_password, token_version) "
                        "VALUES (:user_id, NULL, :login_id, 'テスト職員', 'tenant', :corp_id, "
                        "'active', 'hash', "
                        "'2026-01-01T00:00:00+00:00', '2026-01-01T00:00:00+00:00', 0, 0)"
                    ),
                    {"user_id": user_id, "login_id": login_id, "corp_id": corp_id},
                )
            revisions: list[
                tuple[int, str, str, str | None, str, list[dict[str, object]] | None]
            ] = [
                (1, "v-corp1-1", "corp-1", None, "user-1", _OLD_SIX_ITEMS),
                (2, "v-corp2-1", "corp-2", None, "user-3", None),
                (3, "v-store1-1", "corp-1", "store-1", "user-1", _OLD_SIX_ITEMS),
                (4, "v-store1-2", "corp-1", "store-1", "user-1", _OLD_FIVE_ITEMS),
                (5, "v-store2-1", "corp-1", "store-2", "user-1", _COMPLETE_SEVEN_ITEMS),
            ]
            for sequence, version, tenant_id, rev_store_id, recorded_by, footer in revisions:
                conn.execute(
                    sa.text(
                        "INSERT INTO care_settings_revisions "
                        "(sequence, version, tenant_id, store_id, checklists, "
                        "nsips_change_policy, store_masters, footer_display, "
                        "recorded_by, recorded_at) "
                        "VALUES (:sequence, :version, :tenant_id, :store_id, '{}', "
                        "NULL, NULL, :footer_display, :recorded_by, '2026-01-01T00:00:00+00:00')"
                    ),
                    {
                        "sequence": sequence,
                        "version": version,
                        "tenant_id": tenant_id,
                        "store_id": rev_store_id,
                        "recorded_by": recorded_by,
                        "footer_display": None if footer is None else json.dumps(footer),
                    },
                )
            conn.execute(
                sa.text(
                    "INSERT INTO care_personal_settings "
                    "(tenant_id, user_id, history_order, footer_display) "
                    "VALUES ('corp-1', 'user-1', 'newest_first', :footer_display)"
                ),
                {"footer_display": json.dumps(_OLD_SIX_ITEMS)},
            )
            conn.execute(
                sa.text(
                    "INSERT INTO care_personal_settings "
                    "(tenant_id, user_id, history_order, footer_display) "
                    "VALUES ('corp-1', 'user-2', 'newest_first', :footer_display)"
                ),
                {
                    "footer_display": json.dumps(
                        [
                            {"key": "timeline", "visible": False},
                            {"key": "prescription_audit", "visible": True},
                        ]
                    )
                },
            )
    finally:
        engine.dispose()

    command.upgrade(cfg, "0067_prescription_audits_and_footer")

    engine_after = create_app_engine(str(db_path))
    try:
        with engine_after.connect() as conn:
            inspector = sa.inspect(conn)
            assert inspector.has_table("care_prescription_audits")
            assert inspector.has_table("care_prescription_inquiries")
            audit_columns = {
                col["name"] for col in inspector.get_columns("care_prescription_audits")
            }
            assert {
                "id",
                "tenant_id",
                "patient_id",
                "event_id",
                "store_id",
                "audited_at",
                "audited_at_utc",
                "interaction_status",
                "duplication_status",
                "contraindication_status",
                "confirmation_summary",
                "recorded_by",
                "recorded_at",
                "recorded_at_utc",
            } <= audit_columns
            inquiry_columns = {
                col["name"] for col in inspector.get_columns("care_prescription_inquiries")
            }
            assert {
                "id",
                "audit_id",
                "tenant_id",
                "patient_id",
                "store_id",
                "inquired_at",
                "inquired_at_utc",
                "inquiry_content",
                "response_content",
                "prescription_changed",
                "recorded_by",
                "recorded_at",
                "recorded_at_utc",
            } <= inquiry_columns

            # 個人設定: 既存6項目には表示ONで末尾補完、既存 prescription_audit 設定は維持。
            personal_user1 = conn.execute(
                sa.text(
                    "SELECT footer_display FROM care_personal_settings "
                    "WHERE tenant_id = 'corp-1' AND user_id = 'user-1'"
                )
            ).scalar_one()
            assert _as_list(personal_user1) == [
                *_OLD_SIX_ITEMS,
                {"key": "prescription_audit", "visible": True},
            ]
            personal_user2 = conn.execute(
                sa.text(
                    "SELECT footer_display FROM care_personal_settings "
                    "WHERE tenant_id = 'corp-1' AND user_id = 'user-2'"
                )
            ).scalar_one()
            assert _as_list(personal_user2) == [
                {"key": "timeline", "visible": False},
                {"key": "prescription_audit", "visible": True},
            ]

            # 店舗スコープ: 最新改訂の追記複製へ末尾補完され、旧改訂は不変。
            latest_store1 = _latest_revision(conn, "corp-1", "store-1")
            assert latest_store1 is not None
            assert latest_store1["version"] != "v-store1-2"
            assert _as_list(latest_store1["footer_display"]) == [
                *_OLD_FIVE_ITEMS,
                {"key": "prescription_audit", "visible": True},
            ]
            store1_rows = conn.execute(
                sa.text(
                    "SELECT version, footer_display FROM care_settings_revisions "
                    "WHERE tenant_id = 'corp-1' AND store_id = 'store-1' ORDER BY sequence"
                )
            ).all()
            assert [row.version for row in store1_rows] == [
                "v-store1-1",
                "v-store1-2",
                latest_store1["version"],
            ]
            assert _as_list(store1_rows[0].footer_display) == _OLD_SIX_ITEMS
            assert _as_list(store1_rows[1].footer_display) == _OLD_FIVE_ITEMS

            # 法人スコープ（既存6項目あり）: 最新改訂の追記複製へ末尾補完。
            latest_corp1 = _latest_revision(conn, "corp-1", None)
            assert latest_corp1 is not None
            assert latest_corp1["version"] != "v-corp1-1"
            assert _as_list(latest_corp1["footer_display"]) == [
                *_OLD_SIX_ITEMS,
                {"key": "prescription_audit", "visible": True},
            ]

            # 法人スコープ（NULL）と補完済み店舗スコープ（非表示）は新規改訂を作らず不変。
            latest_corp2 = _latest_revision(conn, "corp-2", None)
            assert latest_corp2 is not None
            assert latest_corp2["version"] == "v-corp2-1"
            assert _as_list(latest_corp2["footer_display"]) is None

            latest_store2 = _latest_revision(conn, "corp-1", "store-2")
            assert latest_store2 is not None
            assert latest_store2["version"] == "v-store2-1"
            assert _as_list(latest_store2["footer_display"]) == _COMPLETE_SEVEN_ITEMS
    finally:
        engine_after.dispose()

    command.downgrade(cfg, "0066_lab_results_and_footer")
    engine_down = create_app_engine(str(db_path))
    try:
        with engine_down.connect() as conn:
            inspector_down = sa.inspect(conn)
            assert not inspector_down.has_table("care_prescription_audits")
            assert not inspector_down.has_table("care_prescription_inquiries")
            personal_user1 = conn.execute(
                sa.text(
                    "SELECT footer_display FROM care_personal_settings "
                    "WHERE tenant_id = 'corp-1' AND user_id = 'user-1'"
                )
            ).scalar_one()
            assert _as_list(personal_user1) == _OLD_SIX_ITEMS
            personal_user2 = conn.execute(
                sa.text(
                    "SELECT footer_display FROM care_personal_settings "
                    "WHERE tenant_id = 'corp-1' AND user_id = 'user-2'"
                )
            ).scalar_one()
            assert _as_list(personal_user2) is None
            latest_store1 = _latest_revision(conn, "corp-1", "store-1")
            assert latest_store1 is not None
            assert _as_list(latest_store1["footer_display"]) == _OLD_FIVE_ITEMS
            latest_corp1 = _latest_revision(conn, "corp-1", None)
            assert latest_corp1 is not None
            assert _as_list(latest_corp1["footer_display"]) == _OLD_SIX_ITEMS
    finally:
        engine_down.dispose()

    # 再適用してもテーブルと補完が復元される。
    command.upgrade(cfg, "0067_prescription_audits_and_footer")
    engine_again = create_app_engine(str(db_path))
    try:
        with engine_again.connect() as conn:
            inspector_again = sa.inspect(conn)
            assert inspector_again.has_table("care_prescription_audits")
            assert inspector_again.has_table("care_prescription_inquiries")
            personal_user1 = conn.execute(
                sa.text(
                    "SELECT footer_display FROM care_personal_settings "
                    "WHERE tenant_id = 'corp-1' AND user_id = 'user-1'"
                )
            ).scalar_one()
            assert _as_list(personal_user1) == [
                *_OLD_SIX_ITEMS,
                {"key": "prescription_audit", "visible": True},
            ]
    finally:
        engine_again.dispose()
