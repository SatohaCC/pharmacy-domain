"""資格更新・研修・地域活動実績 API の統合テスト。"""

from datetime import date
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.application.store.contracts import RegisterStoreInput
from app.infrastructure.config import Settings
from app.main import create_app
from tests.integration.test_staff_api import seed_staff_admins
from tests.sqlite_template import prepare_head_sqlite_db

_PASSWORD = "TenantExample123!"
_CHANGED_PASSWORD = "TenantChanged123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


def _login(client: TestClient, tenant_id: str, login_id: str, password: str = _PASSWORD) -> None:
    response = client.post(
        "/api/auth/login",
        json={
            "scope_type": "tenant",
            "tenant_id": tenant_id,
            "login_id": login_id,
            "password": password,
        },
        headers=_HEADERS,
    )
    if response.status_code != 200 and password == _PASSWORD:
        response = client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "tenant_id": tenant_id,
                "login_id": login_id,
                "password": _CHANGED_PASSWORD,
            },
            headers=_HEADERS,
        )
    assert response.status_code == 200, response.text
    if response.json()["user"].get("must_change_password"):
        changed = client.post(
            "/api/auth/change-password",
            json={"current_password": password, "new_password": _CHANGED_PASSWORD},
            headers=_HEADERS,
        )
        assert changed.status_code == 200, changed.text


def _setup_app(tmp_path: Path) -> tuple[FastAPI, TestClient]:
    db_path = tmp_path / "prof_dev.db"
    prepare_head_sqlite_db(db_path)
    seed_staff_admins(str(db_path))
    app = create_app(
        Settings(
            database_path=str(db_path),
            jwt_secret_key="test-secret-key-for-prof-dev-at-least-32-bytes",
        )
    )
    return app, TestClient(app)


def test_professional_development_lifecycle_and_authorization(tmp_path: Path) -> None:
    app, client = _setup_app(tmp_path)
    with client:
        stores = app.state.store_commands
        store_a_id = stores.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_b_id = stores.register_store(
            RegisterStoreInput("店舗B", "corp-a", effective_from=date(2025, 1, 1))
        ).id

        _login(client, "corp-a", "admin")

        # スタッフ1（店舗A配属・一般）、スタッフ2（店舗B配属・一般）、店舗管理者A、店舗管理者Bを登録
        s1_res = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "佐藤",
                "given_name": "太郎",
                "login_id": "staff-1",
                "password": _PASSWORD,
            },
            headers=_HEADERS,
        )
        assert s1_res.status_code == 201, s1_res.text
        staff1_id = s1_res.json()["id"]

        s2_res = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "鈴木",
                "given_name": "花子",
                "login_id": "staff-2",
                "password": _PASSWORD,
            },
            headers=_HEADERS,
        )
        assert s2_res.status_code == 201, s2_res.text
        staff2_id = s2_res.json()["id"]

        mgr_a_res = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "田中",
                "given_name": "管理A",
                "login_id": "mgr-a",
                "password": _PASSWORD,
                "managed_store_ids": [store_a_id],
            },
            headers=_HEADERS,
        )
        assert mgr_a_res.status_code == 201, mgr_a_res.text
        mgr_a_staff_id = mgr_a_res.json()["id"]

        rel_mgr_a = client.post(
            f"/api/tenant/staff/{mgr_a_staff_id}/relations",
            json={
                "kind": "assignment",
                "store_id": store_a_id,
                "category": "regular",
                "valid_from": "2025-01-01",
            },
            headers=_HEADERS,
        )
        assert rel_mgr_a.status_code == 201, rel_mgr_a.text

        mgr_b_res = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "高橋",
                "given_name": "管理B",
                "login_id": "mgr-b",
                "password": _PASSWORD,
                "managed_store_ids": [store_b_id],
            },
            headers=_HEADERS,
        )
        assert mgr_b_res.status_code == 201, mgr_b_res.text

        # 配属登録（スタッフ1 → 店舗A、スタッフ2 → 店舗B）
        rel1 = client.post(
            f"/api/tenant/staff/{staff1_id}/relations",
            json={
                "kind": "assignment",
                "store_id": store_a_id,
                "category": "regular",
                "valid_from": "2025-01-01",
            },
            headers=_HEADERS,
        )
        assert rel1.status_code == 201, rel1.text

        rel2 = client.post(
            f"/api/tenant/staff/{staff2_id}/relations",
            json={
                "kind": "assignment",
                "store_id": store_b_id,
                "category": "regular",
                "valid_from": "2025-01-01",
            },
            headers=_HEADERS,
        )
        assert rel2.status_code == 201, rel2.text

        # アカウント本人（staff-1）でログインし、活動実績と認定資格更新を登録
        _login(client, "corp-a", "staff-1")

        # 1. 証憑なしの地域活動（未確認）
        act_res = client.post(
            "/api/tenant/me/professional-development",
            json={
                "category": "community_activity",
                "title": "地域ケア会議参加",
                "organizer": "市区町村薬剤師会",
                "occurred_on": "2026-03-10",
                "valid_from": "2026-03-10",
                "valid_to": "2027-03-10",
                "evaluation_framework": "地域支援体制加算",
                "evidence_reference": None,
            },
            headers=_HEADERS,
        )
        assert act_res.status_code == 201, act_res.text
        act_id = act_res.json()["id"]
        assert act_res.json()["verification_status"] == "unverified"

        # 2. 証憑ありの認定資格更新（初期状態は未確認）
        cert_res = client.post(
            "/api/tenant/me/professional-development",
            json={
                "category": "certification_renewal",
                "title": "認定薬剤師更新",
                "organizer": "日本薬剤師研修センター",
                "occurred_on": "2026-04-01",
                "valid_from": "2026-04-01",
                "valid_to": "2029-04-01",
                "evaluation_framework": "かかりつけ薬剤師",
                "evidence_reference": "CERT-2026-001",
            },
            headers=_HEADERS,
        )
        assert cert_res.status_code == 201, cert_res.text
        cert_id = cert_res.json()["id"]
        assert cert_res.json()["verification_status"] == "unverified"

        # 本人が自分で確認済みにしようとすると拒否される（403）
        self_verify = client.post(
            f"/api/tenant/staff/{staff1_id}/professional-development/{cert_id}/verify",
            json={"verification_status": "verified"},
            headers=_HEADERS,
        )
        assert self_verify.status_code == 403

        # 本人が他スタッフ（staff-2）の実績を参照・登録しようとすると拒否される（403）
        other_list = client.get(f"/api/tenant/staff/{staff2_id}/professional-development")
        assert other_list.status_code == 403
        other_create = client.post(
            f"/api/tenant/staff/{staff2_id}/professional-development",
            json={
                "category": "training",
                "title": "不正登録",
                "organizer": "外部",
                "occurred_on": "2026-04-01",
                "valid_from": "2026-04-01",
                "valid_to": None,
                "evaluation_framework": "その他",
                "evidence_reference": None,
            },
            headers=_HEADERS,
        )
        assert other_create.status_code == 403

        # 権限外店舗（店舗B）の店舗管理者（mgr-b）が staff-1 にアクセスすると拒否される（403）
        _login(client, "corp-a", "mgr-b")
        unauthorized_store_mgr_list = client.get(
            f"/api/tenant/staff/{staff1_id}/professional-development"
        )
        assert unauthorized_store_mgr_list.status_code == 403
        unauthorized_store_mgr_verify = client.post(
            f"/api/tenant/staff/{staff1_id}/professional-development/{cert_id}/verify",
            json={"verification_status": "verified"},
            headers=_HEADERS,
        )
        assert unauthorized_store_mgr_verify.status_code == 403

        # 担当店舗（店舗A）の店舗管理者（mgr-a）は参照・確認が可能
        _login(client, "corp-a", "mgr-a")
        mgr_a_list = client.get(f"/api/tenant/staff/{staff1_id}/professional-development")
        assert mgr_a_list.status_code == 200
        assert len(mgr_a_list.json()) == 2

        # 証憑なし（act_id）を確認済みにしようとすると 422 で拒否される
        verify_without_evidence = client.post(
            f"/api/tenant/staff/{staff1_id}/professional-development/{act_id}/verify",
            json={"verification_status": "verified"},
            headers=_HEADERS,
        )
        assert verify_without_evidence.status_code == 422

        # 証憑あり（cert_id）を確認済みに更新できる
        verify_ok = client.post(
            f"/api/tenant/staff/{staff1_id}/professional-development/{cert_id}/verify",
            json={"verification_status": "verified", "verification_note": "原本確認済み"},
            headers=_HEADERS,
        )
        assert verify_ok.status_code == 200, verify_ok.text
        assert verify_ok.json()["verification_status"] == "verified"
        assert verify_ok.json()["verification_note"] == "原本確認済み"

        # 店舗管理者であっても自分自身の実績は確認操作（自己承認）できない（403）
        mgr_self_reg = client.post(
            "/api/tenant/me/professional-development",
            json={
                "category": "training",
                "title": "管理者研修",
                "organizer": "薬剤師会",
                "occurred_on": "2026-04-05",
                "valid_from": "2026-04-05",
                "valid_to": None,
                "evaluation_framework": "地域支援体制加算",
                "evidence_reference": "MGR-CERT-1",
            },
            headers=_HEADERS,
        )
        assert mgr_self_reg.status_code == 201, mgr_self_reg.text
        mgr_self_id = mgr_self_reg.json()["id"]
        mgr_self_verify = client.post(
            f"/api/tenant/staff/{mgr_a_staff_id}/professional-development/{mgr_self_id}/verify",
            json={"verification_status": "verified"},
            headers=_HEADERS,
        )
        assert mgr_self_verify.status_code == 403

        # 確認済みレコードを本人が訂正すると未確認状態（unverified）へリセットされる
        _login(client, "corp-a", "staff-1")
        corrected = client.put(
            f"/api/tenant/me/professional-development/{cert_id}",
            json={
                "category": "certification_renewal",
                "title": "認定薬剤師更新（訂正）",
                "organizer": "日本薬剤師研修センター",
                "occurred_on": "2026-04-01",
                "valid_from": "2026-04-01",
                "valid_to": "2029-04-01",
                "evaluation_framework": "かかりつけ薬剤師",
                "evidence_reference": "CERT-2026-002",
            },
            headers=_HEADERS,
        )
        assert corrected.status_code == 200, corrected.text
        assert corrected.json()["verification_status"] == "unverified"
        assert corrected.json()["verified_by"] is None
        assert corrected.json()["verified_at"] is None
        assert corrected.json()["verification_note"] is None

        # 再確認前なので verified_only からは除外される
        _login(client, "corp-a", "mgr-a")
        after_correct_verified = client.get(
            f"/api/tenant/staff/{staff1_id}/professional-development?verified_only=true"
        )
        assert after_correct_verified.status_code == 200
        assert after_correct_verified.json() == []

        # 再度確認済みに戻して以降の検証を継続
        re_verify = client.post(
            f"/api/tenant/staff/{staff1_id}/professional-development/{cert_id}/verify",
            json={"verification_status": "verified", "verification_note": "訂正後再確認"},
            headers=_HEADERS,
        )
        assert re_verify.status_code == 200, re_verify.text

        # 種別・確認状態・verified_only で区別して取得でき、未確認実績は verified_only に含まれない
        verified_only = client.get(
            f"/api/tenant/staff/{staff1_id}/professional-development?verified_only=true"
        )
        assert verified_only.status_code == 200
        assert [row["id"] for row in verified_only.json()] == [cert_id]

        only_community = client.get(
            f"/api/tenant/staff/{staff1_id}/professional-development?category=community_activity"
        )
        assert only_community.status_code == 200
        assert [row["id"] for row in only_community.json()] == [act_id]
        assert only_community.json()[0]["verification_status"] == "unverified"

        # 別法人の管理者からは 404 でアクセス拒否される
        _login(client, "corp-b", "admin")
        cross_tenant = client.get(f"/api/tenant/staff/{staff1_id}/professional-development")
        assert cross_tenant.status_code == 404
