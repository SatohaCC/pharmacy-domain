"""店舗 API の CRUD・状態遷移・バイテンポラル履歴・所属法人切替・認可/CSRF 統合テスト。"""

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import Engine, event, text

from app.application.auth.contracts import AuthPrincipal
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import create_app_engine
from app.main import create_app
from app.presentation.dependencies import get_current_auth_principal

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def _vendor_principal() -> AuthPrincipal:
    return AuthPrincipal(
        user_id="vendor-admin-1",
        email="admin@vendor.example.com",
        display_name="システム管理者",
        scope_type="vendor",
        tenant_id=None,
        roles=("vendor_admin",),
    )


def _tenant_principal() -> AuthPrincipal:
    return AuthPrincipal(
        user_id="tenant-user-1",
        email="user@tenant.example.com",
        display_name="薬局ユーザー",
        scope_type="tenant",
        tenant_id="corp-1",
        roles=("tenant_admin",),
    )


def test_stores_api_lifecycle_bitemporal_and_corporation_transfer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "stores.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    alembic_cfg = Config(str(_ALEMBIC_INI))
    command.upgrade(alembic_cfg, "head")
    # 0011/0012 マイグレーションの downgrade -> upgrade 往復互換を確認する。
    command.downgrade(alembic_cfg, "0010_corp_representative_name")
    command.upgrade(alembic_cfg, "head")

    app = create_app(Settings(database_path=str(db_path)))
    app.dependency_overrides[get_current_auth_principal] = _vendor_principal

    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        corp_a = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "テスト薬局株式会社A",
                "representative_name": "代表A",
                "corporate_number": "1111111111111",
                "address": "東京都千代田区1-1",
                "valid_from": "2026-01-01",
            },
        )
        assert corp_a.status_code == 201
        corp_a_id = corp_a.json()["id"]

        corp_b = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "テスト薬局株式会社B",
                "representative_name": "代表B",
                "corporate_number": "2222222222222",
                "address": "東京都中央区2-2",
                "valid_from": "2026-01-01",
            },
        )
        assert corp_b.status_code == 201
        corp_b_id = corp_b.json()["id"]

        created = client.post(
            "/api/stores",
            json={
                "name": "  さくら薬局 本店  ",
                "corporation_id": corp_a_id,
                "business_status": "preparing",
                "system_input_status": "enabled",
                "effective_from": "2026-02-01",
                "evidence": "新規開設登録",
            },
        )
        assert created.status_code == 201
        store_id = created.json()["id"]
        assert created.json()["corporation_id"] == corp_a_id
        assert created.json()["name"] == "さくら薬局 本店"

        opened = client.patch(
            f"/api/stores/{store_id}/business-status",
            json={
                "business_status": "open",
                "effective_date": "2026-03-01",
                "evidence": "開局",
            },
        )
        assert opened.status_code == 200
        assert opened.json()["business_status"] == "open"

        invalid_name = client.patch(
            f"/api/stores/{store_id}/name",
            json={"name": "薬局\n本店"},
        )
        assert invalid_name.status_code == 422

        renamed = client.patch(
            f"/api/stores/{store_id}/name",
            json={
                "name": "  さくら薬局 東京本店  ",
                "effective_date": "2026-04-01",
                "evidence": "名称変更",
            },
        )
        assert renamed.status_code == 200
        assert renamed.json()["name"] == "さくら薬局 東京本店"

        read_only = client.patch(
            f"/api/stores/{store_id}/system-input-status",
            json={
                "system_input_status": "read_only",
                "effective_date": "2026-04-05",
                "evidence": "棚卸ロック",
            },
        )
        assert read_only.status_code == 200
        assert read_only.json()["business_status"] == "open"
        assert read_only.json()["system_input_status"] == "read_only"

        transferred = client.patch(
            f"/api/stores/{store_id}/corporation",
            json={
                "corporation_id": corp_b_id,
                "effective_date": "2026-05-01",
                "evidence": "事業譲渡契約",
            },
        )
        assert transferred.status_code == 200
        assert transferred.json()["corporation_id"] == corp_b_id

        as_of_march = client.get(f"/api/stores/{store_id}", params={"as_of": "2026-03-15"})
        assert as_of_march.status_code == 200
        assert as_of_march.json()["name"] == "さくら薬局 本店"
        assert as_of_march.json()["business_status"] == "open"
        assert as_of_march.json()["corporation_id"] == corp_a_id

        as_of_may = client.get(f"/api/stores/{store_id}", params={"as_of": "2026-05-15"})
        assert as_of_may.status_code == 200
        assert as_of_may.json()["corporation_id"] == corp_b_id

        history = client.get(f"/api/stores/{store_id}/history")
        assert history.status_code == 200
        assert len(history.json()) == 5

        corps_before = client.get(
            f"/api/stores/{store_id}/corporations", params={"as_of": "2026-04-30"}
        )
        assert corps_before.status_code == 200
        assert [c["corporation_id"] for c in corps_before.json()] == [corp_a_id]

        selected_history_columns: list[str] = []

        def record_event_selects(
            _conn: object,
            _cursor: object,
            statement: str,
            _parameters: object,
            _context: object,
            _executemany: bool,
        ) -> None:
            if "store_events.kind" in statement:
                selected_history_columns.append(statement)

        event.listen(Engine, "before_cursor_execute", record_event_selects)
        try:
            current = client.get(f"/api/stores/{store_id}")
            listed = client.get("/api/stores", params={"corporation_id": corp_b_id, "q": "東京"})
        finally:
            event.remove(Engine, "before_cursor_execute", record_event_selects)

        assert current.status_code == 200
        assert current.json()["valid_from"] == "2026-05-01"
        assert current.json()["valid_to"] is None
        assert listed.status_code == 200
        assert listed.json()["total"] == 1
        assert listed.json()["items"][0]["id"] == store_id
        assert listed.json()["items"][0]["valid_from"] == "2026-05-01"
        assert selected_history_columns == []

        returned_to_a = client.patch(
            f"/api/stores/{store_id}/corporation",
            json={"corporation_id": corp_a_id, "effective_date": "2026-06-01"},
        )
        periods_after_return = client.get(f"/api/stores/{store_id}/corporations")

        assert returned_to_a.status_code == 200
        assert returned_to_a.json()["corporation_id"] == corp_a_id
        assert periods_after_return.status_code == 200
        assert [
            (period["corporation_id"], period["valid_to"]) for period in periods_after_return.json()
        ] == [(corp_a_id, "2026-05-01"), (corp_b_id, "2026-06-01"), (corp_a_id, None)]


def test_stores_api_requires_vendor_auth_and_csrf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "auth.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    command.upgrade(Config(str(_ALEMBIC_INI)), "head")
    app = create_app(Settings(database_path=str(db_path)))

    with TestClient(app) as client:
        unauth = client.get("/api/stores")
        assert unauth.status_code == 401

    app.dependency_overrides[get_current_auth_principal] = _tenant_principal
    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        forbidden = client.get("/api/stores")
        assert forbidden.status_code == 403

    app.dependency_overrides[get_current_auth_principal] = _vendor_principal
    with TestClient(app) as client:
        no_csrf = client.post(
            "/api/stores",
            json={"name": "テスト", "corporation_id": "corp-1"},
        )
        assert no_csrf.status_code == 403


def test_stores_api_bitemporal_backdated_rename_and_corporation_cutoff(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "bitemporal.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    command.upgrade(Config(str(_ALEMBIC_INI)), "head")
    app = create_app(Settings(database_path=str(db_path)))
    app.dependency_overrides[get_current_auth_principal] = _vendor_principal

    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        corp_a = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "薬局A",
                "representative_name": "代表A",
                "corporate_number": "3333333333333",
                "valid_from": "2026-01-01",
            },
        ).json()["id"]
        corp_b = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "薬局B",
                "representative_name": "代表B",
                "corporate_number": "4444444444444",
                "valid_from": "2026-01-01",
            },
        ).json()["id"]

        created = client.post(
            "/api/stores",
            json={
                "name": "初期店舗",
                "corporation_id": corp_a,
                "business_status": "preparing",
                "effective_from": "2026-01-01",
            },
        )
        assert created.status_code == 201
        store_id = created.json()["id"]

        initial_corps = client.get(f"/api/stores/{store_id}/corporations").json()
        initial_recorded_at = datetime.fromisoformat(initial_corps[0]["recorded_at"])

        assert (
            client.patch(
                f"/api/stores/{store_id}/business-status",
                json={"business_status": "open", "effective_date": "2026-03-01"},
            ).status_code
            == 200
        )
        assert (
            client.patch(
                f"/api/stores/{store_id}/name",
                json={"name": "二月改称店舗", "effective_date": "2026-02-01"},
            ).status_code
            == 200
        )

        # 2/15 時点では二月改称名かつ preparing のままであること。
        feb_15 = client.get(f"/api/stores/{store_id}", params={"as_of": "2026-02-15"})
        assert feb_15.status_code == 200
        assert feb_15.json()["name"] == "二月改称店舗"
        assert feb_15.json()["business_status"] == "preparing"

        # 3/1 譲渡を実行し、譲渡記録前の recorded_as_of では旧法人 A が返ること。
        transfer = client.patch(
            f"/api/stores/{store_id}/corporation",
            json={"corporation_id": corp_b, "effective_date": "2026-03-01"},
        )
        assert transfer.status_code == 200
        transfer_recorded_at = datetime.fromisoformat(transfer.json()["updated_at"])
        cutoff_before_transfer = (
            initial_recorded_at + (transfer_recorded_at - initial_recorded_at) / 2
        )
        if cutoff_before_transfer >= transfer_recorded_at:
            cutoff_before_transfer = transfer_recorded_at - timedelta(microseconds=1)

        before_cutoff_store = client.get(
            f"/api/stores/{store_id}",
            params={
                "as_of": "2026-03-15",
                "recorded_as_of": cutoff_before_transfer.isoformat(),
            },
        )
        assert before_cutoff_store.status_code == 200
        assert before_cutoff_store.json()["corporation_id"] == corp_a

        before_cutoff_corps = client.get(
            f"/api/stores/{store_id}/corporations",
            params={
                "as_of": "2026-03-15",
                "recorded_as_of": cutoff_before_transfer.isoformat(),
            },
        )
        assert before_cutoff_corps.status_code == 200
        assert [c["corporation_id"] for c in before_cutoff_corps.json()] == [corp_a]
        assert before_cutoff_corps.json()[0]["valid_to"] is None

        after_transfer_store = client.get(
            f"/api/stores/{store_id}",
            params={"as_of": "2026-03-15"},
        )
        assert after_transfer_store.status_code == 200
        assert after_transfer_store.json()["corporation_id"] == corp_b

        for path in (f"/api/stores/{store_id}", f"/api/stores/{store_id}/corporations"):
            response = client.get(
                path,
                params={"as_of": "2026-03-15", "recorded_as_of": "0001-01-01T00:00:00+01:00"},
            )
            assert response.status_code == 422
            assert response.json()["details"] == {"field": "recorded_as_of"}


@pytest.mark.parametrize("schema", ["initial", "intermediate", "current"])
def test_migration_0012_preserves_corporation_transfers_across_upgrade_and_downgrade(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, schema: str
) -> None:
    db_path = tmp_path / "migrate_0012.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    alembic_cfg = Config(str(_ALEMBIC_INI))
    command.upgrade(alembic_cfg, "0011_create_stores")

    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as conn:
            for cid, cname in (("corp-a", "法人A"), ("corp-b", "法人B"), ("corp-c", "法人C")):
                conn.execute(
                    text(
                        "INSERT INTO corporations "
                        "(id, category, name, representative_name, corporate_number, address, "
                        "status, usage_status, created_at, updated_at) "
                        "VALUES (:id, 'corporation', :name, '代表', NULL, '東京都', "
                        "'active', 'active', '2026-01-01T00:00:00+00:00', "
                        "'2026-01-01T00:00:00+00:00')"
                    ),
                    {"id": cid, "name": cname},
                )
            conn.execute(
                text(
                    "INSERT INTO stores "
                    "(id, name, business_status, system_input_status, created_at, updated_at) "
                    "VALUES ('store-1', '旧店舗名', 'open', 'enabled', "
                    "'2026-01-01T00:00:00+00:00', '2026-03-01T00:00:00+00:00')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO store_events "
                    "(store_id, kind, effective_date, name, business_status, system_input_status, "
                    "evidence, recorded_at, recorded_by) VALUES "
                    "('store-1', 'registration', '2026-01-01', '初期店舗名', 'open', 'enabled', "
                    "'新規開設', '2026-01-01T00:00:00+00:00', 'vendor-0'), "
                    "('store-1', 'name_change', '2026-02-01', '旧店舗名', NULL, NULL, "
                    "'改称', '2026-02-01T00:00:00+00:00', 'vendor-0')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO store_operator_assignments "
                    "(id, store_id, operator_corporation_id) VALUES "
                    "('assign-a', 'store-1', 'corp-a'), "
                    "('assign-b', 'store-1', 'corp-b'), "
                    "('assign-c', 'store-1', 'corp-c')"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO store_operator_assignment_revisions "
                    "(assignment_id, recorded_at, valid_from, valid_to, evidence, recorded_by) "
                    "VALUES "
                    "('assign-a', '2026-01-01T00:00:00+00:00', '2026-01-01', NULL, "
                    "'初期開設', 'vendor-0'), "
                    "('assign-a', '2026-03-01T00:00:00+00:00', '2026-01-01', '2026-03-01', "
                    "'事業譲渡', 'vendor-1'), "
                    "('assign-b', '2026-03-01T00:00:00+00:00', '2026-03-01', NULL, "
                    "'事業譲渡', 'vendor-1'), "
                    "('assign-b', '2026-05-01T00:00:00+00:00', '2026-03-01', '2026-05-01', "
                    "'事業譲渡', 'vendor-2'), "
                    "('assign-c', '2026-05-01T00:00:00+00:00', '2026-05-01', NULL, "
                    "NULL, 'vendor-2')"
                )
            )
            if schema != "current":
                conn.exec_driver_sql(
                    "CREATE TABLE store_history AS "
                    "SELECT sequence, store_id, effective_date AS valid_from, null AS valid_to, "
                    "name, COALESCE(business_status, 'open') AS business_status, "
                    "COALESCE(system_input_status, 'enabled') AS system_input_status, "
                    "recorded_at, kind, evidence, recorded_by FROM store_events"
                )
                conn.exec_driver_sql("DROP TABLE store_events")
            if schema == "initial":
                conn.exec_driver_sql(
                    "UPDATE store_history SET valid_from = '2025-12-31' WHERE kind = 'name_change'"
                )
                conn.exec_driver_sql(
                    "INSERT INTO store_history "
                    "(sequence, store_id, kind, valid_from, name, business_status, "
                    "system_input_status, recorded_at) VALUES "
                    "(3, 'store-1', 'status_change', '2026-02-15', '旧店舗名', 'suspended', "
                    "'enabled', '2026-02-16T00:00:00+00:00'), "
                    "(4, 'store-1', 'status_change', '2026-02-10', '旧店舗名', 'open', "
                    "'enabled', '2026-02-17T00:00:00+00:00')"
                )
                conn.exec_driver_sql(
                    "CREATE TABLE legacy_assignments AS "
                    "SELECT a.id, a.store_id, a.operator_corporation_id, "
                    "r.valid_from, r.valid_to, r.evidence, r.recorded_at, r.recorded_by "
                    "FROM store_operator_assignments a JOIN store_operator_assignment_revisions r "
                    "ON r.assignment_id = a.id WHERE r.recorded_at = "
                    "(SELECT MAX(recorded_at) FROM store_operator_assignment_revisions "
                    "WHERE assignment_id = a.id)"
                )
                conn.exec_driver_sql("DROP TABLE store_operator_assignment_revisions")
                conn.exec_driver_sql("DROP TABLE store_operator_assignments")
                conn.exec_driver_sql(
                    "ALTER TABLE legacy_assignments RENAME TO store_operator_assignments"
                )
                conn.exec_driver_sql(
                    "UPDATE store_operator_assignments SET evidence = '新規開設' "
                    "WHERE id = 'assign-a'"
                )
                conn.exec_driver_sql(
                    "UPDATE store_operator_assignments SET evidence = NULL WHERE id = 'assign-b'"
                )
    finally:
        engine.dispose()

    command.upgrade(alembic_cfg, "head")

    app = create_app(Settings(database_path=str(db_path)))
    app.dependency_overrides[get_current_auth_principal] = _vendor_principal
    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        current = client.get("/api/stores/store-1")
        assert current.status_code == 200
        assert current.json()["corporation_id"] == "corp-c"

        feb = client.get("/api/stores/store-1", params={"as_of": "2026-02-01"})
        assert feb.status_code == 200
        assert feb.json()["corporation_id"] == "corp-a"

        apr = client.get("/api/stores/store-1", params={"as_of": "2026-04-01"})
        assert apr.status_code == 200
        assert apr.json()["corporation_id"] == "corp-b"
        assert apr.json()["name"] == "旧店舗名"

        before_transfer = client.get(
            "/api/stores/store-1",
            params={"as_of": "2026-04-01", "recorded_as_of": "2026-02-20T00:00:00Z"},
        )
        assert before_transfer.status_code == 200
        assert before_transfer.json()["corporation_id"] == "corp-a"

        if schema == "initial":
            at_registration = client.get("/api/stores/store-1", params={"as_of": "2026-01-01"})
            assert at_registration.status_code == 200
            assert at_registration.json()["name"] == "旧店舗名"
            before_rename = client.get(
                "/api/stores/store-1",
                params={"as_of": "2026-01-01", "recorded_as_of": "2026-01-15T00:00:00Z"},
            )
            assert before_rename.status_code == 200
            assert before_rename.json()["name"] == "初期店舗名"
            status = client.get(
                "/api/stores/store-1",
                params={"as_of": "2026-02-15", "recorded_as_of": "2026-02-16T12:00:00Z"},
            )
            assert status.status_code == 200
            assert status.json()["business_status"] == "suspended"
            assert before_transfer.json()["business_status"] == "open"

        corps = client.get("/api/stores/store-1/corporations")
        assert corps.status_code == 200
        assert [
            (c["corporation_id"], c["valid_from"], c["valid_to"], c["evidence"], c["recorded_by"])
            for c in corps.json()
        ] == [
            ("corp-a", "2026-01-01", "2026-03-01", "新規開設", "vendor-0"),
            (
                "corp-b",
                "2026-03-01",
                "2026-05-01",
                None if schema == "initial" else "事業譲渡",
                "vendor-1",
            ),
            ("corp-c", "2026-05-01", None, None, "vendor-2"),
        ]

        # 移行後に別操作を行っても現在の法人が維持されること。
        renamed = client.patch(
            "/api/stores/store-1/name",
            json={"name": "移行後店舗名", "effective_date": "2026-04-01"},
        )
        assert renamed.status_code == 200
        assert renamed.json()["corporation_id"] == "corp-c"

    # データが入った状態で 0011 へ downgrade し、割当と改訂履歴が復元されることを確認する。
    command.downgrade(alembic_cfg, "0011_create_stores")
    engine = create_app_engine(str(db_path))
    try:
        with engine.connect() as conn:
            assignments = (
                conn.execute(
                    text(
                        "SELECT operator_corporation_id FROM store_operator_assignments "
                        "WHERE store_id = 'store-1' ORDER BY id ASC"
                    )
                )
                .scalars()
                .all()
            )
            assert assignments == ["corp-a", "corp-b", "corp-c"]
            revisions = conn.execute(
                text(
                    "SELECT a.operator_corporation_id, r.valid_from, r.valid_to "
                    "FROM store_operator_assignment_revisions r "
                    "JOIN store_operator_assignments a ON a.id = r.assignment_id "
                    "ORDER BY a.operator_corporation_id ASC, r.recorded_at ASC"
                )
            ).all()
            assert len(revisions) == 5
            assert revisions[0][0] == "corp-a" and revisions[0][2] is None
            assert revisions[1][0] == "corp-a" and revisions[1][2] == "2026-03-01"
            assert revisions[2][0] == "corp-b" and revisions[2][2] is None
            assert revisions[3][0] == "corp-b" and revisions[3][2] == "2026-05-01"
            assert revisions[4][0] == "corp-c" and revisions[4][2] is None
    finally:
        engine.dispose()

    # 再度 head へ upgrade しても NOT NULL 制約違反なく全履歴が維持されること。
    command.upgrade(alembic_cfg, "head")
    app2 = create_app(Settings(database_path=str(db_path)))
    app2.dependency_overrides[get_current_auth_principal] = _vendor_principal
    with TestClient(app2, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        restored = client.get("/api/stores/store-1")
        assert restored.status_code == 200
        assert restored.json()["corporation_id"] == "corp-c"
        assert [
            c["corporation_id"] for c in client.get("/api/stores/store-1/corporations").json()
        ] == [
            "corp-a",
            "corp-b",
            "corp-c",
        ]
