"""かかりつけ薬剤師要件の評価・確定と認可境界の統合テスト。"""

from contextlib import ExitStack
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, cast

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
_AS_OF = "2025-10-01"
_AS_OF_OK = "2027-04-01"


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
    db_path = tmp_path / "staff-family-pharmacist.db"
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
            jwt_secret_key="test-secret-key-for-family-pharmacist-32",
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


def _assign(client: TestClient, staff_id: str, store_id: str) -> None:
    """スタッフを店舗へ通常配属する。"""
    response = client.post(
        f"/api/tenant/staff/{staff_id}/relations",
        json={
            "kind": "assignment",
            "store_id": store_id,
            "category": "regular",
            "valid_from": "2025-01-01",
        },
        headers=_HEADERS,
    )
    assert response.status_code == 201, response.text


def _register_week_attendance(
    client: TestClient, staff_id: str, store_id: str, week_start: str
) -> None:
    """週5日×8時間の確認済み勤務実績を登録する。"""
    year, month, day = (int(part) for part in week_start.split("-"))
    base = date(year, month, day)
    for offset in range(5):
        workday = date.fromordinal(base.toordinal() + offset)
        response = client.post(
            f"/api/tenant/staff/{staff_id}/work-records",
            json={
                "store_id": store_id,
                "kind": "actual",
                "span": {
                    "start": f"{workday.isoformat()}T09:00:00+09:00",
                    "end": f"{workday.isoformat()}T18:00:00+09:00",
                },
                "breaks": [
                    {
                        "start": f"{workday.isoformat()}T12:00:00+09:00",
                        "end": f"{workday.isoformat()}T13:00:00+09:00",
                    }
                ],
                "confirmed": True,
            },
            headers=_HEADERS,
        )
        assert response.status_code == 201, response.text


def _register_qualification(client: TestClient, staff_id: str) -> None:
    """薬剤師資格（経験3年）を登録する。"""
    response = client.post(
        f"/api/tenant/staff/{staff_id}/qualifications",
        json={
            "kind": "薬剤師",
            "identifier": "pharmacist-1",
            "experience_years": 3,
            "valid_from": "2025-01-01",
        },
        headers=_HEADERS,
    )
    assert response.status_code == 201, response.text


def _register_professional_development(
    client: TestClient,
    staff_id: str,
    category: str,
    title: str,
    *,
    evidence_reference: str | None = "evidence-1",
    valid_to: str | None = None,
) -> dict:
    """自己研鑽実績を登録する。"""
    response = client.post(
        f"/api/tenant/staff/{staff_id}/professional-development",
        json={
            "category": category,
            "title": title,
            "organizer": "認定機関",
            "occurred_on": "2025-06-01",
            "valid_from": "2025-01-01",
            "valid_to": valid_to,
            "evaluation_framework": "かかりつけ薬剤師",
            "evidence_reference": evidence_reference,
        },
        headers=_HEADERS,
    )
    assert response.status_code == 201, response.text
    return cast(dict[Any, Any], response.json())


def _verify_professional_development(client: TestClient, staff_id: str, record_id: str) -> None:
    """自己研鑽実績の根拠を確認済みにする。"""
    response = client.post(
        f"/api/tenant/staff/{staff_id}/professional-development/{record_id}/verify",
        json={"verification_status": "verified"},
        headers=_HEADERS,
    )
    assert response.status_code == 200, response.text


def _assess(client: TestClient, staff_id: str, store_id: str, as_of: str) -> dict:
    """要件評価を実行する。"""
    response = client.post(
        f"/api/tenant/staff/{staff_id}/family-pharmacist-assessments",
        json={"store_id": store_id, "as_of": as_of},
        headers=_HEADERS,
    )
    assert response.status_code == 201, response.text
    return cast(dict[Any, Any], response.json())


def test_family_pharmacist_assess_finalize_and_authorization(tmp_path: Path) -> None:
    """本人充足・店舗不足・未確認根拠の分離と確定拒否・認可境界を検証する。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("店舗B", "corp-a", effective_from=date(2025, 1, 1))
        ).id

        _login(client, "corp-a", "admin")
        staff1 = _register_staff(client, "staff-1")
        _register_staff(client, "viewer-1", admin_role="corporation_viewer")
        mgr = _register_staff(client, "mgr-a", managed_store_ids=[store_a])
        other_mgr = _register_staff(client, "mgr-b", managed_store_ids=[store_b])
        _assign(client, staff1["id"], store_a)
        _assign(client, mgr["id"], store_a)
        _assign(client, other_mgr["id"], store_b)
        _register_week_attendance(client, staff1["id"], store_a, "2025-09-25")
        _register_qualification(client, staff1["id"])
        certified = _register_professional_development(
            client, staff1["id"], "certification_renewal", "認定更新"
        )
        community = _register_professional_development(
            client, staff1["id"], "community_activity", "地域活動"
        )
        _verify_professional_development(client, staff1["id"], certified["id"])
        _verify_professional_development(client, staff1["id"], community["id"])
        unverified = _register_professional_development(
            client,
            staff1["id"],
            "community_activity",
            "未確認の地域活動",
            valid_to="2025-12-31",
        )

        # AC-01: 本人要件は満たすが店舗根拠が不足し、未確認根拠が分離される。
        assessed = _assess(client, staff1["id"], store_a, _AS_OF)
        assert assessed["person_missing"] == []
        assert assessed["store_missing"] == [
            "full_time_average_tenure",
            "managing_pharmacist_tenure",
        ]
        assert assessed["unverified_evidence_ids"] == [unverified["id"]]
        assert assessed["finalized"] is False
        assert float(assessed["weekly_hours"]) == 40
        assert "通常在籍期間" in assessed["tenure_basis"]

        # AC-02: 根拠不足の状態では確定できない。
        rejected = client.post(
            f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments/"
            f"{assessed['id']}/finalize",
            headers=_HEADERS,
        )
        assert rejected.status_code == 422, rejected.text

        # 法人一般者は参照のみ可能で評価・確定は拒否される。
        _login(client, "corp-a", "viewer-1")
        listed = client.get(f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments")
        assert listed.status_code == 200, listed.text
        assert len(listed.json()) == 1
        got = client.get(
            f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments/{assessed['id']}"
        )
        assert got.status_code == 200, got.text
        denied_assess = client.post(
            f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments",
            json={"store_id": store_a, "as_of": _AS_OF},
            headers=_HEADERS,
        )
        assert denied_assess.status_code == 403
        denied_finalize = client.post(
            f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments/"
            f"{assessed['id']}/finalize",
            headers=_HEADERS,
        )
        assert denied_finalize.status_code == 403

        # 一般スタッフは参照も操作も拒否される。
        _login(client, "corp-a", "staff-1")
        assert (
            client.get(
                f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments"
            ).status_code
            == 403
        )

        # 担当店舗の店舗管理者は評価・確定できる。権限外店舗は拒否される。
        _login(client, "corp-a", "mgr-a")
        mgr_assessed_response = client.post(
            f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments/store-admin/assess",
            json={"store_id": store_a, "as_of": _AS_OF_OK},
            headers=_HEADERS,
        )
        assert mgr_assessed_response.status_code == 201, mgr_assessed_response.text
        _login(client, "corp-a", "mgr-b")
        cross_store = client.post(
            f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments/store-admin/assess",
            json={"store_id": store_a, "as_of": _AS_OF_OK},
            headers=_HEADERS,
        )
        assert cross_store.status_code == 403

        # 別法人の管理者からは存在自体が見えない。
        _login(client, "corp-b", "admin")
        cross = client.get(f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments")
        assert cross.status_code == 404

        # 全要件充足時は確定できる。未確認実績は期間外のため分離されない。
        _login(client, "corp-a", "admin")
        _register_week_attendance(client, staff1["id"], store_a, "2027-03-26")
        ok_assessed = _assess(client, staff1["id"], store_a, _AS_OF_OK)
        assert ok_assessed["person_missing"] == []
        assert ok_assessed["store_missing"] == []
        assert ok_assessed["unverified_evidence_ids"] == []
        finalized = client.post(
            f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments/"
            f"{ok_assessed['id']}/finalize",
            headers=_HEADERS,
        )
        assert finalized.status_code == 200, finalized.text
        assert finalized.json()["finalized"] is True

        # ベンダーは参照のみ可能である。
        with ExitStack() as stack:
            vendor = stack.enter_context(TestClient(app))
            _login_vendor(vendor)
            vendor_listed = vendor.get(
                f"/api/vendor/corporations/corp-a/staff/{staff1['id']}"
                "/family-pharmacist-assessments"
            )
            assert vendor_listed.status_code == 200, vendor_listed.text
            assert len(vendor_listed.json()) == 3
            vendor_got = vendor.get(
                f"/api/vendor/corporations/corp-a/staff/{staff1['id']}"
                f"/family-pharmacist-assessments/{ok_assessed['id']}"
            )
            assert vendor_got.status_code == 200, vendor_got.text
            assert vendor_got.json()["finalized"] is True


def test_store_admin_read_scope_and_inactive_actor(tmp_path: Path) -> None:
    """AC-04 / TC-04: 店舗管理者の参照は担当店舗に限られ、利用停止スタッフは操作できないこと。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("店舗B", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        staff1 = _register_staff(client, "staff-1")
        mgr = _register_staff(client, "mgr-a", managed_store_ids=[store_a])
        _register_staff(client, "mgr-b", managed_store_ids=[store_b])
        _assign(client, staff1["id"], store_a)
        _assign(client, staff1["id"], store_b)
        _assign(client, mgr["id"], store_a)

        assessed = _assess(client, staff1["id"], store_a, _AS_OF)
        assessed_b = _assess(client, staff1["id"], store_b, _AS_OF)

        # 担当外店舗の店舗管理者は詳細参照が403、一覧からも担当外店舗の評価が除外される。
        _login(client, "corp-a", "mgr-b")
        denied_get = client.get(
            f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments/{assessed['id']}"
        )
        assert denied_get.status_code == 403, denied_get.text
        listed = client.get(f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments")
        assert listed.status_code == 200, listed.text
        assert [item["store_id"] for item in listed.json()] == [store_b]
        assert listed.json()[0]["id"] == assessed_b["id"]

        # 閲覧ロールと店舗管理資格を併せ持つ利用者も、担当外店舗の評価は確定できない。
        # 登録時の同時指定は拒否されるため、閲覧ロールを後から直接付与して再現する。
        from sqlalchemy import text as _text

        grant_engine = create_app_engine(str(tmp_path / "staff-family-pharmacist.db"))
        try:
            with grant_engine.begin() as conn:
                mgr_b_user_id = conn.execute(
                    _text("SELECT id FROM auth_users WHERE login_id = 'mgr-b'")
                ).scalar_one()
                conn.execute(
                    _text(
                        "INSERT INTO auth_role_assignments "
                        "(id, user_id, role, scope_type, tenant_id, valid_from, granted_at) "
                        "VALUES ('role-dual-b-viewer', :user_id, 'tenant_viewer', 'tenant', "
                        "'corp-a', '2025-01-01T00:00:00+00:00', '2025-01-01T00:00:00+00:00')"
                    ),
                    {"user_id": mgr_b_user_id},
                )
        finally:
            grant_engine.dispose()
        denied_finalize = client.post(
            f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments/"
            f"store-admin/{assessed['id']}/finalize",
            headers=_HEADERS,
        )
        assert denied_finalize.status_code == 404, denied_finalize.text

        # 担当店舗の店舗管理者は参照できる。
        _login(client, "corp-a", "mgr-a")
        allowed_get = client.get(
            f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments/{assessed['id']}"
        )
        assert allowed_get.status_code == 200, allowed_get.text

        # 利用停止（スタッフ無効化）された店舗管理者は、既存セッションでも評価できない。
        with ExitStack() as stack:
            mgr_client = stack.enter_context(TestClient(app))
            _login(mgr_client, "corp-a", "mgr-a")
            _login(client, "corp-a", "admin")
            deactivated = client.post(
                f"/api/tenant/staff/{mgr['id']}/deactivate",
                headers=_HEADERS,
            )
            assert deactivated.status_code == 200, deactivated.text
            denied_assess = mgr_client.post(
                f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments",
                json={"store_id": store_a, "as_of": _AS_OF},
                headers=_HEADERS,
            )
            # 利用停止は認証層で401により遮断される（サービス層の403判定も防御として併存する）。
            assert denied_assess.status_code == 401, denied_assess.text


def test_invalid_identifier_formats_return_422(tmp_path: Path) -> None:
    """AC-05 / TC-05: 不正形式の店舗ID・評価IDが500でなく422になること。"""
    _app, client = _setup_app(tmp_path)
    with client:
        _login(client, "corp-a", "admin")
        staff1 = _register_staff(client, "staff-1")

        bad_store = client.post(
            f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments",
            json={"store_id": "不正な店舗ID!", "as_of": _AS_OF},
            headers=_HEADERS,
        )
        assert bad_store.status_code == 422, bad_store.text

        bad_assessment = client.post(
            f"/api/tenant/staff/{staff1['id']}/family-pharmacist-assessments/"
            "不正な評価ID!/finalize",
            headers=_HEADERS,
        )
        assert bad_assessment.status_code == 422, bad_assessment.text


def _assign_period(
    client: TestClient, staff_id: str, store_id: str, valid_from: str, valid_to: str | None
) -> None:
    """期間を指定してスタッフを店舗へ配属する。"""
    body: dict[str, object] = {
        "kind": "assignment",
        "store_id": store_id,
        "category": "regular",
        "valid_from": valid_from,
    }
    if valid_to is not None:
        body["valid_to"] = valid_to
    response = client.post(
        f"/api/tenant/staff/{staff_id}/relations",
        json=body,
        headers=_HEADERS,
    )
    assert response.status_code == 201, response.text


def test_family_pharmacist_assessment_tenure_overlap_and_leave_projection(tmp_path: Path) -> None:
    """AC-01〜AC-03: 家族薬剤師評価でも重複区間マージ・未来復職・復職後異動を正しく算定する。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("店舗B", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")

        # 1) 重複する配属区間 [1/1, 1/21) と [1/11, 2/1) はマージされ31日になる（41日にならない）。
        staff_overlap = _register_staff(client, "fp-overlap")
        _assign_period(client, staff_overlap["id"], store_a, "2025-01-01", "2025-01-21")
        _assign_period(client, staff_overlap["id"], store_a, "2025-01-11", "2025-02-01")
        overlap_assessed = _assess(client, staff_overlap["id"], store_a, "2025-01-31")
        assert "31日" in overlap_assessed["tenure_basis"], overlap_assessed

        # 2) 基準日より後の復職予定は未復職として投影され、合算されない。
        staff_future = _register_staff(client, "fp-future")
        _assign(client, staff_future["id"], store_a)
        leave_f = client.post(
            f"/api/tenant/staff/{staff_future['id']}/leave",
            json={"category": "childcare", "store_id": store_a, "start_date": "2025-04-01"},
            headers=_HEADERS,
        )
        assert leave_f.status_code == 201, leave_f.text
        ret_f = client.post(
            f"/api/tenant/staff/{staff_future['id']}/leave/{leave_f.json()['id']}/return",
            json={"return_date": "2025-12-01", "return_store_id": store_a},
            headers=_HEADERS,
        )
        assert ret_f.status_code == 200, ret_f.text
        future_assessed = _assess(client, staff_future["id"], store_a, "2025-06-01")
        assert "復職" in future_assessed["tenure_basis"], future_assessed
        assert (
            "0日" in future_assessed["tenure_basis"] or "確定" in future_assessed["tenure_basis"]
        ), future_assessed

        # 3) 別店舗復職(10/1)後に11/1から店舗Aへ異動した場合、空白期間を除き62日となる。
        staff_transfer = _register_staff(client, "fp-transfer")
        _assign_period(client, staff_transfer["id"], store_a, "2025-01-01", "2025-04-01")
        _assign_period(client, staff_transfer["id"], store_a, "2025-11-01", None)
        leave_t = client.post(
            f"/api/tenant/staff/{staff_transfer['id']}/leave",
            json={
                "category": "childcare",
                "store_id": store_a,
                "start_date": "2025-04-01",
                "end_date": "2025-09-30",
            },
            headers=_HEADERS,
        )
        assert leave_t.status_code == 201, leave_t.text
        ret_t = client.post(
            f"/api/tenant/staff/{staff_transfer['id']}/leave/{leave_t.json()['id']}/return",
            json={"return_date": "2025-10-01", "return_store_id": store_b},
            headers=_HEADERS,
        )
        assert ret_t.status_code == 200, ret_t.text
        transfer_assessed = _assess(client, staff_transfer["id"], store_a, "2026-01-01")
        assert "62日" in transfer_assessed["tenure_basis"], transfer_assessed
