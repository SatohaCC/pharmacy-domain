"""法人 API の CRUD・バリデーション・認可・CSRF 統合テスト。"""

import io
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.application.auth.contracts import AuthPrincipal
from app.cli.bootstrap_vendor_admin import main as cli_main
from app.infrastructure.clock import SystemClock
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


def _seed_vendor_admin(db_path: Path) -> None:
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
                    "VALUES ('vendor-admin-1', 'admin@vendor.example.com', NULL, "
                    "'システム管理者', 'vendor', NULL, 'active', 'x', "
                    "'2025-01-01T00:00:00+00:00', '2025-01-01T00:00:00+00:00', 0)"
                )
            )
    finally:
        engine.dispose()


def test_corporations_api_crud_and_validation_flow(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "api.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)
    _seed_vendor_admin(db_path)
    app = create_app(Settings(database_path=str(db_path)))
    app.dependency_overrides[get_current_auth_principal] = _vendor_principal

    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        full_width_number = "１２３４５６７８９０１２３"
        invalid_number_create = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "法人番号の検証",
                "representative_name": "代表太郎",
                "corporate_number": full_width_number,
            },
        )
        assert invalid_number_create.status_code == 422
        assert invalid_number_create.json()["code"] == "VALIDATION_ERROR"

        # 不正な空白名は 422。
        invalid_create = client.post(
            "/api/corporations",
            json={"category": "corporation", "name": "   ", "representative_name": "代表太郎"},
        )
        assert invalid_create.status_code == 422
        assert invalid_create.json()["code"] == "VALIDATION_ERROR"

        # 代表者名（開設者氏名）が未指定・空白のみは 422。
        missing_rep_create = client.post(
            "/api/corporations",
            json={"category": "corporation", "name": "代表者なし法人"},
        )
        assert missing_rep_create.status_code == 422
        blank_rep_create = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "代表者空白法人",
                "representative_name": "   ",
            },
        )
        assert blank_rep_create.status_code == 422
        assert blank_rep_create.json()["code"] == "VALIDATION_ERROR"

        # 個人区分への法人番号指定は 422。
        invalid_individual = client.post(
            "/api/corporations",
            json={
                "category": "individual",
                "name": "山田太郎",
                "representative_name": "山田太郎",
                "corporate_number": "1234567890123",
            },
        )
        assert invalid_individual.status_code == 422

        # 法人登録。
        created_res = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "株式会社さくら薬局",
                "representative_name": "佐藤 一郎",
                "corporate_number": "1234567890123",
                "address": "東京都新宿区1-2-3",
            },
        )
        assert created_res.status_code == 201
        created = created_res.json()
        corp_id = created["id"]
        assert created["category"] == "corporation"
        assert created["status"] == "active"
        assert created["representative_name"] == "佐藤 一郎"

        invalid_number_patch = client.patch(
            f"/api/corporations/{corp_id}", json={"corporate_number": full_width_number}
        )
        assert invalid_number_patch.status_code == 422
        assert invalid_number_patch.json()["code"] == "VALIDATION_ERROR"

        # 同じ法人番号の重複登録は 409。
        dup_res = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "別名法人",
                "representative_name": "別代表",
                "corporate_number": "1234567890123",
            },
        )
        assert dup_res.status_code == 409
        assert dup_res.json()["code"] == "DUPLICATE_CORPORATE_NUMBER"

        # 一覧・詳細取得（法人名・代表者名の両方で検索できる）。
        list_res = client.get("/api/corporations", params={"q": "さくら"})
        assert list_res.status_code == 200
        assert list_res.json()["total"] == 1

        rep_list_res = client.get("/api/corporations", params={"q": "佐藤 一郎"})
        assert rep_list_res.status_code == 200
        assert rep_list_res.json()["total"] == 1

        get_res = client.get(f"/api/corporations/{corp_id}")
        assert get_res.status_code == 200
        assert get_res.json()["name"] == "株式会社さくら薬局"
        assert get_res.json()["representative_name"] == "佐藤 一郎"
        assert get_res.json()["corporate_number"] == "1234567890123"

        # 空の PATCH は 400。
        empty_patch = client.patch(f"/api/corporations/{corp_id}", json={})
        assert empty_patch.status_code == 400
        assert empty_patch.json()["code"] == "EMPTY_UPDATE"

        # name / representative_name に null は 400。
        null_patch = client.patch(f"/api/corporations/{corp_id}", json={"name": None})
        assert null_patch.status_code == 400
        assert null_patch.json()["code"] == "INVALID_UPDATE"
        null_rep_patch = client.patch(
            f"/api/corporations/{corp_id}", json={"representative_name": None}
        )
        assert null_rep_patch.status_code == 400
        assert null_rep_patch.json()["code"] == "INVALID_UPDATE"

        # 代表者名の更新・空文字拒否。
        blank_rep_patch = client.patch(
            f"/api/corporations/{corp_id}", json={"representative_name": "  "}
        )
        assert blank_rep_patch.status_code == 422
        rep_patch = client.patch(
            f"/api/corporations/{corp_id}", json={"representative_name": "高橋 次郎"}
        )
        assert rep_patch.status_code == 200
        assert rep_patch.json()["representative_name"] == "高橋 次郎"

        # 基本情報更新（自法人番号維持・所在地空文字クリア・address=null 拒否）。
        patch_res = client.patch(
            f"/api/corporations/{corp_id}",
            json={"address": "東京都渋谷区4-5-6", "corporate_number": "1234567890123"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["address"] == "東京都渋谷区4-5-6"
        assert patch_res.json()["corporate_number"] == "1234567890123"

        clear_addr_res = client.patch(f"/api/corporations/{corp_id}", json={"address": ""})
        assert clear_addr_res.status_code == 200
        assert clear_addr_res.json()["address"] == ""

        null_addr_res = client.patch(f"/api/corporations/{corp_id}", json={"address": None})
        assert null_addr_res.status_code == 400
        assert null_addr_res.json()["code"] == "INVALID_UPDATE"

        # corporate_number=null で法人番号をクリアできる。
        clear_num_res = client.patch(
            f"/api/corporations/{corp_id}",
            json={"corporate_number": None},
        )
        assert clear_num_res.status_code == 200
        assert clear_num_res.json()["corporate_number"] is None

        # 別法人が使用中の法人番号への更新は 409。
        other_res = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "株式会社別法人",
                "representative_name": "別法人代表",
                "corporate_number": "9999999999999",
            },
        )
        assert other_res.status_code == 201
        dup_patch_res = client.patch(
            f"/api/corporations/{corp_id}",
            json={"corporate_number": "9999999999999"},
        )
        assert dup_patch_res.status_code == 409
        assert dup_patch_res.json()["code"] == "DUPLICATE_CORPORATE_NUMBER"

        # 汎用ステータスAPIからの merged_out / active 遷移は 422 で拒否される。
        for invalid_status in ("merged_out", "active"):
            rejected = client.patch(
                f"/api/corporations/{corp_id}/status",
                json={"status": invalid_status},
            )
            assert rejected.status_code == 422

        # 存続状態変更（合併消滅は専用 /merge 経由で実行）。
        status_res = client.post(
            f"/api/corporations/{corp_id}/merge",
            json={
                "surviving_corporation_id": other_res.json()["id"],
                "effective_date": created["valid_from"],
                "evidence": "吸収合併契約",
            },
        )
        assert status_res.status_code == 200
        assert status_res.json()["status"] == "merged_out"

        # 合併消滅後の基本情報更新は 400。
        update_after_merge = client.patch(
            f"/api/corporations/{corp_id}",
            json={"name": "消滅後変更"},
        )
        assert update_after_merge.status_code == 400
        assert update_after_merge.json()["code"] == "INVALID_UPDATE"

        # 合併消滅後の過去履歴訂正でも他法人の法人番号との重複は 409 拒否される。
        dup_history_res = client.patch(
            f"/api/corporations/{corp_id}/history",
            json={
                "as_of": created["valid_from"],
                "corporate_number": "9999999999999",
                "evidence": "重複法人番号の訂正検証",
            },
        )
        assert dup_history_res.status_code == 409
        assert dup_history_res.json()["code"] == "DUPLICATE_CORPORATE_NUMBER"


def test_corporations_and_relations_require_vendor_auth_and_csrf(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    db_path = tmp_path / "corp_auth.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)

    monkeypatch.setattr("sys.stdin", io.StringIO("VendorAdmin123!\n"))
    assert (
        cli_main(
            [
                "--email",
                "admin@vendor.example.com",
                "--name",
                "初期管理者",
                "--password-stdin",
            ]
        )
        == 0
    )

    app = create_app(Settings(database_path=str(db_path)))

    with TestClient(app) as client:
        # 1. 未認証時は GET / POST ともに 401 UNAUTHORIZED
        unauth_list = client.get("/api/corporations")
        assert unauth_list.status_code == 401
        assert unauth_list.json()["code"] == "UNAUTHORIZED"

        unauth_create = client.post(
            "/api/corporations",
            headers={"X-Requested-With": "XMLHttpRequest"},
            json={
                "category": "corporation",
                "name": "未認証法人",
                "representative_name": "未認証代表",
            },
        )
        assert unauth_create.status_code == 401
        assert unauth_create.json()["code"] == "UNAUTHORIZED"

        unauth_relations = client.get("/api/corporate-relations")
        assert unauth_relations.status_code == 401
        assert unauth_relations.json()["code"] == "UNAUTHORIZED"

        # 2. vendor_admin でログインし、vendor_member を発行する
        login_res = client.post(
            "/api/auth/login",
            json={"email": "admin@vendor.example.com", "password": "VendorAdmin123!"},
        )
        assert login_res.status_code == 200

        # CSRF ヘッダーなしの POST /api/corporations は 403 CSRF_VALIDATION_FAILED
        no_csrf = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "CSRFなし法人",
                "representative_name": "CSRFなし代表",
            },
        )
        assert no_csrf.status_code == 403
        assert no_csrf.json()["code"] == "CSRF_VALIDATION_FAILED"

        member_res = client.post(
            "/api/vendor/users",
            headers={"X-Requested-With": "XMLHttpRequest"},
            json={
                "email": "member@vendor.example.com",
                "display_name": "一般社員",
                "roles": ["vendor_member"],
                "password": "VendorMember123!",
            },
        )
        assert member_res.status_code == 201

        # 3. vendor_member でログインしても法人の登録・参照・更新がすべて実行できる
        client.post("/api/auth/logout", headers={"X-Requested-With": "XMLHttpRequest"})
        member_login = client.post(
            "/api/auth/login",
            json={"email": "member@vendor.example.com", "password": "VendorMember123!"},
        )
        assert member_login.status_code == 200
        assert (
            client.post(
                "/api/auth/change-password",
                headers={"X-Requested-With": "XMLHttpRequest"},
                json={
                    "current_password": "VendorMember123!",
                    "new_password": "VendorMember123!Changed",
                },
            ).status_code
            == 200
        )

        created_corp = client.post(
            "/api/corporations",
            headers={"X-Requested-With": "XMLHttpRequest"},
            json={
                "category": "corporation",
                "name": "株式会社あおぞら薬局",
                "representative_name": "あおぞら代表",
                "corporate_number": "1111222233334",
                "address": "東京都千代田区1-1",
                "usage_status": "active",
            },
        )
        assert created_corp.status_code == 201
        corp_id = created_corp.json()["id"]

        assert client.get("/api/corporations").status_code == 200
        assert client.get(f"/api/corporations/{corp_id}").status_code == 200

        patched_corp = client.patch(
            f"/api/corporations/{corp_id}",
            headers={"X-Requested-With": "XMLHttpRequest"},
            json={"address": "東京都千代田区2-2"},
        )
        assert patched_corp.status_code == 200
        assert patched_corp.json()["address"] == "東京都千代田区2-2"

        # 4. 薬局テナント所属ユーザー（tenant_admin）でログインした場合は 403 INSUFFICIENT_ROLE
        client.post("/api/auth/logout", headers={"X-Requested-With": "XMLHttpRequest"})
        with sqlite3.connect(db_path) as conn:
            conn.execute(
                """
                INSERT INTO auth_users (
                    id, email, login_id, display_name, affiliation_type, tenant_id,
                    status, password_hash, created_at, updated_at
                )
                SELECT 'tenant-user-1', NULL, 'admin@pharmacy.example.com', '薬局管理者',
                       'tenant', ?, status, password_hash, created_at, updated_at
                FROM auth_users WHERE email = 'admin@vendor.example.com'
                """,
                (corp_id,),
            )
            conn.execute(
                """
                INSERT INTO auth_role_assignments (
                    id, user_id, role, scope_type, tenant_id,
                    valid_from, valid_to, revoked_at, granted_by, granted_at
                )
                VALUES (
                    'ra-tenant-1', 'tenant-user-1', 'tenant_admin', 'tenant', ?,
                    '2025-01-01T00:00:00+00:00', NULL, NULL, NULL, '2025-01-01T00:00:00+00:00'
                )
                """,
                (corp_id,),
            )

        tenant_login = client.post(
            "/api/auth/login",
            json={
                "login_id": "admin@pharmacy.example.com",
                "password": "VendorAdmin123!",
                "scope_type": "tenant",
                "tenant_id": corp_id,
            },
        )
        assert tenant_login.status_code == 200

        forbidden_get = client.get("/api/corporations")
        assert forbidden_get.status_code == 403
        assert forbidden_get.json()["code"] == "INSUFFICIENT_ROLE"

        forbidden_post = client.post(
            "/api/corporations",
            headers={"X-Requested-With": "XMLHttpRequest"},
            json={
                "category": "corporation",
                "name": "テナントからの不正登録",
                "representative_name": "不正代表",
            },
        )
        assert forbidden_post.status_code == 403
        assert forbidden_post.json()["code"] == "INSUFFICIENT_ROLE"


def test_corporation_key_normalization_uniqueness_and_uuid_pk(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """TC-02: 法人Keyの小文字正規化・重複拒否・UUID PK維持・不正形式拒否を検証する。"""
    db_path = tmp_path / "corp_key_tc02.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)
    app = create_app(Settings(database_path=str(db_path), jwt_secret_key="x" * 32))
    app.dependency_overrides[get_current_auth_principal] = _vendor_principal

    with TestClient(app) as client:
        created = client.post(
            "/api/corporations",
            headers={"X-Requested-With": "XMLHttpRequest"},
            json={
                "category": "corporation",
                "corporation_key": "a7k3p9",
                "name": "法人Key検証薬局",
                "representative_name": "代表 太郎",
            },
        )
        assert created.status_code == 201, created.text
        body = created.json()
        assert body["corporation_key"] == "A7K3P9"
        # 内部PKはUUID形式を維持する。
        parsed_uuid = uuid.UUID(body["id"])
        assert parsed_uuid.version == 4

        # 大文字小文字違いの同一Keyは重複エラー（409）で拒否される。
        duplicate = client.post(
            "/api/corporations",
            headers={"X-Requested-With": "XMLHttpRequest"},
            json={
                "category": "corporation",
                "corporation_key": "A7K3P9",
                "name": "別法人",
                "representative_name": "別代表",
            },
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["code"] == "DUPLICATE_CORPORATION_KEY"

        # 6文字以外の不正形式は422で拒否される。
        invalid = client.post(
            "/api/corporations",
            headers={"X-Requested-With": "XMLHttpRequest"},
            json={
                "category": "corporation",
                "corporation_key": "SHORT",
                "name": "不正Key薬局",
                "representative_name": "代表",
            },
        )
        assert invalid.status_code == 422


def test_change_usage_status_records_history_and_recorded_by(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-04-2 / TC-02: PATCH /usage-status の変更履歴と recorded_by が記録される。"""
    # 利用状態の変更日は日本時間の当日なので、期間限定法人の有効期間内に固定する。
    now = datetime(2026, 6, 1, tzinfo=UTC)
    monkeypatch.setattr(SystemClock, "now", lambda _clock: now)
    db_path = tmp_path / "corp_usage_history.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)
    app = create_app(Settings(database_path=str(db_path)))
    app.dependency_overrides[get_current_auth_principal] = _vendor_principal

    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        corp_res = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "履歴検証薬局",
                "representative_name": "履歴 太郎",
                "usage_status": "not_started",
            },
        )
        assert corp_res.status_code == 201
        corp_id = corp_res.json()["id"]

        patch_res = client.patch(
            f"/api/corporations/{corp_id}/usage-status",
            json={"usage_status": "active"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["usage_status"] == "active"

        history_res = client.get(f"/api/corporations/{corp_id}/history")
        assert history_res.status_code == 200
        items = history_res.json()
        assert len(items) == 2
        assert items[-1]["kind"] == "usage_status"
        assert items[-1]["corporation"]["usage_status"] == "active"
        assert items[-1]["recorded_by"] == "vendor-admin-1"

        # valid_to を持つ法人でも利用状態変更時に終了日境界が保持されること
        bounded_res = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "期間限定薬局",
                "representative_name": "期間 太郎",
                "valid_from": "2026-01-01",
                "valid_to": "2027-01-01",
                "usage_status": "not_started",
            },
        )
        assert bounded_res.status_code == 201
        bounded_id = bounded_res.json()["id"]

        bounded_patch = client.patch(
            f"/api/corporations/{bounded_id}/usage-status",
            json={"usage_status": "active"},
        )
        assert bounded_patch.status_code == 200
        bounded_history = client.get(f"/api/corporations/{bounded_id}/history").json()
        assert bounded_history[-1]["kind"] == "usage_status"
        assert bounded_history[-1]["valid_to"] == "2027-01-01"
        assert (
            client.get(
                f"/api/corporations/{bounded_id}",
                params={"as_of": "2027-02-01"},
            ).status_code
            == 404
        )


def test_vendor_member_cannot_execute_high_risk_corporate_mutations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-12-1 / TC-01: vendor_member は重要書き込み操作で 403 拒否され状態が変わらない。"""
    db_path = tmp_path / "corp_vendor_rbac.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)
    app = create_app(Settings(database_path=str(db_path)))

    current_role: dict[str, tuple[str, ...]] = {"roles": ("vendor_admin",)}

    def _principal() -> AuthPrincipal:
        return AuthPrincipal(
            user_id="vendor-user-1",
            email="user@vendor.example.com",
            display_name="ベンダー担当者",
            scope_type="vendor",
            tenant_id=None,
            roles=current_role["roles"],  # type: ignore[arg-type]
        )

    app.dependency_overrides[get_current_auth_principal] = _principal

    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        corp_a = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "A薬局株式会社",
                "representative_name": "代表A",
                "valid_from": "2026-01-01",
                "usage_status": "not_started",
            },
        ).json()["id"]
        corp_b = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "B薬局株式会社",
                "representative_name": "代表B",
                "valid_from": "2026-01-01",
                "usage_status": "not_started",
            },
        ).json()["id"]
        rel_res = client.post(
            "/api/corporate-relations",
            json={
                "source_corporation_id": corp_a,
                "target_corporation_id": corp_b,
                "relation_type": "parent_child",
                "valid_from": "2026-01-01",
                "evidence": "初期契約書",
            },
        )
        assert rel_res.status_code == 201
        rel_id = rel_res.json()["id"]

        # vendor_member へ切り替え
        current_role["roles"] = ("vendor_member",)

        # 通常の基本情報更新は実行可能
        basic_patch = client.patch(
            f"/api/corporations/{corp_a}",
            json={"address": "東京都港区1-1"},
        )
        assert basic_patch.status_code == 200

        # 重要操作はすべて 403 VENDOR_ADMIN_REQUIRED
        forbidden_calls = [
            client.patch(
                f"/api/corporations/{corp_a}/status",
                json={
                    "status": "dissolved",
                    "effective_date": "2026-06-01",
                    "evidence": "解散登記",
                },
            ),
            client.patch(
                f"/api/corporations/{corp_a}/usage-status",
                json={"usage_status": "active"},
            ),
            client.patch(
                f"/api/corporations/{corp_a}/history",
                json={"as_of": "2026-01-15", "evidence": "訂正", "name": "改名薬局"},
            ),
            client.post(
                f"/api/corporations/{corp_a}/merge",
                json={
                    "surviving_corporation_id": corp_b,
                    "effective_date": "2026-06-01",
                    "evidence": "合併契約",
                },
            ),
            client.post(
                "/api/corporate-relations",
                json={
                    "source_corporation_id": corp_a,
                    "target_corporation_id": corp_b,
                    "relation_type": "affiliate",
                    "valid_from": "2026-02-01",
                    "evidence": "提携",
                },
            ),
            client.patch(
                f"/api/corporate-relations/{rel_id}",
                json={"evidence": "無権限訂正"},
            ),
            client.post(
                f"/api/corporate-relations/{rel_id}/end",
                json={"valid_to": "2026-12-31", "evidence": "無権限終了"},
            ),
        ]
        for res in forbidden_calls:
            assert res.status_code == 403
            assert res.json()["code"] == "VENDOR_ADMIN_REQUIRED"

        # 状態が不変であることを検証
        corp_state = client.get(f"/api/corporations/{corp_a}").json()
        assert corp_state["name"] == "A薬局株式会社"
        assert corp_state["status"] == "active"
        assert corp_state["usage_status"] == "not_started"
        rels = client.get("/api/corporate-relations").json()
        assert rels["total"] == 1
        assert rels["items"][0]["evidence"] == "初期契約書"
        assert rels["items"][0]["valid_to"] is None


def test_tenant_self_corporation_and_relations_endpoints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """AC-12-2 / TC-02: 法人管理者・法人一般者のみ自法人情報と自法人関係を取得できる。"""
    db_path = tmp_path / "corp_tenant_self.db"
    monkeypatch.setenv("DATABASE_PATH", str(db_path))
    prepare_head_sqlite_db(db_path)
    app = create_app(Settings(database_path=str(db_path)))

    principal_box: dict[str, AuthPrincipal] = {
        "current": _vendor_principal(),
    }
    app.dependency_overrides[get_current_auth_principal] = lambda: principal_box["current"]

    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        corp_a = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "自法人さくら薬局",
                "representative_name": "さくら代表",
                "address": "東京都渋谷区1-1",
                "usage_status": "active",
            },
        ).json()["id"]
        corp_b = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "親法人グループ本社",
                "representative_name": "本社代表",
                "usage_status": "active",
            },
        ).json()["id"]
        corp_c = client.post(
            "/api/corporations",
            json={
                "category": "corporation",
                "name": "無関係な他社薬局",
                "representative_name": "他社代表",
                "usage_status": "active",
            },
        ).json()["id"]

        # corp_b -> corp_a (自法人が関わる関係) と corp_b -> corp_c (他社間のみの関係)
        assert (
            client.post(
                "/api/corporate-relations",
                json={
                    "source_corporation_id": corp_b,
                    "target_corporation_id": corp_a,
                    "relation_type": "parent_child",
                    "valid_from": "2026-01-01",
                    "evidence": "グループ資本契約",
                },
            ).status_code
            == 201
        )
        assert (
            client.post(
                "/api/corporate-relations",
                json={
                    "source_corporation_id": corp_b,
                    "target_corporation_id": corp_c,
                    "relation_type": "affiliate",
                    "valid_from": "2026-01-01",
                    "evidence": "他社提携",
                },
            ).status_code
            == 201
        )

        # ベンダーユーザーはテナント専用APIを呼べない (403)
        assert client.get("/api/tenant/corporation").status_code == 403
        assert client.get("/api/tenant/corporation/relations").status_code == 403

        # 法人管理者・法人一般者は自法人と自法人関係のみ取得できる
        for role in ("tenant_admin", "tenant_viewer"):
            principal_box["current"] = AuthPrincipal(
                user_id=f"user-{role}",
                email=None,
                display_name="法人ユーザー",
                scope_type="tenant",
                tenant_id=corp_a,
                roles=(role,),
                login_id=f"{role}-01",
            )
            corp_res = client.get("/api/tenant/corporation")
            assert corp_res.status_code == 200
            assert corp_res.json()["id"] == corp_a
            assert corp_res.json()["name"] == "自法人さくら薬局"

            rel_res = client.get("/api/tenant/corporation/relations")
            assert rel_res.status_code == 200
            rel_body = rel_res.json()
            assert rel_body["total"] == 1
            item = rel_body["items"][0]
            assert item["source_corporation_id"] == corp_b
            assert item["source_corporation_name"] == "親法人グループ本社"
            assert item["target_corporation_id"] == corp_a
            assert item["target_corporation_name"] == "自法人さくら薬局"
            assert "recorded_by" not in item

            # 他法人・ベンダー用エンドポイントは 403
            assert client.get(f"/api/corporations/{corp_b}").status_code == 403
            assert client.get("/api/corporate-relations").status_code == 403

        # 店舗一般者・店舗管理者（tenant_admin/tenant_viewer なし）は 403
        principal_box["current"] = AuthPrincipal(
            user_id="store-user-1",
            email=None,
            display_name="店舗スタッフ",
            scope_type="tenant",
            tenant_id=corp_a,
            roles=(),
            login_id="staff-01",
        )
        assert client.get("/api/tenant/corporation").status_code == 403
        assert client.get("/api/tenant/corporation/relations").status_code == 403
