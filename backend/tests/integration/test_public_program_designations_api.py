"""公費負担医療・労災・介護指定の登録・更新・基準日照会と認可境界の統合テスト。"""

from datetime import date
from pathlib import Path
from typing import Any, cast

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

# 対応ユースケース: manage-public-program-designations.md (AC-01〜AC-03)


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
    db_path = tmp_path / "public-program-designations.db"
    prepare_head_sqlite_db(db_path)
    seed_staff_admins(str(db_path))
    app = create_app(
        Settings(
            database_path=str(db_path),
            jwt_secret_key="test-secret-key-for-public-program-designations",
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
    return cast(dict[Any, Any], response.json())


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


def _register_body(kind: str, number: str, valid_from: str) -> dict:
    return {
        "kind": kind,
        "number": number,
        "authority": "東京都福祉保健局",
        "valid_from": valid_from,
        "valid_to": None,
        "confirmed": True,
        "evidence": "指定書確認済み",
    }


def test_multiple_kinds_as_of_and_authorization(tmp_path: Path) -> None:
    """AC-01〜AC-03: 複数制度の登録・基準日照会・重複拒否・認可境界・監査記録。"""
    app, client = _setup_app(tmp_path)
    db_path = str(tmp_path / "public-program-designations.db")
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
        _register_staff(client, "mgr-a", managed_store_ids=[store_a])

        base = f"/api/tenant/stores/{store_a}/public-program-designations"

        # AC-01: 同じ店舗に適用期間の異なる複数制度を登録する。
        assistance = client.post(
            base,
            json=_register_body("public_assistance", "生活保護001", "2026-04-01"),
            headers=_HEADERS,
        )
        assert assistance.status_code == 201, assistance.text
        assistance_id = assistance.json()["id"]
        assert assistance.json()["kind"] == "public_assistance"

        workers = client.post(
            base,
            json=_register_body("workers_compensation", "労災002", "2026-04-01"),
            headers=_HEADERS,
        )
        assert workers.status_code == 201, workers.text

        care = client.post(
            base,
            json=_register_body("long_term_care", "介護003", "2026-05-01"),
            headers=_HEADERS,
        )
        assert care.status_code == 201, care.text

        # 同一制度で期間が重なる登録は409で拒否される（AC-02）。
        duplicate = client.post(
            base,
            json=_register_body("public_assistance", "生活保護004", "2026-06-01"),
            headers=_HEADERS,
        )
        assert duplicate.status_code == 409, duplicate.text

        # AC-01: 基準日ごとに制度別の有効な指定を確認できる。
        listed = client.get(base, params={"as_of": "2026-04-15"})
        assert listed.status_code == 200, listed.text
        kinds = {item["kind"] for item in listed.json()["items"]}
        assert kinds == {"public_assistance", "workers_compensation"}

        listed_later = client.get(base, params={"as_of": "2026-05-15"})
        kinds_later = {item["kind"] for item in listed_later.json()["items"]}
        assert kinds_later == {"public_assistance", "workers_compensation", "long_term_care"}

        # 更新: 指定番号と適用終了日を改訂として追記する。
        updated = client.patch(
            f"{base}/{assistance_id}",
            json={
                "number": "生活保護001改",
                "authority": "東京都福祉保健局",
                "valid_from": "2026-04-01",
                "valid_to": "2027-03-31",
                "confirmed": True,
            },
            headers=_HEADERS,
        )
        assert updated.status_code == 200, updated.text
        assert updated.json()["number"] == "生活保護001改"
        assert updated.json()["valid_to"] == "2027-03-31"

        after_end = client.get(base, params={"as_of": "2027-04-01", "kind": "public_assistance"})
        assert after_end.json()["items"] == []

        # 他法人の店舗への登録・参照は404で遮断される（AC-03）。
        other_base = f"/api/tenant/stores/{store_other}/public-program-designations"
        cross_post = client.post(
            other_base,
            json=_register_body("public_assistance", "001", "2026-04-01"),
            headers=_HEADERS,
        )
        assert cross_post.status_code == 404, cross_post.text
        cross_get = client.get(f"/api/tenant/stores/{store_other}/public-program-designations")
        assert cross_get.status_code == 404
        cross_one = client.get(
            f"/api/tenant/stores/{store_other}/public-program-designations/{assistance_id}"
        )
        assert cross_one.status_code == 404

        # 監査ログに登録・更新の記録が残る。
        assert _audit_count(db_path, "public_program_designation") >= 4

        # 一般スタッフは参照も更新も拒否される。
        _login(client, "corp-a", "staff-1")
        assert client.get(base).status_code == 403
        assert (
            client.post(
                base,
                json=_register_body("tuberculosis", "結核005", "2026-04-01"),
                headers=_HEADERS,
            ).status_code
            == 403
        )

        # 担当店舗の店舗管理者は自店舗を登録・更新できる。権限外店舗は拒否される。
        _login(client, "corp-a", "mgr-a")
        mgr_post = client.post(
            f"{base}/store-admin",
            json=_register_body("tuberculosis", "結核006", "2026-04-01"),
            headers=_HEADERS,
        )
        assert mgr_post.status_code == 201, mgr_post.text

        mgr_update = client.patch(
            f"{base}/store-admin/{assistance_id}",
            json={
                "number": "生活保護001改2",
                "authority": "東京都福祉保健局",
                "valid_from": "2026-04-01",
                "valid_to": "2027-03-31",
                "confirmed": True,
            },
            headers=_HEADERS,
        )
        assert mgr_update.status_code == 200, mgr_update.text

        other_store = client.post(
            f"/api/tenant/stores/{store_b}/public-program-designations/store-admin",
            json=_register_body("tuberculosis", "結核007", "2026-04-01"),
            headers=_HEADERS,
        )
        assert other_store.status_code == 403

        mgr_get = client.get(f"{base}/{assistance_id}")
        assert mgr_get.status_code == 200, mgr_get.text
        assert mgr_get.json()["number"] == "生活保護001改2"

        # 別法人の管理者からは存在自体が見えない。
        _login(client, "corp-b", "admin")
        cross = client.get(f"{base}/{assistance_id}")
        assert cross.status_code == 404


def test_reads_do_not_acquire_write_lock(tmp_path: Path, monkeypatch) -> None:
    """AC-01 / TC-01: 公費指定の参照（GET）は書込ロックを取得しないこと。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        base = f"/api/tenant/stores/{store_a}/public-program-designations"
        created = client.post(
            base,
            json=_register_body("public_assistance", "生活保護001", "2026-04-01"),
            headers=_HEADERS,
        )
        assert created.status_code == 201, created.text

        def _forbidden_lock(*args: object, **kwargs: object) -> None:
            raise AssertionError("参照系で書込ロックを取得しました")

        monkeypatch.setattr(
            "app.infrastructure.persistence.public_program_designation_repository"
            ".begin_write_transaction",
            _forbidden_lock,
        )
        listed = client.get(base)
        assert listed.status_code == 200, listed.text
        fetched = client.get(f"{base}/{created.json()['id']}")
        assert fetched.status_code == 200, fetched.text
