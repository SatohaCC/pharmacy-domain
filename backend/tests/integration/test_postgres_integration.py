"""PostgreSQL 向けマイグレーション・制約・検索・認証の統合テスト。"""

import io
import os
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from threading import Event
from typing import cast

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Connection, Engine, event, text
from sqlalchemy.exc import IntegrityError

from app.application.medication_history.ports import PRESCRIPTION_MATRIX_OFFSET_CAP
from app.cli.bootstrap_vendor_admin import main as cli_main
from app.infrastructure.config import Settings
from app.infrastructure.persistence import database
from app.infrastructure.persistence.database import (
    CORPORATION_WRITE_LOCK_KEY,
    create_app_engine,
)
from app.infrastructure.persistence.medication_history_repository import (
    SqlAlchemyMedicationHistoryRepository,
)
from app.infrastructure.persistence.unit_of_work import SqlAlchemyCorporationUnitOfWork
from app.main import APP_ENGINE_RESOURCE_NAME, create_app
from tests.infrastructure.persistence import (
    test_prescription_matrix_window_repository as matrix_window_seed,
)

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def _reset_postgres_schema(postgres_url: str) -> None:
    engine = create_app_engine(postgres_url)
    try:
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
            connection.execute(text("CREATE SCHEMA public"))
    finally:
        engine.dispose()


def _read_corporation_during_update(
    client: TestClient, engine: Engine, target: str, corporation_path: str
) -> Response:
    updated = False

    def update_after_current_row(
        _connection: Connection, _cursor: object, statement: str, *_args: object
    ) -> None:
        nonlocal updated
        if updated or not statement.startswith("SELECT corporations."):
            return
        updated = True
        response = client.patch(corporation_path, json={"name": "変更後"})
        assert response.status_code == 200

    event.listen(engine, "after_cursor_execute", update_after_current_row)
    try:
        response = client.get(target)
    finally:
        event.remove(engine, "after_cursor_execute", update_after_current_row)
    assert updated
    return cast(Response, response)


@pytest.mark.xdist_group("postgres")
def test_postgres_migrations_and_api_end_to_end(monkeypatch: pytest.MonkeyPatch) -> None:
    """TEST_POSTGRES_URL が指定されている環境で PostgreSQL の移行と API 一連を検証する。"""
    postgres_url = os.environ.get("TEST_POSTGRES_URL", "").strip()
    if not postgres_url:
        pytest.skip("TEST_POSTGRES_URL が未設定のため PostgreSQL 統合テストをスキップします")

    _reset_postgres_schema(postgres_url)
    monkeypatch.setenv("DATABASE_URL", postgres_url)
    alembic_cfg = Config(str(_ALEMBIC_INI))

    try:
        # 1. 0002 -> legacy 法人挿入 -> 0003 (Asia/Tokyo 日付変換) -> 0005 移行を検証する。
        command.upgrade(alembic_cfg, "0002_corporate_relations")
        engine = create_app_engine(postgres_url)
        try:
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO corporations "
                        "(id, category, name, corporate_number, address, status, "
                        "created_at, updated_at) "
                        "VALUES ('legacy-pg', 'corporation', '移行前薬局', NULL, '東京都', "
                        "'active', '2025-01-01T00:00:00+00:00', '2025-05-01T16:00:00+00:00')"
                    )
                )
        finally:
            engine.dispose()

        command.upgrade(alembic_cfg, "0004_vendor_auth")
        engine = create_app_engine(postgres_url)
        try:
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO vendor_users "
                        "(id, email, display_name, role, status, password_hash, "
                        "created_by, created_at, updated_at) "
                        "VALUES ('legacy-admin', 'legacy@vendor.example.com', '旧管理者', "
                        "'admin', 'active', 'scrypt$dummy', NULL, "
                        "'2025-05-01T00:00:00+00:00', '2025-05-01T00:00:00+00:00')"
                    )
                )
        finally:
            engine.dispose()

        command.upgrade(alembic_cfg, "0024_tenant_login_id")
        permission_revision = "0025_tenant_permissions_and_job_titles"
        command.upgrade(alembic_cfg, permission_revision)

        engine = create_app_engine(postgres_url)
        try:
            with engine.connect() as connection:
                recorded_revision = connection.execute(
                    text("SELECT version_num FROM alembic_version")
                ).scalar_one()
                assert recorded_revision == permission_revision
        finally:
            engine.dispose()

        command.upgrade(alembic_cfg, "head")
        command.upgrade(alembic_cfg, "head")

        engine = create_app_engine(postgres_url)
        try:
            with engine.connect() as connection:
                valid_from = connection.execute(
                    text(
                        "SELECT valid_from FROM corporation_history "
                        "WHERE corporation_id = 'legacy-pg'"
                    )
                ).scalar_one()
                assert valid_from == date(2025, 5, 2)

                migrated_role = connection.execute(
                    text("SELECT role FROM auth_role_assignments WHERE user_id = 'legacy-admin'")
                ).scalar_one()
                assert migrated_role == "vendor_admin"
        finally:
            engine.dispose()

        # 2. クリーンな DB に対して CLI 初期管理者発行と API フローを検証する。
        _reset_postgres_schema(postgres_url)
        command.upgrade(alembic_cfg, "head")

        monkeypatch.setattr("sys.stdin", io.StringIO("VendorAdmin123!\n"))
        assert (
            cli_main(
                [
                    "--email",
                    "admin@vendor.example.com",
                    "--name",
                    "初期システム管理者",
                    "--password-stdin",
                ]
            )
            == 0
        )

        app = create_app(Settings(database_url=postgres_url))
        with TestClient(app) as client:
            login_res = client.post(
                "/api/auth/login",
                json={"email": "admin@vendor.example.com", "password": "VendorAdmin123!"},
            )
            assert login_res.status_code == 200
            assert login_res.json()["user"]["roles"] == ["vendor_admin"]

            me_res = client.get("/api/auth/me")
            assert me_res.status_code == 200

            # 部分一意インデックスにより、個人開設者（corporate_number=None）は複数登録できる。
            ind1 = client.post(
                "/api/corporations",
                headers={"X-Requested-With": "XMLHttpRequest"},
                json={
                    "category": "individual",
                    "name": "個人薬局A",
                    "representative_name": "個人A",
                },
            )
            ind2 = client.post(
                "/api/corporations",
                headers={"X-Requested-With": "XMLHttpRequest"},
                json={
                    "category": "individual",
                    "name": "個人薬局B",
                    "representative_name": "個人B",
                },
            )
            assert ind1.status_code == 201
            assert ind2.status_code == 201

            corp_res = client.post(
                "/api/corporations",
                headers={"X-Requested-With": "XMLHttpRequest"},
                json={
                    "category": "corporation",
                    "name": "株式会社Sakura薬局",
                    "representative_name": "Sakura代表",
                    "corporate_number": "1234567890123",
                    "address": "東京都新宿区1-2-3",
                },
            )
            assert corp_res.status_code == 201
            corp_id = corp_res.json()["id"]

            # 店舗の JSON 改訂を永続化し、PostgreSQL の時点照会から復元する。
            write_headers = {"X-Requested-With": "XMLHttpRequest"}
            brand = client.post(
                f"/api/corporations/{corp_id}/store-brands",
                json={"name": "ひかり薬局"},
                headers=write_headers,
            )
            assert brand.status_code == 201, brand.text
            store_res = client.post(
                "/api/stores",
                headers=write_headers,
                json={
                    "brand_id": brand.json()["id"],
                    "name": "Sakura薬局本店",
                    "corporation_id": corp_id,
                    "business_status": "open",
                },
            )
            assert store_res.status_code == 201, store_res.text
            store_path = f"/api/stores/{store_res.json()['id']}"
            operating_day = store_res.json()["valid_from"]
            rotation = [{"on": operating_day, "intervals": [{"start": "09:00", "end": "12:00"}]}]
            initial_schedule = client.post(
                f"{store_path}/operations/schedule",
                headers=write_headers,
                json={"valid_from": operating_day, "data": {"weekly": [], "rotations": rotation}},
            )
            assert initial_schedule.status_code == 201, initial_schedule.text
            corrected_schedule = client.post(
                f"{store_path}/operations/schedule",
                headers=write_headers,
                json={"valid_from": operating_day, "data": {"weekly": []}},
            )
            assert corrected_schedule.status_code == 201, corrected_schedule.text

            at = f"{operating_day}T09:00:00+09:00"
            current_result = client.get(f"{store_path}/opening-hours/status", params={"at": at})
            historical_result = client.get(
                f"{store_path}/opening-hours/status",
                params={"at": at, "recorded_as_of": initial_schedule.json()["recorded_at"]},
            )
            assert current_result.status_code == historical_result.status_code == 200
            assert current_result.json()["status"] == "outside_hours"
            assert historical_result.json()["status"] == "holiday_rotation"

            dup_corp = client.post(
                "/api/corporations",
                headers={"X-Requested-With": "XMLHttpRequest"},
                json={
                    "category": "corporation",
                    "name": "重複テスト薬局",
                    "representative_name": "重複代表",
                    "corporate_number": "1234567890123",
                },
            )
            assert dup_corp.status_code == 409
            assert dup_corp.json()["code"] == "DUPLICATE_CORPORATE_NUMBER"

            # 大文字小文字を区別しない PostgreSQL ILIKE 検索。
            search_res = client.get("/api/corporations", params={"q": "sakura"})
            assert search_res.status_code == 200
            assert search_res.json()["total"] == 1
            assert search_res.json()["items"][0]["id"] == corp_id

            patch_res = client.patch(
                f"/api/corporations/{corp_id}",
                headers={"X-Requested-With": "XMLHttpRequest"},
                json={"address": "東京都渋谷区4-5-6"},
            )
            assert patch_res.status_code == 200
            assert patch_res.json()["address"] == "東京都渋谷区4-5-6"

            relation_res = client.post(
                "/api/corporate-relations",
                headers={"X-Requested-With": "XMLHttpRequest"},
                json={
                    "source_corporation_id": corp_id,
                    "target_corporation_id": ind1.json()["id"],
                    "relation_type": "parent_child",
                    "valid_from": "2026-01-01",
                    "evidence": "登記確認",
                },
            )
            assert relation_res.status_code == 201

            member_res = client.post(
                "/api/vendor/users",
                headers={"X-Requested-With": "XMLHttpRequest"},
                json={
                    "email": "member@vendor.example.com",
                    "display_name": "運用社員",
                    "roles": ["vendor_member"],
                    "password": "VendorMember123!",
                },
            )
            assert member_res.status_code == 201

            dup_member = client.post(
                "/api/vendor/users",
                headers={"X-Requested-With": "XMLHttpRequest"},
                json={
                    "email": "MEMBER@vendor.example.com",
                    "display_name": "重複社員",
                    "roles": ["vendor_member"],
                    "password": "VendorMember123!",
                },
            )
            assert dup_member.status_code == 409
            assert dup_member.json()["code"] == "DUPLICATE_VENDOR_EMAIL"

            refresh_res = client.post(
                "/api/auth/refresh",
                headers={"X-Requested-With": "XMLHttpRequest"},
            )
            assert refresh_res.status_code == 200

            logout_res = client.post(
                "/api/auth/logout",
                headers={"X-Requested-With": "XMLHttpRequest"},
            )
            assert logout_res.status_code == 204
    finally:
        _reset_postgres_schema(postgres_url)


def _overlap_postgres_corporation_writes(
    engine: database.Engine,
    first_request: Callable[[], Response],
    second_request: Callable[[], Response],
    monkeypatch: pytest.MonkeyPatch,
) -> tuple[Response, Response]:
    first_write_pending = Event()
    second_write_attempted = Event()
    commit = SqlAlchemyCorporationUnitOfWork.commit

    def commit_after_second_request(uow: SqlAlchemyCorporationUnitOfWork) -> None:
        if not first_write_pending.is_set():
            first_write_pending.set()
            assert second_write_attempted.wait(timeout=5)
        commit(uow)

    def observe_write_attempt(
        _connection: Connection, _cursor: object, statement: str, *_event_args: object
    ) -> None:
        if first_write_pending.is_set() and "pg_advisory_xact_lock" in statement:
            second_write_attempted.set()

    monkeypatch.setattr(SqlAlchemyCorporationUnitOfWork, "commit", commit_after_second_request)
    event.listen(engine, "before_cursor_execute", observe_write_attempt)
    try:
        with ThreadPoolExecutor(max_workers=2) as workers:
            first = workers.submit(first_request)
            assert first_write_pending.wait(timeout=5)
            second = workers.submit(second_request)
            return first.result(timeout=10), second.result(timeout=10)
    finally:
        event.remove(engine, "before_cursor_execute", observe_write_attempt)


@pytest.mark.xdist_group("postgres")
def test_postgres_concurrent_writes_preserve_serialization_and_report_lock_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """PostgreSQL でも同時書き込みの検証・永続化直列化とロック競合 409 応答を維持する。"""
    postgres_url = os.environ.get("TEST_POSTGRES_URL", "").strip()
    if not postgres_url:
        pytest.skip("TEST_POSTGRES_URL が未設定のため PostgreSQL 統合テストをスキップします")

    _reset_postgres_schema(postgres_url)
    monkeypatch.setenv("DATABASE_URL", postgres_url)
    command.upgrade(Config(str(_ALEMBIC_INI)), "head")

    monkeypatch.setattr("sys.stdin", io.StringIO("VendorAdmin123!\n"))
    assert (
        cli_main(
            [
                "--email",
                "admin@vendor.example.com",
                "--name",
                "初期システム管理者",
                "--password-stdin",
            ]
        )
        == 0
    )

    app = create_app(Settings(database_url=postgres_url))
    try:
        with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
            login_res = client.post(
                "/api/auth/login",
                json={"email": "admin@vendor.example.com", "password": "VendorAdmin123!"},
            )
            assert login_res.status_code == 200
            engine = app.state.resources.require(APP_ENGINE_RESOURCE_NAME, database.Engine)

            # 現在行と履歴の取得間に更新が確定しても、各参照経路は更新前の版を返す。
            for view in ("detail", "history", "list"):
                name = f"更新前 {view}"
                registered = client.post(
                    "/api/corporations",
                    json={
                        "category": "corporation",
                        "name": name,
                        "representative_name": "代表",
                        "valid_from": "2020-01-01",
                    },
                )
                assert registered.status_code == 201
                path = f"/api/corporations/{registered.json()['id']}"
                target = {
                    "detail": path,
                    "history": f"{path}/history",
                    "list": f"/api/corporations?q={view}",
                }[view]

                response = _read_corporation_during_update(client, engine, target, path)

                assert response.status_code == 200
                result = response.json()
                if view == "detail":
                    assert result["name"] == name
                    assert result["valid_from"] == "2020-01-01"
                elif view == "history":
                    assert [item["corporation"]["name"] for item in result] == [name]
                else:
                    assert [item["name"] for item in result["items"]] == [name]
                    assert result["items"][0]["valid_from"] == "2020-01-01"
                latest = client.get(path).json()
                assert latest["name"] == "変更後"
                assert latest["valid_from"] > "2020-01-01"

            # 1. 解散と同時実行された基本情報 PATCH は解散後の状態を見て 400 で拒否される。
            created = client.post(
                "/api/corporations",
                json={"category": "corporation", "name": "法人", "representative_name": "法人代表"},
            )
            assert created.status_code == 201
            corp_id = created.json()["id"]
            corp_path = f"/api/corporations/{corp_id}"

            dissolved, renamed = _overlap_postgres_corporation_writes(
                engine,
                lambda: client.patch(f"{corp_path}/status", json={"status": "dissolved"}),
                lambda: client.patch(corp_path, json={"name": "変更後"}),
                monkeypatch,
            )
            assert dissolved.status_code == 200
            assert renamed.status_code == 400
            assert renamed.json()["code"] == "INVALID_UPDATE"
            saved = client.get(corp_path).json()
            assert saved["status"] == "dissolved"
            assert saved["name"] == "法人"
            history = client.get(f"{corp_path}/history").json()
            assert [record["kind"] for record in history] == ["registration", "dissolution"]

            # 2. 同一子法人への異なる親法人の同時親子登録は 201 + 409 に直列化される。
            parent_a = client.post(
                "/api/corporations",
                json={
                    "category": "corporation",
                    "name": "親法人A",
                    "representative_name": "親A代表",
                },
            ).json()["id"]
            parent_b = client.post(
                "/api/corporations",
                json={
                    "category": "corporation",
                    "name": "親法人B",
                    "representative_name": "親B代表",
                },
            ).json()["id"]
            child = client.post(
                "/api/corporations",
                json={"category": "corporation", "name": "子法人", "representative_name": "子代表"},
            ).json()["id"]

            rel1, rel2 = _overlap_postgres_corporation_writes(
                engine,
                lambda: client.post(
                    "/api/corporate-relations",
                    json={
                        "source_corporation_id": parent_a,
                        "target_corporation_id": child,
                        "relation_type": "parent_child",
                        "valid_from": "2026-01-01",
                        "evidence": "契約書A",
                    },
                ),
                lambda: client.post(
                    "/api/corporate-relations",
                    json={
                        "source_corporation_id": parent_b,
                        "target_corporation_id": child,
                        "relation_type": "parent_child",
                        "valid_from": "2026-01-01",
                        "evidence": "契約書B",
                    },
                ),
                monkeypatch,
            )
            assert rel1.status_code == 201
            assert rel2.status_code == 409

            # 3. 書き込みロック待機タイムアウト時は 409 CORPORATION_CONFLICT を返す。
            monkeypatch.setattr(database, "_POSTGRES_WRITE_LOCK_TIMEOUT_MS", 50)
            with engine.begin() as lock_holder:
                lock_holder.execute(
                    text("SELECT pg_advisory_xact_lock(:lock_key)"),
                    {"lock_key": CORPORATION_WRITE_LOCK_KEY},
                )
                conflict_res = client.patch(
                    f"/api/corporations/{parent_a}/status",
                    json={"status": "dissolved"},
                )
            assert conflict_res.status_code == 409
            assert conflict_res.json()["code"] == "CORPORATION_CONFLICT"

            # 4. PostgreSQL スキーマと metadata の構造差分がなく、usage_status CHECK 制約が効く。
            with engine.connect() as connection:
                diffs = compare_metadata(MigrationContext.configure(connection), database.metadata)
                structural = [
                    diff
                    for diff in diffs
                    if diff[0]
                    in {
                        "add_table",
                        "remove_table",
                        "add_column",
                        "remove_column",
                        "modify_nullable",
                        "modify_type",
                        "add_fk",
                        "remove_fk",
                    }
                ]
                assert structural == []

                constraints = {
                    row[0]
                    for row in connection.execute(
                        text(
                            "SELECT conname FROM pg_constraint "
                            "WHERE conname IN ("
                            "'ck_corporations_usage_status', "
                            "'ck_corporation_history_usage_status'"
                            ")"
                        )
                    )
                }
                assert constraints == {
                    "ck_corporations_usage_status",
                    "ck_corporation_history_usage_status",
                }

            with pytest.raises(IntegrityError), engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO corporations "
                        "(id, corporation_key, category, name, address, status, usage_status, "
                        "created_at, updated_at) "
                        "VALUES ('invalid-usage', 'INVLD1', 'corporation', '不正法人', '', "
                        "'active', 'invalid', '2026-01-01T00:00:00+00:00', "
                        "'2026-01-01T00:00:00+00:00')"
                    )
                )

        # 5. 0008 -> 0007 -> head の可逆性を検証する。
        alembic_cfg = Config(str(_ALEMBIC_INI))
        command.downgrade(alembic_cfg, "0007_corporate_usage_status")
        command.upgrade(alembic_cfg, "head")
    finally:
        _reset_postgres_schema(postgres_url)


@pytest.mark.xdist_group("postgres")
def test_postgres_prescription_matrix_window_int32_boundary_offsets() -> None:
    """int32 上限を超える offset でも PostgreSQL が溢れず最古窓を返す。"""
    postgres_url = os.environ.get("TEST_POSTGRES_URL", "").strip()
    if not postgres_url:
        pytest.skip("TEST_POSTGRES_URL が未設定のため PostgreSQL 統合テストをスキップします")

    # Arrange: 使い捨てスキーマに窓テストと同じ10件を投入する。
    _reset_postgres_schema(postgres_url)
    engine = create_app_engine(postgres_url)
    try:
        database.metadata.create_all(engine)
        with engine.begin() as connection:
            matrix_window_seed._seed_events(connection)
            repository = SqlAlchemyMedicationHistoryRepository(connection)

            for requested_offset in (2_147_483_648, PRESCRIPTION_MATRIX_OFFSET_CAP):
                # Act: int32 上限ちょうどを超える offset と共有上限で取得する。
                indexed_events, total_count = repository.list_prescription_matrix_window(
                    matrix_window_seed._TENANT,
                    matrix_window_seed._PATIENT,
                    (matrix_window_seed._STORE,),
                    actual_until=matrix_window_seed._ACTUAL_UNTIL,
                    requested_offset=requested_offset,
                )

                # Assert: 溢れず、最新2件＋最古2件の最古窓が返る。
                assert total_count == matrix_window_seed._TOTAL
                assert [index for index, _event in indexed_events] == [
                    0,
                    1,
                    matrix_window_seed._TOTAL - 2,
                    matrix_window_seed._TOTAL - 1,
                ]
    finally:
        engine.dispose()
