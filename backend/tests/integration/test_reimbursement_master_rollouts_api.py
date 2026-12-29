"""算定用マスタ配信・店舗別適用確認と認可境界の統合テスト。"""

import threading
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.application.store.contracts import RegisterStoreInput
from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.identifiers import RoleAssignmentId, UserId
from app.domain.auth.primitives import PlainPassword, UserDisplayName, UserEmail
from app.domain.auth.value_objects import RoleName
from app.domain.foundation.primitives import AwareDatetime
from app.infrastructure.config import Settings
from app.infrastructure.persistence.auth_unit_of_work import SqlAlchemyAuthUnitOfWork
from app.infrastructure.persistence.database import create_app_engine
from app.infrastructure.security.password_hasher import ScryptPasswordHasher
from app.main import create_app
from tests.integration.test_staff_api import seed_staff_admins
from tests.sqlite_template import prepare_head_sqlite_db

_PASSWORD = "TenantExample123!"
_CHANGED_PASSWORD = "TenantChanged123!"
_VENDOR_PASSWORD = "VendorExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}

# 対応ユースケース: roll-out-reimbursement-master-data.md (AC-01〜AC-03)


def _login_tenant(client: TestClient, tenant_id: str, login_id: str) -> None:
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


def _login_vendor(client: TestClient) -> None:
    """ベンダー管理者でログインする。"""
    response = client.post(
        "/api/auth/login",
        json={
            "scope_type": "vendor",
            "email": "vendor@example.com",
            "password": _VENDOR_PASSWORD,
        },
    )
    assert response.status_code == 200, response.text


def _setup_app(tmp_path: Path) -> tuple[FastAPI, TestClient]:
    db_path = tmp_path / "reimbursement-master-rollouts.db"
    prepare_head_sqlite_db(db_path)
    seed_staff_admins(str(db_path))
    engine = create_app_engine(str(db_path))
    stamp = AwareDatetime(datetime.now(UTC))
    try:
        with SqlAlchemyAuthUnitOfWork(engine) as uow:
            vendor = User.create_vendor_user(
                actor_id=UserId("vendor-admin-1"),
                user_id=UserId("vendor-admin-1"),
                email=UserEmail("vendor@example.com"),
                display_name=UserDisplayName("ベンダー管理者"),
                password_hash=ScryptPasswordHasher().hash(PlainPassword(_VENDOR_PASSWORD)),
                now=stamp,
                must_change_password=False,
            )
            uow.users.add(vendor)
            uow.role_assignments.add(
                RoleAssignment.grant_to_user(
                    assignment_id=RoleAssignmentId("role-vendor-1"),
                    user=vendor,
                    role=RoleName.VENDOR_ADMIN,
                    scope=vendor.affiliation,
                    valid_from=stamp,
                    valid_to=None,
                    granted_at=stamp,
                    granted_by=None,
                )
            )
            uow.commit()
    finally:
        engine.dispose()
    app = create_app(
        Settings(
            database_path=str(db_path),
            jwt_secret_key="test-secret-key-for-reimbursement-master-rollouts",
        )
    )
    return app, TestClient(app)


def _rollout_count(db_path: str) -> int:
    """配信版テーブルの件数を数える。"""
    from sqlalchemy import text as _text

    engine = create_app_engine(db_path)
    try:
        with engine.connect() as connection:
            return int(
                connection.execute(
                    _text("SELECT COUNT(*) FROM reimbursement_master_rollouts")
                ).scalar_one()
            )
    finally:
        engine.dispose()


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


def _register_body(store_ids: list[str], **overrides: object) -> dict:
    body: dict = {
        "kind": "drug_price",
        "version": "2026-04",
        "region": "東京都",
        "effective_date": "2026-04-01",
        "store_ids": store_ids,
        "source_reference": "薬価基準収載資料",
        "evidence": "配信元資料確認済み",
    }
    body.update(overrides)
    return body


def test_rollout_distribution_and_authorization(tmp_path: Path) -> None:
    """AC-01〜AC-03: 地域・適用日の異なる版の配信、失敗識別と再配信、非ベンダーの拒否。"""
    app, client = _setup_app(tmp_path)
    db_path = str(tmp_path / "reimbursement-master-rollouts.db")
    base = "/api/vendor/reimbursement-master-rollouts"
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("店舗B", "corp-a", effective_from=date(2025, 1, 1))
        ).id

        # AC-02: 法人管理者（非ベンダースタッフ）は配信登録も照会も403で拒否される。
        _login_tenant(client, "corp-a", "admin")
        denied = client.post(base, json=_register_body([store_a]), headers=_HEADERS)
        assert denied.status_code == 403, denied.text
        assert client.get(base).status_code == 403
        assert _rollout_count(db_path) == 0

        _login_vendor(client)

        # AC-01: 東京都（2026-04-01）と大阪府（2026-10-01）で地域・適用日の異なる版を配信する。
        tokyo = client.post(base, json=_register_body([store_a, store_b]), headers=_HEADERS)
        assert tokyo.status_code == 201, tokyo.text
        tokyo_json = tokyo.json()
        assert tokyo_json["region"] == "東京都"
        assert tokyo_json["effective_date"] == "2026-04-01"
        tokyo_apps = {a["store_id"]: a for a in tokyo_json["store_applications"]}
        assert set(tokyo_apps) == {store_a, store_b}
        assert all(a["status"] == "pending" for a in tokyo_apps.values())

        osaka = client.post(
            base,
            json=_register_body(
                [store_a],
                version="2026-10",
                region="大阪府",
                effective_date="2026-10-01",
            ),
            headers=_HEADERS,
        )
        assert osaka.status_code == 201, osaka.text
        osaka_json = osaka.json()
        assert osaka_json["region"] == "大阪府"
        assert osaka_json["effective_date"] == "2026-10-01"

        # 同じ種別・地域・バージョンの再登録は409で拒否される。
        duplicate = client.post(base, json=_register_body([store_a]), headers=_HEADERS)
        assert duplicate.status_code == 409, duplicate.text
        assert duplicate.json()["code"] == "DUPLICATE_REIMBURSEMENT_MASTER_ROLLOUT"

        # 配信登録の監査要約に根拠メモと配信元資料が記録される。
        from sqlalchemy import text as _audit_text

        rollout_engine = create_app_engine(db_path)
        try:
            with rollout_engine.connect() as connection:
                rollout_summaries = connection.execute(
                    _audit_text(
                        "SELECT after_summary FROM tenant_audit_logs "
                        "WHERE resource_type = 'reimbursement_master_rollout' "
                        "AND resource_id = :rollout_id"
                    ),
                    {"rollout_id": tokyo_json["id"]},
                ).all()
        finally:
            rollout_engine.dispose()
        import json as _rollout_json

        assert len(rollout_summaries) == 2
        for (raw_summary,) in rollout_summaries:
            summary = (
                _rollout_json.loads(raw_summary) if isinstance(raw_summary, str) else raw_summary
            )
            assert summary["evidence"] == "配信元資料確認済み"
            assert summary["source_reference"] == "薬価基準収載資料"

        # 存在しない店舗を含む配信は404で全体を保存しない。
        missing = client.post(
            base,
            json=_register_body(["store-does-not-exist"], version="2027-01"),
            headers=_HEADERS,
        )
        assert missing.status_code == 404, missing.text
        assert _rollout_count(db_path) == 2

        # AC-01: 店舗Aは適用済み、店舗Bは配信失敗（理由付き）として識別できる。
        app_a = tokyo_apps[store_a]
        app_b = tokyo_apps[store_b]
        applied = client.post(
            f"{base}/{tokyo_json['id']}/store-applications/{app_a['id']}/applied",
            json={"applied_at": "2026-04-01T09:00:00+09:00"},
            headers=_HEADERS,
        )
        assert applied.status_code == 200, applied.text
        assert applied.json()["status"] == "applied"
        assert applied.json()["failure_reason"] is None

        failed = client.post(
            f"{base}/{tokyo_json['id']}/store-applications/{app_b['id']}/failed",
            json={"failure_reason": "端末がオフラインでした"},
            headers=_HEADERS,
        )
        assert failed.status_code == 200, failed.text
        assert failed.json()["status"] == "failed"
        assert failed.json()["failure_reason"] == "端末がオフラインでした"

        # 適用済みの店舗を再び遷移させる操作は409で拒否される。
        reapply = client.post(
            f"{base}/{tokyo_json['id']}/store-applications/{app_a['id']}/failed",
            json={"failure_reason": "後から失敗にはできない"},
            headers=_HEADERS,
        )
        assert reapply.status_code == 409, reapply.text

        # 終端状態の適用済みに対する再配信も409で拒否され、状態は保たれる。
        stale_retry = client.post(
            f"{base}/{tokyo_json['id']}/store-applications/{app_a['id']}/retry",
            json={},
            headers=_HEADERS,
        )
        assert stale_retry.status_code == 409, stale_retry.text
        stayed = {
            item["store_id"]: item
            for item in client.get(f"{base}/{tokyo_json['id']}").json()["store_applications"]
        }
        assert stayed[store_a]["status"] == "applied"

        # AC-03: 配信失敗の店舗だけを再配信し、適用済みへ進める。
        retried = client.post(
            f"{base}/{tokyo_json['id']}/store-applications/{app_b['id']}/retry",
            json={},
            headers=_HEADERS,
        )
        assert retried.status_code == 200, retried.text
        assert retried.json()["status"] == "pending"
        assert retried.json()["failure_reason"] is None

        reapplied = client.post(
            f"{base}/{tokyo_json['id']}/store-applications/{app_b['id']}/applied",
            json={"evidence": "適用完了ログ確認済み"},
            headers=_HEADERS,
        )
        assert reapplied.status_code == 200, reapplied.text
        assert reapplied.json()["status"] == "applied"

        # 未来の適用日時は422で拒否される。
        future_applied = client.post(
            f"{base}/{osaka_json['id']}/store-applications/{osaka_json['store_applications'][0]['id']}/applied",
            json={"applied_at": "2099-01-01T00:00:00Z"},
            headers=_HEADERS,
        )
        assert future_applied.status_code == 422, future_applied.text

        # 監査ログの after_summary に根拠メモが記録される。対象の適用記録に絞って取得する。
        from sqlalchemy import text as _text

        engine = create_app_engine(db_path)
        try:
            with engine.connect() as connection:
                latest_summary = connection.execute(
                    _text(
                        "SELECT after_summary FROM tenant_audit_logs "
                        "WHERE resource_type = :resource_type "
                        "AND resource_id = :application_id "
                        "ORDER BY occurred_at DESC, id DESC LIMIT 1"
                    ),
                    {
                        "resource_type": "store_master_application",
                        "application_id": app_b["id"],
                    },
                ).scalar_one_or_none()
        finally:
            engine.dispose()
        import json

        assert latest_summary is not None
        summary_data = (
            json.loads(latest_summary) if isinstance(latest_summary, str) else latest_summary
        )
        assert summary_data["evidence"] == "適用完了ログ確認済み"

        # 詳細照会で各店舗の適用版・適用日・状態を確認できる。店舗Aは変わっていない。
        detail = client.get(f"{base}/{tokyo_json['id']}")
        assert detail.status_code == 200, detail.text
        detail_apps = {a["store_id"]: a for a in detail.json()["store_applications"]}
        assert detail_apps[store_a]["status"] == "applied"
        assert detail_apps[store_b]["status"] == "applied"
        assert detail.json()["version"] == "2026-04"

        # 一覧は地域で絞り込める。
        listed = client.get(base, params={"region": "大阪府"})
        assert listed.status_code == 200, listed.text
        assert [item["id"] for item in listed.json()["items"]] == [osaka_json["id"]]

        # 一覧は種別でも絞り込め、種別と店舗の併用では対象店舗の版だけが残る。
        by_kind = client.get(base, params={"kind": "drug_price"})
        assert by_kind.status_code == 200, by_kind.text
        assert [item["id"] for item in by_kind.json()["items"]] == [
            tokyo_json["id"],
            osaka_json["id"],
        ]
        by_other_kind = client.get(base, params={"kind": "dispensing_fee"})
        assert by_other_kind.status_code == 200, by_other_kind.text
        assert by_other_kind.json()["items"] == []
        by_kind_store = client.get(base, params={"kind": "drug_price", "store_id": store_b})
        assert by_kind_store.status_code == 200, by_kind_store.text
        assert [item["id"] for item in by_kind_store.json()["items"]] == [tokyo_json["id"]]
        by_kind_missing_store = client.get(
            base, params={"kind": "drug_price", "store_id": "store-does-not-exist"}
        )
        assert by_kind_missing_store.status_code == 200, by_kind_missing_store.text
        assert by_kind_missing_store.json()["items"] == []

        # 監査ログに配信登録と適用結果の記録が残る。
        assert _audit_count(db_path, "reimbursement_master_rollout") >= 3
        assert _audit_count(db_path, "store_master_application") >= 4

        # AC-02: ベンダーでない主体の適用結果記録も403で拒否される。
        client.post("/api/auth/logout", headers=_HEADERS)
        _login_tenant(client, "corp-a", "admin")
        osaka_app = osaka_json["store_applications"][0]
        denied_apply = client.post(
            f"{base}/{osaka_json['id']}/store-applications/{osaka_app['id']}/applied",
            json={},
            headers=_HEADERS,
        )
        assert denied_apply.status_code == 403, denied_apply.text


def test_duplicate_rollout_insert_maps_to_conflict(tmp_path: Path) -> None:
    """AC-02/TC-02: 事前照合をすり抜けた重複登録でもDB一意制約で競合になる。"""
    from app.domain.corporate.entities import ReimbursementMasterRollout
    from app.domain.corporate.exceptions import DomainConflictError
    from app.domain.corporate.identifiers import ReimbursementMasterRolloutId
    from app.domain.corporate.primitives import MasterRegion, MasterVersion
    from app.domain.corporate.value_objects import ReimbursementMasterKind
    from app.infrastructure.persistence.reimbursement_master_repository import (
        SqlAlchemyReimbursementMasterUnitOfWork,
    )

    db_path = tmp_path / "reimbursement-master-duplicate.db"
    prepare_head_sqlite_db(db_path)
    engine = create_app_engine(str(db_path))

    def _rollout(rollout_id: str) -> ReimbursementMasterRollout:
        return ReimbursementMasterRollout(
            id=ReimbursementMasterRolloutId(rollout_id),
            kind=ReimbursementMasterKind.DRUG_PRICE,
            version=MasterVersion("2026-04"),
            region=MasterRegion("東京都"),
            effective_date=date(2026, 4, 1),
            recorded_at=AwareDatetime(datetime.now(UTC)),
            source_reference="薬価基準収載資料",
        )

    try:
        with SqlAlchemyReimbursementMasterUnitOfWork(engine) as uow:
            uow.rollouts.add(_rollout("rollout-first"), recorded_by=None, evidence="根拠")
            uow.commit()
        with SqlAlchemyReimbursementMasterUnitOfWork(engine) as uow:
            with pytest.raises(DomainConflictError) as exc:
                uow.rollouts.add(_rollout("rollout-second"), recorded_by=None, evidence="根拠")
            assert exc.value.code == "DUPLICATE_REIMBURSEMENT_MASTER_ROLLOUT"
    finally:
        engine.dispose()


def _run_concurrent_posts(app: FastAPI, calls: list[tuple[str, str, dict]]) -> dict[str, int]:
    """複数スレッドでAPIを同時実行し、呼び名ごとのHTTP状態を返す。"""
    barrier = threading.Barrier(len(calls))
    outcomes: dict[str, int] = {}
    errors: dict[str, Exception] = {}

    def _attempt(name: str, url: str, payload: dict) -> None:
        try:
            with TestClient(app) as thread_client:
                _login_vendor(thread_client)
                barrier.wait(timeout=30)
                outcomes[name] = thread_client.post(url, json=payload, headers=_HEADERS).status_code
        except Exception as exc:  # 主スレッドへ伝播させるために記録する。
            errors[name] = exc
            barrier.abort()

    threads = [
        threading.Thread(target=_attempt, args=(name, url, payload)) for name, url, payload in calls
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=120)
        assert not thread.is_alive()
    if errors:
        # 連鎖した BrokenBarrierError より根本原因を優先して報告する。
        name, exc = next(
            ((n, e) for n, e in errors.items() if not isinstance(e, threading.BrokenBarrierError)),
            next(iter(errors.items())),
        )
        raise AssertionError(f"concurrent worker {name} failed") from exc
    return outcomes


def test_concurrent_transitions_keep_single_winner(tmp_path: Path) -> None:
    """AC-01/TC-01: 同時状態遷移では一方が200・他方が409となり終端状態は上書きされない。"""
    app, client = _setup_app(tmp_path)
    base = "/api/vendor/reimbursement-master-rollouts"
    with client:
        store_id = app.state.store_commands.register_store(
            RegisterStoreInput("同時遷移店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login_vendor(client)
        rollout = client.post(base, json=_register_body([store_id]), headers=_HEADERS)
        assert rollout.status_code == 201, rollout.text
        rollout_id = rollout.json()["id"]
        application_id = rollout.json()["store_applications"][0]["id"]
        target = f"{base}/{rollout_id}/store-applications/{application_id}"

        outcomes = _run_concurrent_posts(
            app,
            [
                ("applied", f"{target}/applied", {"applied_at": "2026-04-01T09:00:00+09:00"}),
                ("failed", f"{target}/failed", {"failure_reason": "同時実行の失敗記録"}),
            ],
        )
        assert sorted(outcomes.values()) == [200, 409]

        final = client.get(f"{base}/{rollout_id}")
        assert final.status_code == 200, final.text
        expected = "applied" if outcomes["applied"] == 200 else "failed"
        assert final.json()["store_applications"][0]["status"] == expected


def test_concurrent_duplicate_registers_reject_one(tmp_path: Path) -> None:
    """AC-02/TC-02: 同時重複登録では一方が201・他方が409となり版は一つだけ作られる。"""
    app, client = _setup_app(tmp_path)
    db_path = str(tmp_path / "reimbursement-master-rollouts.db")
    base = "/api/vendor/reimbursement-master-rollouts"
    with client:
        store_id = app.state.store_commands.register_store(
            RegisterStoreInput("同時登録店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login_vendor(client)
        before = _rollout_count(db_path)

        outcomes = _run_concurrent_posts(
            app,
            [
                ("first", base, _register_body([store_id])),
                ("second", base, _register_body([store_id])),
            ],
        )
        assert sorted(outcomes.values()) == [201, 409]
        assert _rollout_count(db_path) == before + 1


def test_reads_do_not_acquire_write_lock(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """AC-01 / TC-01: 配信版の参照（GET）は書込ロックを取得せず、認可境界も維持されること。"""
    _app, client = _setup_app(tmp_path)
    with client:
        base = "/api/vendor/reimbursement-master-rollouts"
        _login_vendor(client)

        def _forbidden_lock(*args: object, **kwargs: object) -> None:
            raise AssertionError("参照系で書込ロックを取得しました")

        monkeypatch.setattr(
            "app.infrastructure.persistence.reimbursement_master_repository"
            ".begin_write_transaction",
            _forbidden_lock,
        )
        listed = client.get(base)
        assert listed.status_code == 200, listed.text

        # テナントユーザーは参照も拒否され、書込ロックは取得されない。
        _login_tenant(client, "corp-a", "admin")
        denied = client.get(base)
        assert denied.status_code == 403, denied.text
