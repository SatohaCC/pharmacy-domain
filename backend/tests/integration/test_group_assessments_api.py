"""同一グループ判定の確定・履歴・4点セット API を検証する。"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.application.auth.contracts import AuthPrincipal
from app.infrastructure.config import Settings
from app.main import create_app
from app.presentation.dependencies import get_current_auth_principal
from tests.sqlite_template import prepare_head_sqlite_db

# 対応ユースケース: confirm-reimbursement-group.md


def _vendor() -> AuthPrincipal:
    return AuthPrincipal(
        "vendor-1", "admin@example.com", "管理者", "vendor", None, ("vendor_admin",)
    )


def _tenant(tenant_id: str) -> AuthPrincipal:
    return AuthPrincipal(
        "tenant-admin-1",
        None,
        "法人管理者",
        "tenant",
        tenant_id,
        ("tenant_admin",),
        login_id="admin",
    )


@pytest.fixture
def vendor_client(tmp_path: Path) -> Iterator[tuple[TestClient, str, FastAPI]]:
    from sqlalchemy import text as _text

    from app.infrastructure.persistence.database import create_app_engine

    database_path = str(tmp_path / "group_assessment_api.db")
    prepare_head_sqlite_db(database_path)
    seed_engine = create_app_engine(database_path)
    try:
        with seed_engine.begin() as connection:
            connection.execute(
                _text(
                    "INSERT OR IGNORE INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, "
                    "status, password_hash, created_at, updated_at, token_version) "
                    "VALUES ('vendor-1', 'admin@example.com', NULL, '管理者', 'vendor', "
                    "NULL, 'active', 'x', "
                    "'2025-01-01T00:00:00+00:00', '2025-01-01T00:00:00+00:00', 0)"
                )
            )
    finally:
        seed_engine.dispose()
    app = create_app(Settings(database_path=database_path))
    app.dependency_overrides[get_current_auth_principal] = _vendor
    client = TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"})
    with client:
        yield client, database_path, app


def _ensure_tenant_user(database_path: str, tenant_id: str) -> None:
    from sqlalchemy import text as _text

    from app.infrastructure.persistence.database import create_app_engine

    engine = create_app_engine(database_path)
    try:
        with engine.begin() as connection:
            connection.execute(
                _text(
                    "INSERT OR IGNORE INTO auth_users "
                    "(id, email, login_id, display_name, affiliation_type, tenant_id, "
                    "status, password_hash, created_at, updated_at, token_version) "
                    "VALUES ('tenant-admin-1', NULL, 'admin', '法人管理者', 'tenant', "
                    f"'{tenant_id}', 'active', 'x', "
                    "'2025-01-01T00:00:00+00:00', '2025-01-01T00:00:00+00:00', 0)"
                )
            )
    finally:
        engine.dispose()


def _corporation(client: TestClient, name: str) -> str:
    response = client.post(
        "/api/corporations",
        json={
            "category": "corporation",
            "name": name,
            "representative_name": f"{name}代表",
            "valid_from": "2025-01-01",
        },
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def _relation(client: TestClient, source: str, target: str) -> None:
    response = client.post(
        "/api/corporate-relations",
        json={
            "source_corporation_id": source,
            "target_corporation_id": target,
            "relation_type": "parent_child",
            "valid_from": "2026-01-01",
            "evidence": "契約書を確認",
        },
    )
    assert response.status_code == 201, response.text


def test_confirm_traverses_relations_and_keeps_history_append_only(
    vendor_client: tuple[TestClient, str, FastAPI],
) -> None:
    vendor_client, _database_path, _app = vendor_client
    parent = _corporation(vendor_client, "親法人")
    child = _corporation(vendor_client, "子法人")
    grandchild = _corporation(vendor_client, "孫法人")
    _relation(vendor_client, parent, child)
    _relation(vendor_client, child, grandchild)

    first = vendor_client.post(
        "/api/vendor/group-assessments",
        json={
            "regime_version": "2026-04",
            "basis_date": "2026-04-01",
            "target_corporation_ids": [parent],
            "evidence": "関係図を確認",
        },
    )
    assert first.status_code == 201, first.text
    assert sorted(first.json()["member_corporation_ids"]) == sorted([parent, child, grandchild])
    # AC-01: 確定応答にも根拠と記録者がそのまま返る。
    assert first.json()["evidence"] == "関係図を確認"
    assert first.json()["recorded_by"] == "vendor-1"

    second = vendor_client.post(
        "/api/vendor/group-assessments",
        json={
            "regime_version": "2026-04",
            "basis_date": "2026-04-01",
            "target_corporation_ids": [parent],
            "evidence": "関係図を再確認",
        },
    )
    assert second.status_code == 201, second.text
    assert second.json()["id"] != first.json()["id"]

    history = vendor_client.get("/api/vendor/group-assessments", params={"corporation_id": child})
    assert history.status_code == 200, history.text
    assert history.json()["total"] == 2
    # AC-01: 一覧でも各判定の根拠と記録者が復元される。
    assert [item["evidence"] for item in history.json()["items"]] == [
        "関係図を確認",
        "関係図を再確認",
    ]
    assert all(item["recorded_by"] == "vendor-1" for item in history.json()["items"])
    detail = vendor_client.get(f"/api/vendor/group-assessments/{first.json()['id']}")
    assert detail.status_code == 200, detail.text
    assert detail.json()["evidence"] == "関係図を確認"
    assert detail.json()["recorded_by"] == "vendor-1"


def test_confirm_rejects_missing_evidence_and_unknown_regime(
    vendor_client: tuple[TestClient, str, FastAPI],
) -> None:
    vendor_client, _database_path, _app = vendor_client
    solo_a = _corporation(vendor_client, "単独A")
    solo_b = _corporation(vendor_client, "単独B")
    missing_evidence = vendor_client.post(
        "/api/vendor/group-assessments",
        json={
            "regime_version": "2026-04",
            "basis_date": "2026-04-01",
            "target_corporation_ids": [solo_a, solo_b],
            "evidence": "根拠なし",
        },
    )
    assert missing_evidence.status_code == 422, missing_evidence.text
    empty_regime = vendor_client.post(
        "/api/vendor/group-assessments",
        json={
            "regime_version": "",
            "basis_date": "2026-04-01",
            "target_corporation_ids": [solo_a],
            "evidence": "関係図を確認",
        },
    )
    assert empty_regime.status_code == 422, empty_regime.text


def test_tenant_boundary_and_four_point_set(
    vendor_client: tuple[TestClient, str, FastAPI],
) -> None:
    vendor_client, database_path, _app = vendor_client
    opener = _corporation(vendor_client, "開設法人")
    other = _corporation(vendor_client, "他法人")
    brand = vendor_client.post(
        f"/api/corporations/{opener}/store-brands", json={"name": "ひかり薬局"}
    )
    assert brand.status_code == 201, brand.text
    store = vendor_client.post(
        "/api/stores",
        json={
            "brand_id": brand.json()["id"],
            "name": "本店",
            "corporation_id": opener,
            "business_status": "open",
            "effective_from": "2025-01-01",
        },
    )
    assert store.status_code == 201, store.text
    store_id = str(store.json()["id"])

    # 記録時点（recorded_as_of）での復元を検証するため、土台レコードの記録時刻を
    # 過去時点へ揃える（店舗イベント・法人履歴は追記専用のため migration 接続で更新する）。
    from sqlalchemy import text as _text

    from app.infrastructure.persistence.database import create_app_engine, migration_connection

    seed_engine = create_app_engine(database_path)
    try:
        with migration_connection(seed_engine) as conn:
            conn.execute(
                _text(
                    "UPDATE store_events SET recorded_at = '2025-01-01T00:00:00+00:00' "
                    "WHERE store_id = :store_id"
                ),
                {"store_id": store_id},
            )
            conn.execute(
                _text(
                    "UPDATE corporation_history "
                    "SET recorded_at = '2025-01-01T00:00:00+00:00' "
                    "WHERE corporation_id = :opener_id"
                ),
                {"opener_id": opener},
            )
    finally:
        seed_engine.dispose()

    _ensure_tenant_user(database_path, opener)
    _app.dependency_overrides[get_current_auth_principal] = lambda: _tenant(opener)
    own = vendor_client.post(
        "/api/tenant/group-assessments",
        json={
            "regime_version": "2026-04",
            "basis_date": "2026-04-01",
            "target_corporation_ids": [opener],
            "evidence": "自法人を確認",
        },
    )
    assert own.status_code == 201, own.text
    foreign = vendor_client.post(
        "/api/tenant/group-assessments",
        json={
            "regime_version": "2026-04",
            "basis_date": "2026-04-01",
            "target_corporation_ids": [other],
            "evidence": "他法人を確認",
        },
    )
    assert foreign.status_code == 403, foreign.text

    point = vendor_client.get(
        f"/api/tenant/stores/{store_id}/dispensing-point", params={"as_of": "2026-04-01"}
    )
    assert point.status_code == 200, point.text
    body = point.json()
    assert body["opener_corporation_id"] == opener
    assert body["insurance_pharmacy_code"] is None
    assert body["confirmed_facility_standards"] == []

    _app.dependency_overrides[get_current_auth_principal] = _vendor
    vendor_point = vendor_client.get(
        f"/api/vendor/stores/{store_id}/dispensing-point",
        params={"as_of": "2026-04-01"},
    )
    assert vendor_point.status_code == 200, vendor_point.text

    # 確認済み施設基準が後のリビジョンで未確認に訂正された場合、訂正後は4点セットに含まれない
    from datetime import date

    from sqlalchemy import insert as sa_insert

    from app.infrastructure.persistence.database import (
        create_app_engine,
        facility_license_revisions_table,
    )

    engine = create_app_engine(database_path)
    try:
        with engine.begin() as conn:
            conn.execute(
                sa_insert(facility_license_revisions_table).values(
                    license_id="lic-fp-1",
                    recorded_at="2026-03-01T00:00:00+00:00",
                    store_id=store_id,
                    kind="pharmacy_opening",
                    holder="開設法人",
                    issuer="厚生局",
                    number="FAC-001",
                    valid_from=date(2026, 1, 1),
                    valid_to=None,
                    expires_on=None,
                    confirmed=True,
                    predecessor_id=None,
                    evidence="受理書",
                    recorded_by="vendor-1",
                )
            )
            conn.execute(
                sa_insert(facility_license_revisions_table).values(
                    license_id="lic-fp-1",
                    recorded_at="2026-03-15T00:00:00+00:00",
                    store_id=store_id,
                    kind="pharmacy_opening",
                    holder="開設法人",
                    issuer="厚生局",
                    number="FAC-001",
                    valid_from=date(2026, 1, 1),
                    valid_to=None,
                    expires_on=None,
                    confirmed=False,
                    predecessor_id=None,
                    evidence="訂正により取消",
                    recorded_by="vendor-1",
                )
            )
    finally:
        engine.dispose()

    before_correction = vendor_client.get(
        f"/api/vendor/stores/{store_id}/dispensing-point",
        params={"as_of": "2026-04-01", "recorded_as_of": "2026-03-10T00:00:00+00:00"},
    )
    assert before_correction.status_code == 200, before_correction.text
    assert before_correction.json()["confirmed_facility_standards"] == ["pharmacy_opening:FAC-001"]

    after_correction = vendor_client.get(
        f"/api/vendor/stores/{store_id}/dispensing-point",
        params={"as_of": "2026-04-01", "recorded_as_of": "2026-03-20T00:00:00+00:00"},
    )
    assert after_correction.status_code == 200, after_correction.text
    assert after_correction.json()["confirmed_facility_standards"] == []


def test_four_point_set_restores_historical_opener_name(
    vendor_client: tuple[TestClient, str, FastAPI],
) -> None:
    """AC-02 / TC-02: 社名変更後も過去時点では旧社名が履歴から復元されること。"""
    vendor_client, _database_path, _app = vendor_client
    opener = _corporation(vendor_client, "旧開設法人")
    brand = vendor_client.post(
        f"/api/corporations/{opener}/store-brands", json={"name": "ひかり薬局"}
    )
    assert brand.status_code == 201, brand.text
    store = vendor_client.post(
        "/api/stores",
        json={
            "brand_id": brand.json()["id"],
            "name": "本店",
            "corporation_id": opener,
            "business_status": "open",
            "effective_from": "2025-01-01",
        },
    )
    assert store.status_code == 201, store.text
    store_id = str(store.json()["id"])

    renamed = vendor_client.patch(
        f"/api/corporations/{opener}",
        json={
            "name": "新開設法人",
            "valid_from": "2026-03-01",
            "evidence": "社名変更登記",
        },
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "新開設法人"

    before_rename = vendor_client.get(
        f"/api/vendor/stores/{store_id}/dispensing-point",
        params={"as_of": "2026-02-01"},
    )
    assert before_rename.status_code == 200, before_rename.text
    assert before_rename.json()["opener_corporation_name"] == "旧開設法人"

    after_rename = vendor_client.get(
        f"/api/vendor/stores/{store_id}/dispensing-point",
        params={"as_of": "2026-04-01"},
    )
    assert after_rename.status_code == 200, after_rename.text
    assert after_rename.json()["opener_corporation_name"] == "新開設法人"


def test_four_point_set_before_opening_returns_404(
    vendor_client: tuple[TestClient, str, FastAPI],
) -> None:
    """AC-03 / TC-03: 店舗開設前時点では現在開設者へフォールバックせず404になること。"""
    vendor_client, _database_path, _app = vendor_client
    opener = _corporation(vendor_client, "開設前検証法人")
    brand = vendor_client.post(
        f"/api/corporations/{opener}/store-brands", json={"name": "ひかり薬局"}
    )
    assert brand.status_code == 201, brand.text
    store = vendor_client.post(
        "/api/stores",
        json={
            "brand_id": brand.json()["id"],
            "name": "本店",
            "corporation_id": opener,
            "business_status": "open",
            "effective_from": "2025-01-01",
        },
    )
    assert store.status_code == 201, store.text
    store_id = str(store.json()["id"])

    before_opening = vendor_client.get(
        f"/api/vendor/stores/{store_id}/dispensing-point",
        params={"as_of": "2024-06-01"},
    )
    assert before_opening.status_code == 404, before_opening.text
