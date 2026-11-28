"""店舗 API の CRUD・状態遷移・バイテンポラル履歴・開設者切替・認可/CSRF 統合テスト。"""

from datetime import datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.application.auth.contracts import AuthPrincipal
from app.infrastructure.config import Settings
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


def test_stores_api_lifecycle_bitemporal_and_operator_transfer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "stores.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    alembic_cfg = Config(str(_ALEMBIC_INI))
    command.upgrade(alembic_cfg, "head")
    # 0011 マイグレーションの downgrade -> upgrade 往復互換を確認する。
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
                "name": "さくら薬局 本店",
                "operator_corporation_id": corp_a_id,
                "business_status": "preparing",
                "system_input_status": "enabled",
                "effective_from": "2026-02-01",
                "evidence": "新規開設登録",
            },
        )
        assert created.status_code == 201
        store_id = created.json()["id"]
        assert created.json()["current_operator_corporation_id"] == corp_a_id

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

        renamed = client.patch(
            f"/api/stores/{store_id}/name",
            json={
                "name": "さくら薬局 東京本店",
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

        transferred = client.post(
            f"/api/stores/{store_id}/operators/transfer",
            json={
                "operator_corporation_id": corp_b_id,
                "effective_date": "2026-05-01",
                "evidence": "事業譲渡",
            },
        )
        assert transferred.status_code == 200
        assert transferred.json()["operator_corporation_id"] == corp_b_id
        assert transferred.json()["valid_from"] == "2026-05-01"

        as_of_march = client.get(f"/api/stores/{store_id}", params={"as_of": "2026-03-15"})
        assert as_of_march.status_code == 200
        assert as_of_march.json()["name"] == "さくら薬局 本店"
        assert as_of_march.json()["business_status"] == "open"
        assert as_of_march.json()["current_operator_corporation_id"] == corp_a_id

        as_of_may = client.get(f"/api/stores/{store_id}", params={"as_of": "2026-05-15"})
        assert as_of_may.status_code == 200
        assert as_of_may.json()["name"] == "さくら薬局 東京本店"
        assert as_of_may.json()["current_operator_corporation_id"] == corp_b_id

        history = client.get(f"/api/stores/{store_id}/history")
        assert history.status_code == 200
        assert len(history.json()) == 4

        operators_before = client.get(
            f"/api/stores/{store_id}/operators", params={"as_of": "2026-04-30"}
        )
        assert operators_before.status_code == 200
        assert [o["operator_corporation_id"] for o in operators_before.json()] == [corp_a_id]

        filtered = client.get(
            "/api/stores", params={"operator_corporation_id": corp_b_id, "q": "東京"}
        )
        assert filtered.status_code == 200
        assert filtered.json()["total"] == 1


def test_stores_api_requires_vendor_role_and_csrf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "authz.db"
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
            json={"name": "テスト", "operator_corporation_id": "corp-1"},
        )
        assert no_csrf.status_code == 403


def test_stores_api_bitemporal_backdated_rename_and_operator_cutoff(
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
                "operator_corporation_id": corp_a,
                "business_status": "preparing",
                "effective_from": "2026-01-01",
            },
        )
        assert created.status_code == 201
        store_id = created.json()["id"]

        initial_ops = client.get(f"/api/stores/{store_id}/operators").json()
        initial_recorded_at = datetime.fromisoformat(initial_ops[0]["recorded_at"])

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

        # 指摘 #1: 2/15 時点では二月改称名かつ preparing のままであること。
        feb_15 = client.get(f"/api/stores/{store_id}", params={"as_of": "2026-02-15"})
        assert feb_15.status_code == 200
        assert feb_15.json()["name"] == "二月改称店舗"
        assert feb_15.json()["business_status"] == "preparing"

        # 3/1 譲渡を実行し、譲渡記録前の recorded_as_of では旧開設者 A が返ること（指摘 #2）。
        transfer = client.post(
            f"/api/stores/{store_id}/operators/transfer",
            json={"operator_corporation_id": corp_b, "effective_date": "2026-03-01"},
        )
        assert transfer.status_code == 200
        transfer_recorded_at = datetime.fromisoformat(transfer.json()["recorded_at"])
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
        assert before_cutoff_store.json()["current_operator_corporation_id"] == corp_a

        before_cutoff_ops = client.get(
            f"/api/stores/{store_id}/operators",
            params={
                "as_of": "2026-03-15",
                "recorded_as_of": cutoff_before_transfer.isoformat(),
            },
        )
        assert before_cutoff_ops.status_code == 200
        assert [o["operator_corporation_id"] for o in before_cutoff_ops.json()] == [corp_a]
        assert before_cutoff_ops.json()[0]["valid_to"] is None

        after_transfer_store = client.get(
            f"/api/stores/{store_id}",
            params={"as_of": "2026-03-15"},
        )
        assert after_transfer_store.status_code == 200
        assert after_transfer_store.json()["current_operator_corporation_id"] == corp_b
