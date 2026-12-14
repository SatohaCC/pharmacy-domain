"""法定保存データ出力 API の承認フロー・冪等出力・権限境界の統合テスト。

対応ユースケース:
- docs/pharmacy/01-organization/use-cases/01-corporation/export-records-for-retention.md
"""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.application.auth.contracts import AuthPrincipal
from app.infrastructure.config import Settings
from app.main import create_app
from app.presentation.dependencies import get_current_auth_principal
from tests.sqlite_template import prepare_head_sqlite_db


def _vendor_principal() -> AuthPrincipal:
    return AuthPrincipal(
        user_id="vendor-1",
        email="admin@vendor.example.com",
        display_name="システム管理者",
        scope_type="vendor",
        tenant_id=None,
        roles=("vendor_admin",),
    )


def _tenant_principal(tenant_id: str) -> AuthPrincipal:
    return AuthPrincipal(
        user_id=f"tenant-admin-{tenant_id}",
        email=None,
        display_name="法人管理者",
        scope_type="tenant",
        tenant_id=tenant_id,
        roles=("tenant_admin",),
    )


def _client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    principal: AuthPrincipal | None = None,
    *,
    prepare: bool = True,
) -> TestClient:
    from sqlalchemy import text as _text

    from app.infrastructure.persistence.database import create_app_engine

    db_path = tmp_path / "retention_export_api.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    if prepare:
        prepare_head_sqlite_db(db_path)
    seed_engine = create_app_engine(str(db_path))
    try:
        with seed_engine.begin() as connection:
            connection.execute(
                _text(
                    "INSERT OR IGNORE INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, "
                    "status, password_hash, created_at, updated_at, token_version) "
                    "VALUES ('vendor-1', 'admin@vendor.example.com', NULL, '管理者', "
                    "'vendor', NULL, 'active', 'x', "
                    "'2025-01-01T00:00:00+00:00', '2025-01-01T00:00:00+00:00', 0)"
                )
            )
    finally:
        seed_engine.dispose()
    app = create_app(Settings(database_path=str(db_path)))
    app.dependency_overrides[get_current_auth_principal] = (
        (lambda: principal) if principal is not None else _vendor_principal
    )
    return TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"})


def _register_corporation(client: TestClient, name: str) -> str:
    response = client.post(
        "/api/corporations",
        json={
            "category": "corporation",
            "name": name,
            "representative_name": name,
            "valid_from": "2025-01-01",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def _register_store(client: TestClient, corporation_id: str, name: str) -> str:
    brand = client.post(
        f"/api/corporations/{corporation_id}/store-brands",
        json={"name": f"{name}屋号"},
    )
    assert brand.status_code == 201, brand.text
    store = client.post(
        "/api/stores",
        json={
            "brand_id": brand.json()["id"],
            "name": name,
            "corporation_id": corporation_id,
            "business_status": "open",
            "effective_from": "2025-06-01",
        },
    )
    assert store.status_code == 201, store.text
    return store.json()["id"]


def _create_export(
    client: TestClient, corporation_id: str, store_id: str, *, confirmed: bool = True
) -> str:
    created = client.post(
        "/api/vendor/retention-exports",
        json={
            "corporation_id": corporation_id,
            "store_ids": [store_id],
            "record_types": ["medication_history", "prescription"],
            "retention_until": "2031-03-31",
            "custodian_name": "保管担当者",
            "storage_contract_confirmed": confirmed,
            "evidence": "廃業届出の控え",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "preparing"
    return created.json()["id"]


def test_retention_export_full_flow_with_idempotent_export(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _client(tmp_path, monkeypatch) as client:
        corporation_id = _register_corporation(client, "廃業法人")
        store_id = _register_store(client, corporation_id, "廃業対象店舗")

        unconfirmed_id = _create_export(client, corporation_id, store_id, confirmed=False)

        # 未承認・保管契約の未確認状態では承認も出力も止まる。
        unapproved_approve = client.post(
            f"/api/vendor/retention-exports/{unconfirmed_id}/approve",
            json={"evidence": "確認不足"},
        )
        assert unapproved_approve.status_code in (400, 409, 422), unapproved_approve.text
        unapproved_export = client.post(
            f"/api/vendor/retention-exports/{unconfirmed_id}/export",
            json={"idempotency_key": "retention-key-unapproved"},
        )
        assert unapproved_export.status_code in (400, 409, 422), unapproved_export.text

        export_id = _create_export(client, corporation_id, store_id)

        approved = client.post(
            f"/api/vendor/retention-exports/{export_id}/approve",
            json={"evidence": "保管契約を確認済み"},
        )
        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "approved"

        key = "retention-key-1"
        exported = client.post(
            f"/api/vendor/retention-exports/{export_id}/export",
            json={
                "idempotency_key": key,
                "record_counts": [["medication_history", 12], ["prescription", 7]],
            },
        )
        assert exported.status_code == 200, exported.text
        assert exported.json()["status"] == "exported"
        assert exported.json()["record_counts"] == [["medication_history", 12], ["prescription", 7]]

        replayed = client.post(
            f"/api/vendor/retention-exports/{export_id}/export",
            json={"idempotency_key": key},
        )
        assert replayed.status_code == 200, replayed.text
        assert replayed.json()["exported_at"] == exported.json()["exported_at"]

        conflict_key = client.post(
            f"/api/vendor/retention-exports/{export_id}/export",
            json={"idempotency_key": "retention-key-2"},
        )
        assert conflict_key.status_code in (400, 409, 422), conflict_key.text

        handed_over = client.post(
            f"/api/vendor/retention-exports/{export_id}/handover",
            json={"evidence": "媒体を引き渡し"},
        )
        assert handed_over.status_code == 200, handed_over.text
        assert handed_over.json()["status"] == "handed_over"

        received = client.post(
            f"/api/vendor/retention-exports/{export_id}/receive",
            json={"evidence": "受領書を受領"},
        )
        assert received.status_code == 200, received.text
        assert received.json()["status"] == "received"

        restored = client.post(
            f"/api/vendor/retention-exports/{export_id}/restore",
            json={"evidence": "復元確認済み"},
        )
        assert restored.status_code == 200, restored.text
        assert restored.json()["status"] == "restored"
        assert restored.json()["restore_verified_by"] == "vendor-1"

        listed = client.get("/api/vendor/retention-exports")
        assert listed.status_code == 200, listed.text
        assert listed.json()["total"] >= 2

        filtered = client.get("/api/vendor/retention-exports", params={"status": "restored"})
        assert filtered.status_code == 200, filtered.text
        assert {item["id"] for item in filtered.json()["items"]} >= {export_id}


def test_retention_export_rejects_out_of_scope_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _client(tmp_path, monkeypatch) as client:
        corporation_id = _register_corporation(client, "対象法人")
        other_id = _register_corporation(client, "対象外法人")
        store_id = _register_store(client, other_id, "対象外店舗")

        # 対象外法人の店舗を混入させた作成は拒否される。
        created = client.post(
            "/api/vendor/retention-exports",
            json={
                "corporation_id": corporation_id,
                "store_ids": [store_id],
                "record_types": ["medication_history"],
                "retention_until": "2031-03-31",
                "custodian_name": "保管担当者",
                "storage_contract_confirmed": True,
            },
        )
        assert created.status_code in (400, 404, 409, 422), created.text

        # 存在しない出力手続の参照は 404 になる。
        missing = client.get("/api/vendor/retention-exports/retention-missing")
        assert missing.status_code == 404, missing.text


def _seed_tenant_admin(db_path: Path, user_id: str, tenant_id: str) -> None:
    from sqlalchemy import text as _text

    from app.infrastructure.persistence.database import create_app_engine

    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as connection:
            connection.execute(
                _text(
                    "INSERT OR IGNORE INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, "
                    "status, password_hash, created_at, updated_at, token_version) "
                    "VALUES (:user_id, NULL, 'admin', '法人管理者', "
                    "'tenant', :tenant_id, 'active', 'x', "
                    "'2025-01-01T00:00:00+00:00', '2025-01-01T00:00:00+00:00', 0)"
                ),
                {"user_id": user_id, "tenant_id": tenant_id},
            )
    finally:
        engine.dispose()


def test_retention_export_tenant_boundary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with _client(tmp_path, monkeypatch) as vendor_client:
        corporation_id = _register_corporation(vendor_client, "境界法人")
        other_id = _register_corporation(vendor_client, "他法人")
        store_id = _register_store(vendor_client, corporation_id, "境界店舗")
        export_id = _create_export(vendor_client, corporation_id, store_id)
    db_path = tmp_path / "retention_export_api.db"
    _seed_tenant_admin(db_path, f"tenant-admin-{other_id}", other_id)
    _seed_tenant_admin(db_path, f"tenant-admin-{corporation_id}", corporation_id)

    with _client(tmp_path, monkeypatch, _tenant_principal(other_id), prepare=False) as other_client:
        # 他テナントの出力手続は存在しないものとして扱われる。
        forbidden_get = other_client.get(f"/api/tenant/retention-exports/{export_id}")
        assert forbidden_get.status_code == 404, forbidden_get.text
        forbidden_list = other_client.get("/api/tenant/retention-exports")
        assert forbidden_list.status_code == 200, forbidden_list.text
        assert all(item["corporation_id"] == other_id for item in forbidden_list.json()["items"])

    with _client(
        tmp_path, monkeypatch, _tenant_principal(corporation_id), prepare=False
    ) as owner_client:
        # 当事者法人の管理者は自法人の手続を承認できる。
        approved = owner_client.post(
            f"/api/tenant/retention-exports/{export_id}/approve",
            json={"evidence": "自法人で確認済み"},
        )
        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "approved"
