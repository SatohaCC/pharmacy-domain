"""スタッフの休業・復職登録と在籍期間合算根拠の統合テスト。"""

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
    raise AssertionError(f"ログインできません: {tenant_id}/{login_id} {response.text}")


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
    db_path = tmp_path / "staff_leave.db"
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
            jwt_secret_key="test-secret-key-for-staff-leave-at-least-32",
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


def test_staff_leave_lifecycle_authorization_and_tenure(tmp_path: Path) -> None:
    """休業登録→復職登録→在籍合算根拠と権限制御を検証する。"""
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
        staff2 = _register_staff(client, "staff-2")
        _register_staff(client, "viewer-1", admin_role="corporation_viewer")
        mgr = _register_staff(client, "mgr-a", managed_store_ids=[store_a])
        _assign(client, staff1["id"], store_a)
        _assign(client, staff2["id"], store_a)
        _assign(client, mgr["id"], store_a)

        # 法人管理者が育休を登録できる。監査記録として記録者が残る。
        leave = client.post(
            f"/api/tenant/staff/{staff1['id']}/leave",
            json={
                "category": "childcare",
                "store_id": store_a,
                "start_date": "2025-04-01",
                "end_date": "2025-09-30",
            },
            headers=_HEADERS,
        )
        assert leave.status_code == 201, leave.text
        leave_id = leave.json()["id"]
        assert leave.json()["return_date"] is None
        assert leave.json()["recorded_by"] is not None

        # 期間が重なる休業は登録できない。
        overlapped = client.post(
            f"/api/tenant/staff/{staff1['id']}/leave",
            json={
                "category": "caregiving",
                "store_id": store_a,
                "start_date": "2025-09-30",
                "end_date": "2025-12-31",
            },
            headers=_HEADERS,
        )
        assert overlapped.status_code == 409

        # 休業中でも本人の認証セッションは無効化されず、権限も変わらない。
        _login(client, "corp-a", "staff-1")
        before = client.get("/api/tenant/access/me")
        assert before.status_code == 200, before.text
        before_permissions = before.json()["permissions"]

        # 一般スタッフ・法人一般者・店舗管理者は操作も参照もできない。
        for login_id in ("staff-1", "viewer-1", "mgr-a"):
            _login(client, "corp-a", login_id)
            denied_list = client.get(f"/api/tenant/staff/{staff1['id']}/leave")
            assert denied_list.status_code == 403
            denied_create = client.post(
                f"/api/tenant/staff/{staff1['id']}/leave",
                json={
                    "category": "maternity",
                    "store_id": store_a,
                    "start_date": "2026-01-01",
                },
                headers=_HEADERS,
            )
            assert denied_create.status_code == 403
            denied_tenure = client.get(
                f"/api/tenant/staff/{staff1['id']}/leave/tenure-basis",
                params={"store_id": store_a},
            )
            assert denied_tenure.status_code == 403

        # 別法人の管理者からは存在自体が見えない。
        _login(client, "corp-b", "admin")
        cross = client.get(f"/api/tenant/staff/{staff1['id']}/leave")
        assert cross.status_code == 404

        # 法人管理者が同一店舗への復職を記録する。
        _login(client, "corp-a", "admin")
        returned = client.post(
            f"/api/tenant/staff/{staff1['id']}/leave/{leave_id}/return",
            json={"return_date": "2025-10-01", "return_store_id": store_a},
            headers=_HEADERS,
        )
        assert returned.status_code == 200, returned.text
        assert returned.json()["return_date"] == "2025-10-01"

        # 同一店舗復職時は休業前後の在籍期間を合算した根拠が返る。
        tenure = client.get(
            f"/api/tenant/staff/{staff1['id']}/leave/tenure-basis",
            params={"store_id": store_a},
        )
        assert tenure.status_code == 200, tenure.text
        assert tenure.json()["carried_over"] is True
        assert tenure.json()["pre_leave_days"] == 90
        assert tenure.json()["combined_days"] == (
            tenure.json()["pre_leave_days"] + tenure.json()["post_return_days"]
        )
        assert "合算" in tenure.json()["basis"]

        # 復職しても勤務権限・操作権限は自動で復活せず、認証も継続する。
        _login(client, "corp-a", "staff-1")
        after = client.get("/api/tenant/access/me")
        assert after.status_code == 200, after.text
        assert after.json()["permissions"] == before_permissions

        # 別店舗への復職は合算しない。
        _login(client, "corp-a", "admin")
        leave2 = client.post(
            f"/api/tenant/staff/{staff2['id']}/leave",
            json={
                "category": "childcare",
                "store_id": store_a,
                "start_date": "2025-04-01",
                "end_date": "2025-09-30",
            },
            headers=_HEADERS,
        )
        assert leave2.status_code == 201, leave2.text
        returned2 = client.post(
            f"/api/tenant/staff/{staff2['id']}/leave/{leave2.json()['id']}/return",
            json={"return_date": "2025-10-01", "return_store_id": store_b},
            headers=_HEADERS,
        )
        assert returned2.status_code == 200, returned2.text
        tenure2 = client.get(
            f"/api/tenant/staff/{staff2['id']}/leave/tenure-basis",
            params={"store_id": store_a},
        )
        assert tenure2.status_code == 200, tenure2.text
        assert tenure2.json()["carried_over"] is False
        assert tenure2.json()["combined_days"] == tenure2.json()["post_return_days"]
        assert "合算しない" in tenure2.json()["basis"]


def test_vendor_staff_leave_reference(tmp_path: Path) -> None:
    """ベンダーが対象法人の休業・復職と合算根拠を参照できる。"""
    app, _ = _setup_app(tmp_path)
    with ExitStack() as stack:
        vendor = stack.enter_context(TestClient(app))
        admin = stack.enter_context(TestClient(app))
        _login_vendor(vendor)
        _login(admin, "corp-a", "admin")

        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        staff = _register_staff(admin, "staff-v")
        _assign(admin, staff["id"], store_a)
        created = admin.post(
            f"/api/tenant/staff/{staff['id']}/leave",
            json={
                "category": "maternity",
                "store_id": store_a,
                "start_date": "2025-04-01",
                "end_date": "2025-09-30",
            },
            headers=_HEADERS,
        )
        assert created.status_code == 201, created.text

        listed = vendor.get(f"/api/vendor/corporations/corp-a/staff/{staff['id']}/leave")
        assert listed.status_code == 200, listed.text
        assert len(listed.json()) == 1

        recorded = vendor.post(
            f"/api/vendor/corporations/corp-a/staff/{staff['id']}/leave/"
            f"{created.json()['id']}/return",
            json={"return_date": "2025-10-01", "return_store_id": store_a},
            headers=_HEADERS,
        )
        assert recorded.status_code == 200, recorded.text

        tenure = vendor.get(
            f"/api/vendor/corporations/corp-a/staff/{staff['id']}/leave/tenure-basis",
            params={"store_id": store_a},
        )
        assert tenure.status_code == 200, tenure.text
        assert tenure.json()["carried_over"] is True


def test_store_tenant_boundary_and_multiple_leave_tenure(tmp_path: Path) -> None:
    """他法人・存在しない店舗の拒否と、複数休業・未復職混在時の在籍期間算定を検証する。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_other = app.state.store_commands.register_store(
            RegisterStoreInput("他法人店舗", "corp-b", effective_from=date(2025, 1, 1))
        ).id

        _login(client, "corp-a", "admin")
        staff = _register_staff(client, "staff-m")
        _assign(client, staff["id"], store_a)

        # 他法人店舗・存在しない店舗での休業登録・合算根拠取得は 422 で拒否される。
        for bad_store in (store_other, "missing-store"):
            bad_leave = client.post(
                f"/api/tenant/staff/{staff['id']}/leave",
                json={
                    "category": "childcare",
                    "store_id": bad_store,
                    "start_date": "2025-04-01",
                },
                headers=_HEADERS,
            )
            assert bad_leave.status_code == 422, bad_leave.text
            bad_tenure = client.get(
                f"/api/tenant/staff/{staff['id']}/leave/tenure-basis",
                params={"store_id": bad_store},
            )
            assert bad_tenure.status_code == 422, bad_tenure.text

        # 休業 0 件時は通常在籍日数を返す。
        no_leave_tenure = client.get(
            f"/api/tenant/staff/{staff['id']}/leave/tenure-basis",
            params={"store_id": store_a, "as_of": "2025-03-31"},
        )
        assert no_leave_tenure.status_code == 200, no_leave_tenure.text
        assert no_leave_tenure.json()["carried_over"] is False
        assert no_leave_tenure.json()["combined_days"] == 90

        # 1回目休業・同一店舗復職後に、2回目休業（未復職）が進行中なら合算を確定しない。
        leave1 = client.post(
            f"/api/tenant/staff/{staff['id']}/leave",
            json={
                "category": "maternity",
                "store_id": store_a,
                "start_date": "2025-04-01",
                "end_date": "2025-06-30",
            },
            headers=_HEADERS,
        )
        assert leave1.status_code == 201, leave1.text
        ret1 = client.post(
            f"/api/tenant/staff/{staff['id']}/leave/{leave1.json()['id']}/return",
            json={"return_date": "2025-07-01", "return_store_id": store_a},
            headers=_HEADERS,
        )
        assert ret1.status_code == 200, ret1.text

        leave2 = client.post(
            f"/api/tenant/staff/{staff['id']}/leave",
            json={
                "category": "childcare",
                "store_id": store_a,
                "start_date": "2025-08-01",
            },
            headers=_HEADERS,
        )
        assert leave2.status_code == 201, leave2.text
        pending_tenure = client.get(
            f"/api/tenant/staff/{staff['id']}/leave/tenure-basis",
            params={"store_id": store_a, "as_of": "2025-10-01"},
        )
        assert pending_tenure.status_code == 200, pending_tenure.text
        assert pending_tenure.json()["carried_over"] is False
        assert pending_tenure.json()["post_return_days"] == 0
        assert pending_tenure.json()["combined_days"] == 0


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


def test_adjacent_assignment_periods_do_not_double_count(tmp_path: Path) -> None:
    """AC-01 / TC-01: 半開区間の配属期間が境界日を二重に数えないこと。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        staff = _register_staff(client, "staff-adjacent")
        # [2025-01-01, 2025-01-11) の10日と [2025-01-11, ...) の期間が接する配属。
        _assign_period(client, staff["id"], store_a, "2025-01-01", "2025-01-11")
        _assign_period(client, staff["id"], store_a, "2025-01-11", None)

        leave = client.post(
            f"/api/tenant/staff/{staff['id']}/leave",
            json={
                "category": "childcare",
                "store_id": store_a,
                "start_date": "2025-01-21",
            },
            headers=_HEADERS,
        )
        assert leave.status_code == 201, leave.text
        returned = client.post(
            f"/api/tenant/staff/{staff['id']}/leave/{leave.json()['id']}/return",
            json={"return_date": "2025-02-01", "return_store_id": store_a},
            headers=_HEADERS,
        )
        assert returned.status_code == 200, returned.text

        tenure = client.get(
            f"/api/tenant/staff/{staff['id']}/leave/tenure-basis",
            params={"store_id": store_a, "as_of": "2025-02-01"},
        )
        assert tenure.status_code == 200, tenure.text
        # 休業前は 1/1〜1/10 の10日と 1/11〜1/20 の10日で合計20日（二重計上なし）。
        assert tenure.json()["pre_leave_days"] == 20
        assert tenure.json()["carried_over"] is True


def test_future_return_is_not_treated_as_returned(tmp_path: Path) -> None:
    """AC-02 / TC-02: 基準日より後の復職予定は復職扱いにならないこと。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        staff = _register_staff(client, "staff-future-return")
        _assign(client, staff["id"], store_a)

        leave = client.post(
            f"/api/tenant/staff/{staff['id']}/leave",
            json={
                "category": "childcare",
                "store_id": store_a,
                "start_date": "2025-04-01",
            },
            headers=_HEADERS,
        )
        assert leave.status_code == 201, leave.text
        returned = client.post(
            f"/api/tenant/staff/{staff['id']}/leave/{leave.json()['id']}/return",
            json={"return_date": "2025-12-01", "return_store_id": store_a},
            headers=_HEADERS,
        )
        assert returned.status_code == 200, returned.text

        tenure = client.get(
            f"/api/tenant/staff/{staff['id']}/leave/tenure-basis",
            params={"store_id": store_a, "as_of": "2025-06-01"},
        )
        assert tenure.status_code == 200, tenure.text
        assert tenure.json()["carried_over"] is False
        assert tenure.json()["combined_days"] == 0


def test_other_store_return_then_transfer_counts_post_return_days(tmp_path: Path) -> None:
    """AC-03 / TC-03: 別店舗復職後に移ってきた場合、復職日以降の対象店舗配属を数えること。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("店舗B", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        staff = _register_staff(client, "staff-transfer")
        _assign(client, staff["id"], store_a)

        leave = client.post(
            f"/api/tenant/staff/{staff['id']}/leave",
            json={
                "category": "childcare",
                "store_id": store_a,
                "start_date": "2025-04-01",
                "end_date": "2025-09-30",
            },
            headers=_HEADERS,
        )
        assert leave.status_code == 201, leave.text
        returned = client.post(
            f"/api/tenant/staff/{staff['id']}/leave/{leave.json()['id']}/return",
            json={"return_date": "2025-10-01", "return_store_id": store_b},
            headers=_HEADERS,
        )
        assert returned.status_code == 200, returned.text

        tenure = client.get(
            f"/api/tenant/staff/{staff['id']}/leave/tenure-basis",
            params={"store_id": store_a, "as_of": "2026-01-01"},
        )
        assert tenure.status_code == 200, tenure.text
        assert tenure.json()["carried_over"] is False
        # 2025-10-01 〜 2026-01-01 の93日間（両端を含む）。
        assert tenure.json()["post_return_days"] == 93
        assert tenure.json()["combined_days"] == 93


def test_overlapping_assignment_periods_do_not_double_count(tmp_path: Path) -> None:
    """AC-01 / TC-01b: 重複する配属区間がマージされ、重複日数を二重計上しないこと。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        staff = _register_staff(client, "staff-overlap")
        # [2025-01-01, 2025-01-21)（20日）と [2025-01-11, 2025-02-01)（21日）が10日重複する。
        _assign_period(client, staff["id"], store_a, "2025-01-01", "2025-01-21")
        _assign_period(client, staff["id"], store_a, "2025-01-11", "2025-02-01")

        leave = client.post(
            f"/api/tenant/staff/{staff['id']}/leave",
            json={
                "category": "childcare",
                "store_id": store_a,
                "start_date": "2025-02-01",
            },
            headers=_HEADERS,
        )
        assert leave.status_code == 201, leave.text
        returned = client.post(
            f"/api/tenant/staff/{staff['id']}/leave/{leave.json()['id']}/return",
            json={"return_date": "2025-03-01", "return_store_id": store_a},
            headers=_HEADERS,
        )
        assert returned.status_code == 200, returned.text

        tenure = client.get(
            f"/api/tenant/staff/{staff['id']}/leave/tenure-basis",
            params={"store_id": store_a, "as_of": "2025-03-01"},
        )
        assert tenure.status_code == 200, tenure.text
        # マージ後 [2025-01-01, 2025-02-01) = 31日（マージ漏れだと41日になる）。
        assert tenure.json()["pre_leave_days"] == 31
        assert tenure.json()["carried_over"] is True


def test_other_store_return_then_later_transfer_excludes_gap_days(tmp_path: Path) -> None:
    """AC-03 / TC-03b: 別店舗復職後に日を空けて異動した場合、配属前の空白期間を数えないこと。"""
    app, client = _setup_app(tmp_path)
    with client:
        store_a = app.state.store_commands.register_store(
            RegisterStoreInput("店舗A", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        store_b = app.state.store_commands.register_store(
            RegisterStoreInput("店舗B", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        _login(client, "corp-a", "admin")
        staff = _register_staff(client, "staff-later-transfer")
        # 店舗Aの配属は休業開始で終了し、別店舗復職（10/1）の後、11/1から店舗Aへ異動する。
        _assign_period(client, staff["id"], store_a, "2025-01-01", "2025-04-01")
        _assign_period(client, staff["id"], store_a, "2025-11-01", None)

        leave = client.post(
            f"/api/tenant/staff/{staff['id']}/leave",
            json={
                "category": "childcare",
                "store_id": store_a,
                "start_date": "2025-04-01",
                "end_date": "2025-09-30",
            },
            headers=_HEADERS,
        )
        assert leave.status_code == 201, leave.text
        returned = client.post(
            f"/api/tenant/staff/{staff['id']}/leave/{leave.json()['id']}/return",
            json={"return_date": "2025-10-01", "return_store_id": store_b},
            headers=_HEADERS,
        )
        assert returned.status_code == 200, returned.text

        tenure = client.get(
            f"/api/tenant/staff/{staff['id']}/leave/tenure-basis",
            params={"store_id": store_a, "as_of": "2026-01-01"},
        )
        assert tenure.status_code == 200, tenure.text
        assert tenure.json()["carried_over"] is False
        # 2025-11-01 〜 2026-01-01 の62日間のみ（10/1〜10/31の空白31日は数えない）。
        assert tenure.json()["post_return_days"] == 62
        assert tenure.json()["combined_days"] == 62
