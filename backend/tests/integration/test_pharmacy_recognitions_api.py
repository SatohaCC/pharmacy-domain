"""薬局認定の登録・更新申請・認定確認・基準日照会と認可境界の統合テスト。"""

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


def _audit_entries(db_path: str, resource_type: str) -> list[dict]:
    """包括監査ログの対象リソース記録を操作種別と変更概要付きで取得する。"""
    import json as _json

    from sqlalchemy import text as _text

    engine = create_app_engine(db_path)
    try:
        with engine.connect() as connection:
            rows = connection.execute(
                _text(
                    "SELECT operation_type, after_summary FROM tenant_audit_logs "
                    "WHERE resource_type = :resource_type ORDER BY rowid"
                ),
                {"resource_type": resource_type},
            ).all()
            entries = []
            for operation, raw_summary in rows:
                summary = (
                    raw_summary
                    if isinstance(raw_summary, dict)
                    else (_json.loads(raw_summary) if raw_summary else None)
                )
                entries.append({"operation": operation, "after_summary": summary})
            return entries
    finally:
        engine.dispose()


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

        # 監査ログに登録4件・認定確認1件・更新1件の記録が残る。
        entries = _audit_entries(db_path, "pharmacy_recognition")
        assert [entry["operation"] for entry in entries] == [
            "create",
            "create",
            "create",
            "create",
            "confirm",
            "update",
        ]
        confirm_entry = next(entry for entry in entries if entry["operation"] == "confirm")
        assert confirm_entry["after_summary"]["evidence"] == "更新認定通知書確認済み"
        assert confirm_entry["after_summary"]["closed_predecessor_id"] == regional_id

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

        # 店舗管理者の登録・認定確認を含め、監査ログは8件ちょうどになる。
        final_entries = _audit_entries(db_path, "pharmacy_recognition")
        assert [entry["operation"] for entry in final_entries] == [
            "create",
            "create",
            "create",
            "create",
            "confirm",
            "update",
            "create",
            "confirm",
        ]

        # 別法人の管理者からは存在自体が見えない。
        _login(client, "corp-b", "admin")
        assert client.get(f"{base}/{regional_id}").status_code == 404


def test_confirmed_records_require_evidence(tmp_path: Path) -> None:
    """B3: 認定確認済みの登録・改訂・認定確認には根拠メモが必須である。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_id = app.state.store_commands.register_store(
            RegisterStoreInput("根拠検証店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        base = f"/api/tenant/stores/{store_id}/pharmacy-recognitions"

        # 根拠なしの認定確認済み登録は422で拒否される。申請中は根拠なしで登録できる。
        denied = client.post(
            base,
            json={**_register_body("regional_partnership", "2026-04-01"), "evidence": None},
            headers=_HEADERS,
        )
        assert denied.status_code == 422, denied.text
        pending = client.post(
            base,
            json={
                **_register_body(
                    "regional_partnership", "2026-04-01", status="application_pending"
                ),
                "evidence": None,
            },
            headers=_HEADERS,
        )
        assert pending.status_code == 201, pending.text
        pending_id = pending.json()["id"]

        # 根拠なしのまま認定確認済みへの改訂は422で拒否される。根拠付きは確定できる。
        promote_denied = client.patch(
            f"{base}/{pending_id}",
            json={
                "authority": "都道府県知事",
                "valid_from": "2026-04-01",
                "valid_to": None,
                "status": "confirmed",
                "evidence": None,
            },
            headers=_HEADERS,
        )
        assert promote_denied.status_code == 422, promote_denied.text
        promoted = client.patch(
            f"{base}/{pending_id}",
            json={
                "authority": "都道府県知事",
                "valid_from": "2026-04-01",
                "valid_to": None,
                "status": "confirmed",
                "evidence": "改訂時の認定通知書",
            },
            headers=_HEADERS,
        )
        assert promoted.status_code == 200, promoted.text
        assert promoted.json()["evidence"] == "改訂時の認定通知書"

        # 根拠を持つ認定確認済みの明細訂正は、根拠省略時に直前の根拠を引き継ぐ。
        carried = client.patch(
            f"{base}/{pending_id}",
            json={
                "authority": "都道府県知事（訂正）",
                "valid_from": "2026-04-01",
                "valid_to": None,
                "status": "confirmed",
                "evidence": None,
            },
            headers=_HEADERS,
        )
        assert carried.status_code == 200, carried.text
        assert carried.json()["evidence"] == "改訂時の認定通知書"

        # 根拠なしの申請は認定確認できない。根拠ありの申請は省略時に引き継いで確定できる。
        bare = client.post(
            base,
            json={
                **_register_body("other", "2026-04-01", status="application_pending"),
                "evidence": None,
            },
            headers=_HEADERS,
        )
        assert bare.status_code == 201, bare.text
        bare_id = bare.json()["id"]
        assert (
            client.post(f"{base}/{bare_id}/confirm", json={}, headers=_HEADERS).status_code == 422
        )
        with_evidence = client.post(
            base,
            json=_register_body(
                "health_promotion_support", "2026-04-01", status="application_pending"
            ),
            headers=_HEADERS,
        )
        assert with_evidence.status_code == 201, with_evidence.text
        carried_confirm = client.post(
            f"{base}/{with_evidence.json()['id']}/confirm", json={}, headers=_HEADERS
        )
        assert carried_confirm.status_code == 200, carried_confirm.text
        assert carried_confirm.json()["evidence"] == "認定通知書確認済み"


def test_status_transitions_and_chain_continuity(tmp_path: Path) -> None:
    """B2/N3: 許可されない状態遷移と新旧の連鎖を壊す期間変更は409で拒否される。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_id = app.state.store_commands.register_store(
            RegisterStoreInput("遷移検証店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        base = f"/api/tenant/stores/{store_id}/pharmacy-recognitions"

        old = client.post(
            base, json=_register_body("regional_partnership", "2026-04-01"), headers=_HEADERS
        )
        assert old.status_code == 201, old.text
        old_id = old.json()["id"]
        renewal = client.post(
            base,
            json=_register_body(
                "regional_partnership",
                "2028-04-01",
                status="application_pending",
                predecessor_id=old_id,
            ),
            headers=_HEADERS,
        )
        assert renewal.status_code == 201, renewal.text
        renewal_id = renewal.json()["id"]
        confirmed = client.post(
            f"{base}/{renewal_id}/confirm",
            json={"evidence": "更新認定通知書確認済み"},
            headers=_HEADERS,
        )
        assert confirmed.status_code == 200, confirmed.text

        def _update(recognition_id: str, body: dict):
            return client.patch(f"{base}/{recognition_id}", json=body, headers=_HEADERS)

        def _revision(status: str, valid_from: str, valid_to: str | None) -> dict:
            return {
                "authority": "都道府県知事",
                "valid_from": valid_from,
                "valid_to": valid_to,
                "status": status,
                "evidence": "認定通知書確認済み",
            }

        # 認定確認済みを申請中へ戻す操作は409で拒否される。
        reverted = _update(renewal_id, _revision("application_pending", "2028-04-01", None))
        assert reverted.status_code == 409, reverted.text

        # 認定確認済みの後継の開始日変更は409で拒否される（旧認定の終了とずれるため）。
        moved = _update(renewal_id, _revision("confirmed", "2029-04-01", None))
        assert moved.status_code == 409, moved.text

        # 認定確認済みの後継がある旧認定の期間変更は409で拒否される。明細訂正はできる。
        old_shortened = _update(old_id, _revision("confirmed", "2026-04-01", "2027-04-01"))
        assert old_shortened.status_code == 409, old_shortened.text
        old_fixed = client.patch(
            f"{base}/{old_id}",
            json={
                **_revision("confirmed", "2026-04-01", "2028-04-01"),
                "authority": "都道府県知事（訂正）",
            },
            headers=_HEADERS,
        )
        assert old_fixed.status_code == 200, old_fixed.text

        # 失効への遷移と失効の明細訂正はできるが、失効からの復活は409で拒否される。
        revoked = _update(renewal_id, _revision("revoked", "2028-04-01", None))
        assert revoked.status_code == 200, revoked.text
        revoked_fixed = client.patch(
            f"{base}/{renewal_id}",
            json={
                **_revision("revoked", "2028-04-01", None),
                "authority": "都道府県知事（訂正）",
            },
            headers=_HEADERS,
        )
        assert revoked_fixed.status_code == 200, revoked_fixed.text
        resurrected = _update(renewal_id, _revision("confirmed", "2028-04-01", None))
        assert resurrected.status_code == 409, resurrected.text

        # 申請中の取下げ（失効）はできる。
        pending = client.post(
            base,
            json=_register_body("other", "2026-04-01", status="application_pending"),
            headers=_HEADERS,
        )
        assert pending.status_code == 201, pending.text
        withdrawn = _update(pending.json()["id"], _revision("revoked", "2026-04-01", None))
        assert withdrawn.status_code == 200, withdrawn.text


def test_predecessor_registration_guards(tmp_path: Path) -> None:
    """N1/N2: 更新元の状態・期間順序を登録時に検証し、失効済み後継は再申請できる。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_id = app.state.store_commands.register_store(
            RegisterStoreInput("更新元検証店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        base = f"/api/tenant/stores/{store_id}/pharmacy-recognitions"

        pending_old = client.post(
            base,
            json=_register_body("regional_partnership", "2026-04-01", status="application_pending"),
            headers=_HEADERS,
        )
        assert pending_old.status_code == 201, pending_old.text

        # 申請中・失効の認定を更新元にはできない。
        from_pending = client.post(
            base,
            json=_register_body(
                "regional_partnership",
                "2028-04-01",
                status="application_pending",
                predecessor_id=pending_old.json()["id"],
            ),
            headers=_HEADERS,
        )
        assert from_pending.status_code == 422, from_pending.text

        confirmed_old = client.post(
            base,
            json=_register_body("health_promotion_support", "2026-04-01"),
            headers=_HEADERS,
        )
        assert confirmed_old.status_code == 201, confirmed_old.text
        confirmed_old_id = confirmed_old.json()["id"]

        # 更新申請の開始日が更新元以前の申請は登録時に422で拒否される。
        early = client.post(
            base,
            json=_register_body(
                "health_promotion_support",
                "2026-04-01",
                status="application_pending",
                predecessor_id=confirmed_old_id,
            ),
            headers=_HEADERS,
        )
        assert early.status_code == 422, early.text

        # 失効した後継は重複判定から除外され、同じ更新元の再申請ができる。
        first = client.post(
            base,
            json=_register_body(
                "health_promotion_support",
                "2028-04-01",
                status="application_pending",
                predecessor_id=confirmed_old_id,
            ),
            headers=_HEADERS,
        )
        assert first.status_code == 201, first.text
        first_id = first.json()["id"]
        blocked = client.post(
            base,
            json=_register_body(
                "health_promotion_support",
                "2029-04-01",
                status="application_pending",
                predecessor_id=confirmed_old_id,
            ),
            headers=_HEADERS,
        )
        assert blocked.status_code == 409, blocked.text
        revoked = client.patch(
            f"{base}/{first_id}",
            json={
                "authority": "都道府県知事",
                "valid_from": "2028-04-01",
                "valid_to": None,
                "status": "revoked",
                "evidence": "取下げ届確認済み",
            },
            headers=_HEADERS,
        )
        assert revoked.status_code == 200, revoked.text
        retry = client.post(
            base,
            json=_register_body(
                "health_promotion_support",
                "2029-04-01",
                status="application_pending",
                predecessor_id=confirmed_old_id,
            ),
            headers=_HEADERS,
        )
        assert retry.status_code == 201, retry.text


def test_confirm_valid_to_and_list_semantics(tmp_path: Path) -> None:
    """N4/N5/N6: 終了日の明示的 null・基準日と状態の併用・記録時点照会の振る舞い。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_id = app.state.store_commands.register_store(
            RegisterStoreInput("照会検証店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        base = f"/api/tenant/stores/{store_id}/pharmacy-recognitions"

        bounded = client.post(
            base,
            json=_register_body(
                "regional_partnership",
                "2026-04-01",
                status="application_pending",
                valid_to="2030-04-01",
            ),
            headers=_HEADERS,
        )
        assert bounded.status_code == 201, bounded.text
        bounded_id = bounded.json()["id"]

        # 終了日の明示的な null は無期限への変更であり、省略は申請時の値の保持である。
        unbound = client.post(
            f"{base}/{bounded_id}/confirm",
            json={"valid_to": None, "evidence": "無期限認定の通知確認済み"},
            headers=_HEADERS,
        )
        assert unbound.status_code == 200, unbound.text
        assert unbound.json()["valid_to"] is None

        pending = client.post(
            base,
            json=_register_body(
                "health_promotion_support",
                "2026-04-01",
                status="application_pending",
                valid_to="2030-04-01",
            ),
            headers=_HEADERS,
        )
        assert pending.status_code == 201, pending.text
        kept = client.post(
            f"{base}/{pending.json()['id']}/confirm",
            json={"evidence": "認定通知書確認済み"},
            headers=_HEADERS,
        )
        assert kept.status_code == 200, kept.text
        assert kept.json()["valid_to"] == "2030-04-01"

        # 基準日と申請中の併用は常に空になる。
        combined = client.get(base, params={"as_of": "2026-05-01", "status": "application_pending"})
        assert combined.status_code == 200, combined.text
        assert combined.json()["items"] == []

        # 店舗登録より前の記録時点での照会は404になる。
        before_store = client.get(base, params={"recorded_as_of": "2020-01-01T00:00:00Z"})
        assert before_store.status_code == 404, before_store.text


def test_reads_do_not_acquire_write_lock(tmp_path: Path, monkeypatch) -> None:
    """AC-01 / TC-01: 薬局認定の参照（GET）は書込ロックを取得しないこと。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_id = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        base = f"/api/tenant/stores/{store_id}/pharmacy-recognitions"
        created = client.post(
            base,
            json=_register_body("regional_partnership", "2026-04-01"),
            headers=_HEADERS,
        )
        assert created.status_code == 201, created.text

        def _forbidden_lock(*args: object, **kwargs: object) -> None:
            raise AssertionError("参照系で書込ロックを取得しました")

        monkeypatch.setattr(
            "app.infrastructure.persistence.pharmacy_recognition_repository"
            ".begin_write_transaction",
            _forbidden_lock,
        )
        listed = client.get(base)
        assert listed.status_code == 200, listed.text
        fetched = client.get(f"{base}/{created.json()['id']}")
        assert fetched.status_code == 200, fetched.text


def test_update_rejects_valid_from_on_or_before_predecessor(tmp_path: Path) -> None:
    """補完: 後継認定の更新で開始日を更新元以前に戻す変更は422で拒否されること。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_id = app.state.store_commands.register_store(
            RegisterStoreInput("更新検証店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        base = f"/api/tenant/stores/{store_id}/pharmacy-recognitions"

        old = client.post(
            base,
            json=_register_body("health_promotion_support", "2026-04-01"),
            headers=_HEADERS,
        )
        assert old.status_code == 201, old.text
        successor = client.post(
            base,
            json=_register_body(
                "health_promotion_support",
                "2028-04-01",
                status="application_pending",
                predecessor_id=old.json()["id"],
            ),
            headers=_HEADERS,
        )
        assert successor.status_code == 201, successor.text
        successor_id = successor.json()["id"]

        # 更新元の開始日（2026-04-01）以下への変更は拒否される。
        early = client.patch(
            f"{base}/{successor_id}",
            json={
                "authority": "都道府県知事",
                "valid_from": "2026-04-01",
                "valid_to": None,
                "status": "application_pending",
                "evidence": "認定通知書確認済み",
            },
            headers=_HEADERS,
        )
        assert early.status_code == 422, early.text

        # 更新元より後の開始日への変更は許可される。
        later = client.patch(
            f"{base}/{successor_id}",
            json={
                "authority": "都道府県知事",
                "valid_from": "2029-04-01",
                "valid_to": None,
                "status": "application_pending",
                "evidence": "認定通知書確認済み",
            },
            headers=_HEADERS,
        )
        assert later.status_code == 200, later.text
        assert later.json()["valid_from"] == "2029-04-01"
