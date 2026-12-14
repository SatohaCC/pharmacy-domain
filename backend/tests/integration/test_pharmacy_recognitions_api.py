"""薬局認定の登録・更新申請・認定確認・基準日照会と認可境界の統合テスト。"""

from datetime import date
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.application.store.contracts import RegisterStoreInput
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import create_app_engine
from app.main import create_app
from tests.integration.test_staff_api import seed_staff_admins
from tests.sqlite_template import prepare_head_sqlite_db

_PASSWORD = "TenantExample123!"
_CHANGED_PASSWORD = "TenantChanged123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}

# 対応ユースケース: manage-pharmacy-recognition.md (AC-01〜AC-03)


def _login(client: TestClient, tenant_id: str, login_id: str) -> None:
    """法人ユーザーでログインする。初回はパスワード変更を済ませる。"""
    for password in (_PASSWORD, _CHANGED_PASSWORD):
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
        if response.status_code != 200:
            continue
        if response.json()["user"].get("must_change_password"):
            changed = client.post(
                "/api/auth/change-password",
                json={"current_password": password, "new_password": _CHANGED_PASSWORD},
                headers=_HEADERS,
            )
            assert changed.status_code == 200, changed.text
        return
    raise AssertionError(f"ログインできません: {tenant_id}/{login_id}")


def _setup_app(tmp_path: Path) -> tuple[FastAPI, TestClient]:
    db_path = tmp_path / "pharmacy-recognitions.db"
    prepare_head_sqlite_db(db_path)
    seed_staff_admins(str(db_path))
    app = create_app(
        Settings(
            database_path=str(db_path),
            jwt_secret_key="test-secret-key-for-pharmacy-recognitions",
        )
    )
    return app, TestClient(app)


def _register_staff(client: TestClient, login_id: str, **extra: object) -> dict:
    """法人管理者としてスタッフを登録する。"""
    response = client.post(
        "/api/tenant/staff",
        json={
            "family_name": "山田",
            "given_name": login_id,
            "login_id": login_id,
            "password": _PASSWORD,
            **extra,
        },
        headers=_HEADERS,
    )
    assert response.status_code == 201, response.text
    return response.json()


def _audit_count(db_path: str, resource_type: str) -> int:
    """包括監査ログの対象リソース件数を数える。"""
    from sqlalchemy import text as _text

    engine = create_app_engine(db_path)
    try:
        with engine.connect() as connection:
            return int(
                connection.execute(
                    _text(
                        "SELECT COUNT(*) FROM tenant_audit_logs "
                        "WHERE resource_type = :resource_type"
                    ),
                    {"resource_type": resource_type},
                ).scalar_one()
            )
    finally:
        engine.dispose()


def _register_body(
    kind: str,
    valid_from: str,
    *,
    status: str = "confirmed",
    valid_to: str | None = None,
    predecessor_id: str | None = None,
) -> dict:
    return {
        "kind": kind,
        "authority": "都道府県知事",
        "valid_from": valid_from,
        "valid_to": valid_to,
        "status": status,
        "predecessor_id": predecessor_id,
        "evidence": "認定通知書確認済み",
    }


def test_recognition_lifecycle_and_authorization(tmp_path: Path) -> None:
    """AC-01〜AC-03: 申請中と認定確認済みの分離・更新確定・重複拒否・認可境界・監査記録。"""
    app, client = _setup_app(tmp_path)
    db_path = str(tmp_path / "pharmacy-recognitions.db")
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("店舗B", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_other = app.state.store_commands.register_store(
            RegisterStoreInput("店舗C", "corp-b", effective_from=date(2025, 1, 1))
        ).id

        _login(client, "corp-a", "admin")
        _register_staff(client, "staff-1")
        _register_staff(client, "viewer-1", admin_role="corporation_viewer")
        _register_staff(client, "mgr-a", managed_store_ids=[store_a])

        base = f"/api/tenant/stores/{store_a}/pharmacy-recognitions"

        # AC-01: 地域連携薬局の認定を確認済みで登録する（認定期間は上限なし）。
        regional = client.post(
            base,
            json=_register_body("regional_partnership", "2026-04-01"),
            headers=_HEADERS,
        )
        assert regional.status_code == 201, regional.text
        regional_id = regional.json()["id"]
        assert regional.json()["status"] == "confirmed"

        # AC-01: 健康増進支援薬局は申請中として登録し、認定として有効に扱わない。
        health_pending = client.post(
            base,
            json=_register_body(
                "health_promotion_support", "2026-04-01", status="application_pending"
            ),
            headers=_HEADERS,
        )
        assert health_pending.status_code == 201, health_pending.text
        health_id = health_pending.json()["id"]
        assert health_pending.json()["status"] == "application_pending"

        effective_health = client.get(
            base, params={"as_of": "2026-05-01", "kind": "health_promotion_support"}
        )
        assert effective_health.status_code == 200, effective_health.text
        assert effective_health.json()["items"] == []

        all_items = client.get(base)
        assert all_items.status_code == 200, all_items.text
        by_id = {item["id"]: item for item in all_items.json()["items"]}
        assert by_id[health_id]["status"] == "application_pending"
        assert by_id[regional_id]["status"] == "confirmed"

        # AC-02: 確認済み同士で期間が重なる登録は409で拒否される。別区分は登録できる。
        duplicate = client.post(
            base,
            json=_register_body("regional_partnership", "2027-04-01"),
            headers=_HEADERS,
        )
        assert duplicate.status_code == 409, duplicate.text

        specialized = client.post(
            base,
            json=_register_body("specialized_medical_partnership", "2026-04-01"),
            headers=_HEADERS,
        )
        assert specialized.status_code == 201, specialized.text

        # AC-01: 更新申請を申請中で記録しても、旧認定は閉じず有効なままである。
        renewal = client.post(
            base,
            json=_register_body(
                "regional_partnership",
                "2028-04-01",
                status="application_pending",
                valid_to="2030-04-01",
                predecessor_id=regional_id,
            ),
            headers=_HEADERS,
        )
        assert renewal.status_code == 201, renewal.text
        renewal_id = renewal.json()["id"]

        before_confirm = client.get(
            base, params={"as_of": "2028-05-01", "kind": "regional_partnership"}
        )
        assert [item["id"] for item in before_confirm.json()["items"]] == [regional_id]

        # AC-01: 認定確認で更新申請が確定し、新旧の認定期間と根拠を確認できる。
        confirmed_renewal = client.post(
            f"{base}/{renewal_id}/confirm",
            json={"evidence": "更新認定通知書確認済み"},
            headers=_HEADERS,
        )
        assert confirmed_renewal.status_code == 200, confirmed_renewal.text
        assert confirmed_renewal.json()["status"] == "confirmed"
        assert confirmed_renewal.json()["predecessor_id"] == regional_id

        old_after = client.get(f"{base}/{regional_id}")
        assert old_after.status_code == 200, old_after.text
        assert old_after.json()["valid_to"] == "2028-04-01"

        in_old_period = client.get(
            base, params={"as_of": "2027-06-01", "kind": "regional_partnership"}
        )
        assert [item["id"] for item in in_old_period.json()["items"]] == [regional_id]
        in_new_period = client.get(
            base, params={"as_of": "2028-05-01", "kind": "regional_partnership"}
        )
        assert [item["id"] for item in in_new_period.json()["items"]] == [renewal_id]
        assert in_new_period.json()["items"][0]["authority"] == "都道府県知事"

        # 確定済みの再確定は409で拒否される。
        reconfirm = client.post(f"{base}/{renewal_id}/confirm", json={}, headers=_HEADERS)
        assert reconfirm.status_code == 409, reconfirm.text

        # 更新: 認定機関と根拠メモを改訂として追記できる。
        updated = client.patch(
            f"{base}/{renewal_id}",
            json={
                "authority": "都道府県知事（更新）",
                "valid_from": "2028-04-01",
                "valid_to": "2030-04-01",
                "status": "confirmed",
                "evidence": "認定通知書（更新版）確認済み",
            },
            headers=_HEADERS,
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["authority"] == "都道府県知事（更新）"

        # AC-03: 他法人の店舗への登録・参照は404で遮断される。
        other_base = f"/api/tenant/stores/{store_other}/pharmacy-recognitions"
        cross_post = client.post(
            other_base,
            json=_register_body("regional_partnership", "2026-04-01"),
            headers=_HEADERS,
        )
        assert cross_post.status_code == 404, cross_post.text
        assert client.get(other_base).status_code == 404
        assert client.get(f"{other_base}/{regional_id}").status_code == 404

        # 監査ログに登録・認定確認・更新の記録が残る。
        assert _audit_count(db_path, "pharmacy_recognition") >= 5

        # 一般スタッフは参照も更新も拒否される。
        _login(client, "corp-a", "staff-1")
        assert client.get(base).status_code == 403
        assert (
            client.post(
                base,
                json=_register_body("other", "2026-04-01"),
                headers=_HEADERS,
            ).status_code
            == 403
        )

        # 閲覧者は参照できるが、登録・認定確認はできない。
        _login(client, "corp-a", "viewer-1")
        assert client.get(base).status_code == 200
        assert (
            client.post(
                base,
                json=_register_body("other", "2026-04-01"),
                headers=_HEADERS,
            ).status_code
            == 403
        )
        assert (
            client.post(f"{base}/{health_id}/confirm", json={}, headers=_HEADERS).status_code == 403
        )

        # 担当店舗の店舗管理者は自店舗を登録・認定確認できる。権限外店舗は拒否される。
        _login(client, "corp-a", "mgr-a")
        mgr_pending = client.post(
            f"{base}/store-admin",
            json=_register_body("other", "2026-04-01", status="application_pending"),
            headers=_HEADERS,
        )
        assert mgr_pending.status_code == 201, mgr_pending.text
        mgr_confirm = client.post(
            f"{base}/store-admin/{mgr_pending.json()['id']}/confirm",
            json={},
            headers=_HEADERS,
        )
        assert mgr_confirm.status_code == 200, mgr_confirm.text
        assert mgr_confirm.json()["status"] == "confirmed"

        other_store = client.post(
            f"/api/tenant/stores/{store_b}/pharmacy-recognitions/store-admin",
            json=_register_body("other", "2026-04-01"),
            headers=_HEADERS,
        )
        assert other_store.status_code == 403

        mgr_get = client.get(f"{base}/{regional_id}")
        assert mgr_get.status_code == 200, mgr_get.text

        # 別法人の管理者からは存在自体が見えない。
        _login(client, "corp-b", "admin")
        assert client.get(f"{base}/{regional_id}").status_code == 404
