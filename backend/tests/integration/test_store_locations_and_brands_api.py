"""店舗の物理拠点・屋号管理 API の統合テスト。"""

from datetime import datetime, timedelta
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


def test_store_locations_and_brands_api_end_to_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "store_loc_brand_api.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)

    app = create_app(Settings(database_path=str(db_path)))
    app.dependency_overrides[get_current_auth_principal] = _vendor_principal

    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        corp = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "テスト法人株式会社",
                "representative_name": "代表太郎",
                "corporate_number": "1234567890123",
                "valid_from": "2026-01-01",
            },
        )
        assert corp.status_code == 201
        corp_id = corp.json()["id"]

        brand = client.post(
            f"/api/corporations/{corp_id}/store-brands", json={"name": "ひかり薬局"}
        )
        assert brand.status_code == 201, brand.text
        store1 = client.post(
            "/api/stores",
            json={
                "brand_id": brand.json()["id"],
                "name": "本店",
                "corporation_id": corp_id,
                "business_status": "open",
                "effective_from": "2026-01-01",
            },
        )
        store2 = client.post(
            "/api/stores",
            json={
                "brand_id": brand.json()["id"],
                "name": "支店",
                "corporation_id": corp_id,
                "business_status": "open",
                "effective_from": "2026-01-01",
            },
        )
        assert store1.status_code == 201
        assert store2.status_code == 201
        s1 = store1.json()["id"]
        s2 = store2.json()["id"]

        # 1. 物理拠点登録・属性更新・移転・バイテンポラル復元・履歴確認
        loc1 = client.post(
            f"/api/stores/{s1}/history/updates",
            json={
                "kind": "location_record",
                "data": {
                    "address": "東京都千代田区1-1",
                    "section": "ビル1F",
                    "latitude": 35.6812,
                    "longitude": 139.7671,
                    "has_privacy_counter": True,
                    "is_smoke_free_premises": False,
                    "is_independent_from_medical_institution": True,
                    "valid_from": "2026-02-01",
                    "evidence": "開設時登録",
                },
            },
        )
        assert loc1.status_code == 201
        loc1_id = loc1.json()["id"]

        # 重複期間の拠点登録は 409
        dup_loc = client.post(
            f"/api/stores/{s1}/history/updates",
            json={
                "kind": "location_record",
                "data": {"address": "重複住所", "valid_from": "2026-03-01"},
            },
        )
        assert dup_loc.status_code == 409

        # 属性更新（section 解除・敷地内禁煙追加）
        updated_loc = client.post(
            f"/api/stores/{s1}/history/updates",
            json={
                "kind": "location_correct",
                "valid_from": loc1.json()["valid_from"],
                "data": {
                    "section": None,
                    "is_smoke_free_premises": True,
                    "evidence": "禁煙対応完了",
                },
            },
        )
        assert updated_loc.status_code == 201
        assert updated_loc.json()["section"] is None
        assert updated_loc.json()["is_smoke_free_premises"] is True
        before_relocate_ts = datetime.fromisoformat(updated_loc.json()["recorded_at"])

        # 切替日 2026-05-01 で移転
        relocated = client.post(
            f"/api/stores/{s1}/history/updates",
            json={
                "kind": "location_relocate",
                "data": {
                    "address": "東京都渋谷区2-2",
                    "latitude": 35.6580,
                    "longitude": 139.7016,
                    "has_privacy_counter": True,
                    "is_smoke_free_premises": True,
                    "is_independent_from_medical_institution": True,
                    "effective_date": "2026-05-01",
                    "evidence": "店舗移転",
                },
            },
        )
        assert relocated.status_code == 201
        loc2_id = relocated.json()["id"]
        assert loc2_id != loc1_id
        assert relocated.json()["valid_from"] == "2026-05-01"

        # 基準日 2026-04-15（移転前）は loc1、2026-05-01（移転当日）は loc2
        as_of_apr = client.get(f"/api/stores/{s1}/locations", params={"as_of": "2026-04-15"})
        assert as_of_apr.status_code == 200
        assert [item["id"] for item in as_of_apr.json()] == [loc1_id]
        assert as_of_apr.json()[0]["valid_to"] == "2026-05-01"

        as_of_may = client.get(f"/api/stores/{s1}/locations", params={"as_of": "2026-05-01"})
        assert as_of_may.status_code == 200
        assert [item["id"] for item in as_of_may.json()] == [loc2_id]

        # 記録時点を移転直前に指定すると 2026-05-15 でも loc1 が復元される
        cutoff = before_relocate_ts + timedelta(microseconds=1)
        recorded_before = client.get(
            f"/api/stores/{s1}/locations",
            params={"as_of": "2026-05-15", "recorded_as_of": cutoff.isoformat()},
        )
        assert recorded_before.status_code == 200
        assert [item["id"] for item in recorded_before.json()] == [loc1_id]
        assert recorded_before.json()[0]["valid_to"] is None

        loc_history = client.get(f"/api/stores/{s1}/locations/{loc1_id}/history")
        assert loc_history.status_code == 200
        assert len(loc_history.json()) == 3

        # 2. 屋号管理（同一法人の別店舗を異なる屋号に変更・切替・終了）
        b1_s1 = client.post(
            f"/api/stores/{s1}/history/updates",
            json={
                "kind": "brand_switch",
                "data": {
                    "brand_name": "さくら薬局",
                    "effective_date": "2026-02-01",
                    "evidence": "屋号設定",
                },
            },
        )
        b1_s2 = client.post(
            f"/api/stores/{s2}/history/updates",
            json={
                "kind": "brand_switch",
                "data": {
                    "brand_name": "たんぽぽ薬局",
                    "effective_date": "2026-02-01",
                    "evidence": "屋号設定",
                },
            },
        )
        assert b1_s1.status_code == 201
        assert b1_s2.status_code == 201
        b1_id = b1_s1.json()["id"]

        switched_brand = client.post(
            f"/api/stores/{s1}/history/updates",
            json={
                "kind": "brand_switch",
                "data": {
                    "brand_name": "あおば薬局",
                    "effective_date": "2026-04-01",
                    "evidence": "リブランド",
                },
            },
        )
        assert switched_brand.status_code == 201
        switched_brand.json()["id"]

        ended_brand = client.post(
            f"/api/stores/{s1}/history/updates",
            json={
                "kind": "brand_end",
                "valid_from": switched_brand.json()["valid_from"],
                "data": {"valid_to": "2026-06-01", "evidence": "屋号利用終了"},
            },
        )
        assert ended_brand.status_code == 201
        assert ended_brand.json()["valid_to"] == "2026-06-01"

        mar_brands = client.get(f"/api/stores/{s1}/brands", params={"as_of": "2026-03-15"})
        assert [b["brand_name"] for b in mar_brands.json()] == ["さくら薬局"]
        may_brands = client.get(f"/api/stores/{s1}/brands", params={"as_of": "2026-05-15"})
        assert [b["brand_name"] for b in may_brands.json()] == ["あおば薬局"]
        jun_brands = client.get(f"/api/stores/{s1}/brands", params={"as_of": "2026-06-01"})
        assert jun_brands.json() == []

        assert len(client.get(f"/api/stores/{s1}/brands/{b1_id}/history").json()) == 2
        other_brands = client.get(f"/api/stores/{s2}/brands", params={"as_of": "2026-05-15"})
        assert [b["brand_name"] for b in other_brands.json()] == ["たんぽぽ薬局"]

        # 3. 404・422 エラー検証
        assert client.get("/api/stores/missing/locations").status_code == 404
        assert client.get(f"/api/stores/{s1}/locations/missing/history").status_code == 404
        assert client.get(f"/api/stores/{s1}/brands/missing/history").status_code == 404
        bad_coords = client.post(
            f"/api/stores/{s1}/history/updates",
            json={"kind": "location_record", "data": {"address": "東京都", "latitude": 35.0}},
        )
        assert bad_coords.status_code == 422


def test_store_locations_and_brands_require_vendor_auth_and_csrf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "store_loc_brand_auth.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)
    app = create_app(Settings(database_path=str(db_path)))

    with TestClient(app) as client:
        assert client.get("/api/stores/store-1/locations").status_code == 401
        assert client.get("/api/stores/store-1/brands").status_code == 401

    app.dependency_overrides[get_current_auth_principal] = _tenant_principal
    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        assert client.get("/api/stores/store-1/locations").status_code == 403
        assert client.get("/api/stores/store-1/brands").status_code == 403

    app.dependency_overrides[get_current_auth_principal] = _vendor_principal
    with TestClient(app) as client:
        assert (
            client.post("/api/stores/store-1/locations", json={"address": "東京都"}).status_code
            == 403
        )
        assert (
            client.post("/api/stores/store-1/brands", json={"brand_name": "さくら"}).status_code
            == 403
        )


def test_store_snapshot_and_lists_include_brand_and_pharmacy_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-02-1 / AC-02-2: 時点スナップショット・店舗一覧で基準日時点の屋号と薬局名を返す。"""
    db_path = tmp_path / "store_pharmacy_name.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)
    app = create_app(Settings(database_path=str(db_path)))
    app.dependency_overrides[get_current_auth_principal] = _vendor_principal

    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        corp = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "テスト法人株式会社",
                "representative_name": "代表 太郎",
                "valid_from": "2026-01-01",
                "usage_status": "active",
            },
        )
        assert corp.status_code == 201
        corp_id = corp.json()["id"]

        initial_brand = client.post(
            f"/api/corporations/{corp_id}/store-brands",
            json={"name": "ひかり薬局"},
        )
        assert initial_brand.status_code == 201

        store = client.post(
            "/api/stores",
            json={
                "brand_id": initial_brand.json()["id"],
                "corporation_id": corp_id,
                "name": "鎌倉店",
                "business_status": "open",
                "effective_from": "2026-01-01",
            },
        )
        assert store.status_code == 201
        store_id = store.json()["id"]

        snap_init = client.get(f"/api/stores/{store_id}/snapshot", params={"as_of": "2026-01-15"})
        assert snap_init.status_code == 200
        assert snap_init.json()["brand_name"] == "ひかり薬局"
        assert snap_init.json()["pharmacy_name"] == "ひかり薬局 鎌倉店"

        # 初期屋号を 2026-02-01 で終了すると、未割当の基準日では
        # brand_name=None, pharmacy_name="鎌倉店" になる。
        init_brand_id = client.get(f"/api/stores/{store_id}/brands").json()[0]["id"]
        assert (
            client.post(
                f"/api/stores/{store_id}/brands/{init_brand_id}/end",
                json={"valid_to": "2026-02-01"},
            ).status_code
            == 200
        )
        snap_before = client.get(f"/api/stores/{store_id}/snapshot", params={"as_of": "2026-02-15"})
        assert snap_before.status_code == 200
        assert snap_before.json()["brand_name"] is None
        assert snap_before.json()["pharmacy_name"] == "鎌倉店"

        # 屋号1 (2026-03-01..2026-05-01) -> 屋号2 (2026-05-01..2026-06-01)
        b1 = client.post(
            f"/api/stores/{store_id}/brands",
            json={"brand_name": "さくら薬局", "valid_from": "2026-03-01"},
        )
        assert b1.status_code == 201
        b2 = client.post(
            f"/api/stores/{store_id}/brands/switch",
            json={"brand_name": "あおば薬局", "effective_date": "2026-05-01"},
        )
        assert b2.status_code == 201
        b2_id = b2.json()["id"]
        assert (
            client.post(
                f"/api/stores/{store_id}/brands/{b2_id}/end",
                json={"valid_to": "2026-06-01"},
            ).status_code
            == 200
        )

        snap_mar = client.get(f"/api/stores/{store_id}/snapshot", params={"as_of": "2026-03-15"})
        assert snap_mar.status_code == 200
        assert snap_mar.json()["brand_name"] == "さくら薬局"
        assert snap_mar.json()["pharmacy_name"] == "さくら薬局 鎌倉店"

        snap_may = client.get(f"/api/stores/{store_id}/snapshot", params={"as_of": "2026-05-15"})
        assert snap_may.status_code == 200
        assert snap_may.json()["brand_name"] == "あおば薬局"
        assert snap_may.json()["pharmacy_name"] == "あおば薬局 鎌倉店"

        # 半開区間終端 2026-06-01 では屋号なしへ戻る
        snap_jun = client.get(f"/api/stores/{store_id}/snapshot", params={"as_of": "2026-06-01"})
        assert snap_jun.status_code == 200
        assert snap_jun.json()["brand_name"] is None
        assert snap_jun.json()["pharmacy_name"] == "鎌倉店"

        # 店舗一覧・詳細でも pharmacy_name フィールドが返る
        stores_list = client.get("/api/stores", params={"corporation_id": corp_id})
        assert stores_list.status_code == 200
        assert stores_list.json()["items"][0]["pharmacy_name"] == "鎌倉店"
