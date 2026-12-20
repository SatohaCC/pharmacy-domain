"""データ承継 API の承認フロー・冪等実行・遡及修正ガード統合テスト。"""

from pathlib import Path
from typing import Any, cast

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


def _tenant_principal(user_id: str, tenant_id: str) -> AuthPrincipal:
    return AuthPrincipal(
        user_id=user_id,
        email=f"{user_id}@example.com",
        display_name="法人管理者",
        scope_type="tenant",
        tenant_id=tenant_id,
        roles=("tenant_admin",),
    )


def _set_principal(client: TestClient, principal: AuthPrincipal) -> None:
    cast(Any, client.app).dependency_overrides[get_current_auth_principal] = lambda: principal


def _seed_tenant_admin(tmp_path: Path, user_id: str, tenant_id: str) -> None:
    from sqlalchemy import text as _text

    from app.infrastructure.persistence.database import create_app_engine

    db_path = tmp_path / "succession_api.db"
    engine = create_app_engine(str(db_path))
    try:
        with engine.begin() as connection:
            connection.execute(
                _text(
                    "INSERT OR IGNORE INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, "
                    "status, password_hash, created_at, updated_at, token_version) "
                    "VALUES (:user_id, :email, :login_id, '法人管理者', "
                    "'tenant', :tenant_id, 'active', 'x', "
                    "'2025-01-01T00:00:00+00:00', '2025-01-01T00:00:00+00:00', 0)"
                ),
                {
                    "user_id": user_id,
                    "email": f"{user_id}@example.com",
                    "login_id": user_id,
                    "tenant_id": tenant_id,
                },
            )
    finally:
        engine.dispose()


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
    return cast(str, response.json()["id"])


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
    return cast(str, store.json()["id"])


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


def test_tenant_write_operations_require_source_corporation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-01 / TC-01: 承継先単独の書込は拒否され、非当事者は隠蔽され、承継元のみ書込できる。"""
    with _client(tmp_path, monkeypatch) as client:
        source_id = _register_corporation(client, "認可承継元法人")
        target_id = _register_corporation(client, "認可承継先法人")
        other_id = _register_corporation(client, "無関係な第三法人")
        store_id = _register_store(client, source_id, "認可対象店舗1")
        store_id_2 = _register_store(client, source_id, "認可対象店舗2")
        _seed_tenant_admin(tmp_path, "source-admin-1", source_id)
        _seed_tenant_admin(tmp_path, "target-admin-1", target_id)
        _seed_tenant_admin(tmp_path, "other-admin-1", other_id)

        initiate_body = {
            "kind": "business_transfer",
            "source_corporation_id": source_id,
            "target_corporation_id": target_id,
            "migration_date": "2026-04-01",
            "store_id_continuity": "continue_existing",
            "store_ids": [store_id, store_id_2],
            "record_types": ["dispensing"],
            "consent_policy": "patient_consent",
            "evidence": "譲渡契約書",
        }
        initiated = client.post("/api/vendor/data-successions", json=initiate_body)
        assert initiated.status_code == 201, initiated.text
        succession_id = initiated.json()["id"]

        # 承継先法人の管理者: 参照はできるが書込は403で拒否される。
        _set_principal(client, _tenant_principal("target-admin-1", target_id))
        read = client.get(f"/api/tenant/data-successions/{succession_id}")
        assert read.status_code == 200, read.text
        assert client.post("/api/tenant/data-successions", json=initiate_body).status_code == 403
        assert (
            client.post(
                f"/api/tenant/data-successions/{succession_id}/approve",
                json={"evidence": "承継先による承認"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/tenant/data-successions/{succession_id}/execute",
                json={"idempotency_key": "target-key-1"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/tenant/data-successions/{succession_id}/copies",
                json={"source_store_id": store_id, "target_store_id": store_id},
            ).status_code
            == 403
        )

        # 非当事者法人: 参照も書込も404で隠蔽される。
        _set_principal(client, _tenant_principal("other-admin-1", other_id))
        assert client.get(f"/api/tenant/data-successions/{succession_id}").status_code == 404
        assert client.post("/api/tenant/data-successions", json=initiate_body).status_code == 404
        assert (
            client.post(
                f"/api/tenant/data-successions/{succession_id}/approve",
                json={"evidence": "第三者による承認"},
            ).status_code
            == 404
        )

        # 承継元法人の管理者: 承認・実行・コピー記録ができる。
        _set_principal(client, _tenant_principal("source-admin-1", source_id))
        approved = client.post(
            f"/api/tenant/data-successions/{succession_id}/approve",
            json={"evidence": "承継元による承認"},
        )
        assert approved.status_code == 200, approved.text
        executed = client.post(
            f"/api/tenant/data-successions/{succession_id}/execute",
            json={"idempotency_key": "source-key-1"},
        )
        assert executed.status_code == 200, executed.text
        copied = client.post(
            f"/api/tenant/data-successions/{succession_id}/copies",
            json={"source_store_id": store_id, "target_store_id": store_id},
        )
        assert copied.status_code == 200, copied.text

        # 実行後も承継先からのコピー記録は拒否される（残り店舗は未コピーのまま）。
        _set_principal(client, _tenant_principal("target-admin-1", target_id))
        assert (
            client.post(
                f"/api/tenant/data-successions/{succession_id}/copies",
                json={"source_store_id": store_id_2, "target_store_id": store_id_2},
            ).status_code
            == 403
        )
        current = client.get(f"/api/tenant/data-successions/{succession_id}")
        assert current.status_code == 200, current.text
        assert current.json()["pending_store_ids"] == [store_id_2]


def test_merger_completes_with_future_dated_relation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-02 / TC-02: 効力日以降開始の法人間関係があっても合併が完了すること。"""
    with _client(tmp_path, monkeypatch) as client:
        parent_id = _register_corporation(client, "将来関係存続法人")
        child_id = _register_corporation(client, "将来関係消滅法人")
        store_id = _register_store(client, child_id, "将来関係対象店舗")
        relation = client.post(
            "/api/corporate-relations",
            json={
                "source_corporation_id": parent_id,
                "target_corporation_id": child_id,
                "relation_type": "parent_child",
                "valid_from": "2027-01-01",
                "evidence": "株式保有予定",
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

        # 将来開始の関係は終了対象にならず、そのまま残る。
        future = client.get(
            "/api/corporate-relations",
            params={"corporation_id": child_id, "as_of": "2027-05-01"},
        )
        assert future.status_code == 200, future.text
        assert future.json()["total"] == 1
