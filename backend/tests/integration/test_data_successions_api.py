"""データ承継 API の承認フロー・冪等実行・遡及修正ガード統合テスト。"""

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


def _client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    from sqlalchemy import text as _text

    from app.infrastructure.persistence.database import create_app_engine

    db_path = tmp_path / "succession_api.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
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
    app.dependency_overrides[get_current_auth_principal] = _vendor_principal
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


def test_succession_approve_execute_idempotent_and_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _client(tmp_path, monkeypatch) as client:
        source_id = _register_corporation(client, "承継元法人")
        target_id = _register_corporation(client, "承継先法人")
        store_id = _register_store(client, source_id, "承継対象店舗")

        initiated = client.post(
            "/api/vendor/data-successions",
            json={
                "kind": "business_transfer",
                "source_corporation_id": source_id,
                "target_corporation_id": target_id,
                "migration_date": "2026-04-01",
                "store_id_continuity": "continue_existing",
                "store_ids": [store_id],
                "record_types": ["dispensing", "billing"],
                "consent_policy": "patient_consent",
                "evidence": "譲渡契約書",
            },
        )
        assert initiated.status_code == 201, initiated.text
        succession_id = initiated.json()["id"]
        assert initiated.json()["status"] == "draft"

        approved = client.post(
            f"/api/vendor/data-successions/{succession_id}/approve",
            json={"evidence": "法務確認済み"},
        )
        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "approved"

        key = "succession-key-1"
        executed = client.post(
            f"/api/vendor/data-successions/{succession_id}/execute",
            json={"idempotency_key": key},
        )
        assert executed.status_code == 200, executed.text
        assert executed.json()["status"] == "executed"
        assert executed.json()["pending_store_ids"] == [store_id]

        replayed = client.post(
            f"/api/vendor/data-successions/{succession_id}/execute",
            json={"idempotency_key": key},
        )
        assert replayed.status_code == 200, replayed.text
        assert replayed.json()["executed_at"] == executed.json()["executed_at"]

        conflict_key = client.post(
            f"/api/vendor/data-successions/{succession_id}/execute",
            json={"idempotency_key": "succession-key-2"},
        )
        assert conflict_key.status_code in (400, 409, 422), conflict_key.text

        copied = client.post(
            f"/api/vendor/data-successions/{succession_id}/copies",
            json={"source_store_id": store_id, "target_store_id": store_id},
        )
        assert copied.status_code == 200, copied.text
        assert copied.json()["pending_store_ids"] == []
        assert copied.json()["id_mapping"] == [[store_id, store_id]]

        duplicate = client.post(
            f"/api/vendor/data-successions/{succession_id}/copies",
            json={"source_store_id": store_id, "target_store_id": store_id},
        )
        assert duplicate.status_code in (400, 409, 422), duplicate.text

        out_of_scope = client.post(
            f"/api/vendor/data-successions/{succession_id}/copies",
            json={"source_store_id": "store-unknown", "target_store_id": "store-unknown"},
        )
        assert out_of_scope.status_code in (400, 404, 409, 422), out_of_scope.text


def test_merger_links_relations_stores_and_audit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _client(tmp_path, monkeypatch) as client:
        parent_id = _register_corporation(client, "合併存続法人")
        child_id = _register_corporation(client, "合併消滅法人")
        store_id = _register_store(client, child_id, "合併対象店舗")
        relation = client.post(
            "/api/corporate-relations",
            json={
                "source_corporation_id": parent_id,
                "target_corporation_id": child_id,
                "relation_type": "parent_child",
                "valid_from": "2025-01-01",
                "evidence": "株式保有",
            },
        )
        assert relation.status_code == 201, relation.text

        merged = client.post(
            f"/api/corporations/{child_id}/merge",
            json={
                "surviving_corporation_id": parent_id,
                "effective_date": "2026-04-01",
                "evidence": "合併契約書",
            },
        )
        assert merged.status_code == 200, merged.text
        assert merged.json()["status"] == "merged_out"

        store = client.get(f"/api/stores/{store_id}")
        assert store.status_code == 200, store.text
        assert store.json()["corporation_id"] == parent_id

        active_after = client.get(
            "/api/corporate-relations",
            params={"corporation_id": child_id, "as_of": "2026-04-02"},
        )
        assert active_after.status_code == 200, active_after.text
        assert active_after.json()["items"] == []
        assert active_after.json()["total"] == 0

        dissolved = client.get(f"/api/corporations/{child_id}")
        assert dissolved.status_code == 200, dissolved.text
        assert dissolved.json()["id"] == child_id


def test_succession_retroactive_check_rejects_pre_migration_confirmed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    with _client(tmp_path, monkeypatch) as client:
        source_id = _register_corporation(client, "遡及元法人")
        target_id = _register_corporation(client, "遡及先法人")
        store_id = _register_store(client, source_id, "遡及対象店舗")

        initiated = client.post(
            "/api/vendor/data-successions",
            json={
                "kind": "business_transfer",
                "source_corporation_id": source_id,
                "target_corporation_id": target_id,
                "migration_date": "2026-04-01",
                "store_id_continuity": "continue_existing",
                "store_ids": [store_id],
                "record_types": ["dispensing"],
                "consent_policy": "joint_use",
            },
        )
        assert initiated.status_code == 201, initiated.text
        succession_id = initiated.json()["id"]

        rejected = client.get(
            f"/api/vendor/data-successions/{succession_id}/retroactive-check",
            params={"record_date": "2026-03-31", "confirmed": "true"},
        )
        assert rejected.status_code == 422, rejected.text

        allowed = client.get(
            f"/api/vendor/data-successions/{succession_id}/retroactive-check",
            params={"record_date": "2026-04-01", "confirmed": "true"},
        )
        assert allowed.status_code == 200, allowed.text
        assert allowed.json() == {"allowed": True}

        unconfirmed = client.get(
            f"/api/vendor/data-successions/{succession_id}/retroactive-check",
            params={"record_date": "2026-03-31", "confirmed": "false"},
        )
        assert unconfirmed.status_code == 200, unconfirmed.text
