"""スタッフ登録とアカウントの一体性を API で検証する。"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from threading import Barrier
from typing import Any, cast

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.application.staff.relations_service import StaffRelationsService
from app.application.store.contracts import (
    RegisterFacilityLicenseInput,
    RegisterStoreInput,
    TransferStoreCorporationInput,
)
from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.auth.primitives import PlainPassword, UserDisplayName, UserEmail, UserLoginId
from app.domain.auth.value_objects import RoleName
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.config import Settings
from app.infrastructure.persistence.auth_unit_of_work import SqlAlchemyAuthUnitOfWork
from app.infrastructure.persistence.database import (
    corporations_table,
    create_app_engine,
)
from app.infrastructure.persistence.staff_repository import SqlAlchemyStaffRepository
from app.infrastructure.security.password_hasher import ScryptPasswordHasher
from app.main import create_app
from tests.sqlite_template import prepare_head_sqlite_db

_PASSWORD = "TenantExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}
_PROFILE = {"family_name": "山田", "given_name": "花子"}
_REGISTRATION = {**_PROFILE, "login_id": "staff-001", "password": _PASSWORD}


def seed_staff_admins(database_target: str) -> None:
    engine = create_app_engine(database_target)
    stamp = AwareDatetime(datetime.now(UTC))
    try:
        with engine.begin() as connection:
            for tenant, corp_key in (("corp-a", "CORPA1"), ("corp-b", "CORPB1")):
                connection.execute(
                    corporations_table.insert().values(
                        id=tenant,
                        corporation_key=corp_key,
                        category="individual",
                        name=tenant,
                        representative_name="管理者",
                        address="",
                        status="active",
                        usage_status="active",
                        created_at=stamp.value.isoformat(),
                        updated_at=stamp.value.isoformat(),
                    )
                )
        with SqlAlchemyAuthUnitOfWork(engine) as uow:
            for tenant in ("corp-a", "corp-b"):
                user = User.create_tenant_user(
                    actor_id=None,
                    user_id=UserId(f"admin-{tenant}"),
                    tenant_id=TenantId(tenant),
                    login_id=UserLoginId("admin"),
                    email=UserEmail("admin@example.com"),
                    display_name=UserDisplayName("管理者"),
                    password_hash=ScryptPasswordHasher().hash(PlainPassword(_PASSWORD)),
                    now=stamp,
                )
                uow.users.add(user)
                uow.role_assignments.add(
                    RoleAssignment.grant_to_user(
                        assignment_id=RoleAssignmentId(f"role-{tenant}"),
                        user=user,
                        role=RoleName.TENANT_ADMIN,
                        scope=user.affiliation,
                        valid_from=stamp,
                        valid_to=None,
                        granted_at=stamp,
                        granted_by=None,
                    )
                )
            uow.commit()
    finally:
        engine.dispose()


@pytest.fixture
def staff_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "staff.db"
    monkeypatch.setenv("DATABASE_PATH", str(path))
    monkeypatch.delenv("DATABASE_URL", raising=False)
    prepare_head_sqlite_db(path)
    seed_staff_admins(str(path))
    return path


def _login(client: TestClient, tenant: str, login_id: str = "admin") -> int:
    for pw in (_PASSWORD, f"{_PASSWORD}Changed1"):
        res = client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "tenant_id": tenant,
                "login_id": login_id,
                "password": pw,
            },
        )
        if res.status_code == 200:
            if res.json()["user"].get("must_change_password"):
                changed = client.post(
                    "/api/auth/change-password",
                    json={
                        "current_password": pw,
                        "new_password": f"{_PASSWORD}Changed1",
                    },
                )
                assert changed.status_code == 200, changed.text
            return 200
    return cast(int, res.status_code)


def _register_store(
    app: object, name: str, corporation_id: str = "corp-a", effective_from: date = date(2025, 1, 1)
) -> str:
    """法人配下の店舗を登録して ID を返すテスト用ヘルパー。"""
    result = app.state.store_commands.register_store(  # type: ignore[attr-defined]
        RegisterStoreInput(name, corporation_id, effective_from=effective_from)
    )
    return cast(str, result.id)


def _register_staff(client: TestClient, login_id: str = "staff-001", **extra: object) -> dict:
    """スタッフを登録して応答 JSON を返すテスト用ヘルパー。"""
    res = client.post(
        "/api/tenant/staff", json={**_PROFILE, "login_id": login_id, "password": _PASSWORD, **extra}
    )
    assert res.status_code == 201, res.text
    return cast(dict[Any, Any], res.json())


def test_staff_lifecycle_and_tenant_boundary(staff_db: Path) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with (
        TestClient(app, headers=_HEADERS) as admin,
        TestClient(app, headers=_HEADERS) as other,
        TestClient(app, headers=_HEADERS) as staff,
    ):
        assert admin.get("/api/tenant/staff").status_code == 401
        assert _login(admin, "corp-a") == 200
        assert admin.post("/api/tenant/staff", json=_PROFILE).status_code == 422
        too_long = admin.post(
            "/api/tenant/staff",
            json={**_REGISTRATION, "family_name": "山" * 60, "given_name": "田" * 40},
        )
        assert too_long.status_code == 422
        assert too_long.json()["details"] == {"field": "given_name"}
        registered = admin.post("/api/tenant/staff", json=_REGISTRATION)
        assert registered.status_code == 201, registered.text
        person = registered.json()
        route = f"/api/tenant/staff/{person['id']}"
        assert person["contact"] is None
        assert "password" not in person
        assert admin.get("/api/tenant/staff").json() == [person]
        assert admin.post("/api/tenant/staff", json=_REGISTRATION).status_code == 409
        assert (
            admin.post(
                "/api/tenant/staff", json={**_REGISTRATION, "login_id": "STAFF-001"}
            ).status_code
            == 409
        )
        assert (
            admin.post(
                "/api/tenant/staff", json={**_REGISTRATION, "login_id": "bad id"}
            ).status_code
            == 422
        )
        assert _login(staff, "corp-a", "staff-001") == 200
        assert staff.get("/api/tenant/staff").status_code == 403
        assert _login(other, "corp-b") == 200
        assert other.get("/api/tenant/staff").json() == []
        assert other.patch(route, json=_PROFILE).status_code == 404
        assert other.post(f"{route}/deactivate").status_code == 404
        same_login_id = other.post("/api/tenant/staff", json=_REGISTRATION)
        assert same_login_id.status_code == 201, same_login_id.text
        assert same_login_id.json()["user_id"] != person["user_id"]
        assert same_login_id.json()["id"] != person["id"]
        updated = admin.patch(route, json={**_PROFILE, "given_name": "太郎"})
        assert updated.status_code == 200, updated.text
        assert updated.json()["given_name"] == "太郎"
        # TC-04: 既存ユーザーの login_id 変更試行は拒否され、元の login_id が維持される。
        login_id_change = admin.patch(
            route, json={**_PROFILE, "given_name": "花子", "login_id": "changed-001"}
        )
        assert login_id_change.status_code == 422
        assert _login(staff, "corp-a", "changed-001") == 401
        assert _login(staff, "corp-a", "staff-001") == 200
        disabled = admin.post(f"{route}/deactivate")
        assert disabled.status_code == 200, disabled.text
        assert disabled.json()["active"] is False
        assert staff.get("/api/auth/me").status_code == 401
        assert staff.post("/api/auth/refresh").status_code == 401
        assert _login(staff, "corp-a", "staff-001") == 401
        # TC-04: 利用停止（disabled）済みアカウントの login_id も再利用不可。
        reused = admin.post("/api/tenant/staff", json=_REGISTRATION)
        assert reused.status_code == 409
        assert reused.json()["code"] == "DUPLICATE_USER_LOGIN_ID"
        assert len(admin.get("/api/tenant/staff").json()) == 1


def test_staff_write_failure_rolls_back_account(
    staff_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_repository: SqlAlchemyStaffRepository, _staff: object) -> None:
        raise RuntimeError("スタッフ保存失敗")

    monkeypatch.setattr(SqlAlchemyStaffRepository, "add", fail)
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS, raise_server_exceptions=False) as client:
        assert _login(client, "corp-a") == 200
        assert client.post("/api/tenant/staff", json=_REGISTRATION).status_code == 500
        assert client.get("/api/tenant/staff").json() == []
        assert _login(client, "corp-a", "staff-001") == 401
    engine = create_app_engine(str(staff_db))
    try:
        with SqlAlchemyAuthUnitOfWork(engine) as uow:
            assert (
                uow.users.get_by_login_id_in_tenant(UserLoginId("staff-001"), TenantId("corp-a"))
                is None
            )
    finally:
        engine.dispose()


def test_staff_migration_refuses_downgrade_with_registered_staff(staff_db: Path) -> None:
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        assert _login(client, "corp-a") == 200
        assert (
            client.post(
                "/api/tenant/staff",
                json={**_REGISTRATION, "email": "staff@example.com"},
            ).status_code
            == 201
        )

        with pytest.raises(RuntimeError, match="スタッフが登録されている"):
            command.downgrade(config, "0017_corporation_store_brands")

        assert len(client.get("/api/tenant/staff").json()) == 1


def test_staff_relations_preserve_effective_and_recorded_history(staff_db: Path) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        stores = app.state.store_commands
        first = stores.register_store(
            RegisterStoreInput("本店", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        second = stores.register_store(
            RegisterStoreInput("支店", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        outside = stores.register_store(
            RegisterStoreInput("他法人店", "corp-b", effective_from=date(2025, 1, 1))
        ).id
        assert _login(client, "corp-a") == 200
        person = client.post("/api/tenant/staff", json=_REGISTRATION).json()
        url = f"/api/tenant/staff/{person['id']}/relations"
        assignment = {
            "kind": "assignment",
            "category": "regular",
            "store_id": first,
            "valid_from": "2025-02-01",
        }

        assert client.post(url, json={**assignment, "store_id": outside}).status_code == 422
        assert client.post(url, json={**assignment, "category": "primary"}).status_code == 422
        first_result = client.post(url, json=assignment)
        assert first_result.status_code == 201, first_result.text
        before = first_result.json()
        assert before["recorded_by"] == "admin-corp-a"
        assert (
            client.post(
                url, json={**assignment, "store_id": second, "category": "support"}
            ).status_code
            == 201
        )
        contract = client.post(
            url, json={"kind": "contract", "category": "雇用", "valid_from": "2025-01-01"}
        )
        assert contract.status_code == 201, contract.text
        assert len(client.get(url, params={"as_of": "2025-03-01"}).json()) == 3

        route = f"{url}/{before['id']}"
        corrected = client.put(route, json={**assignment, "category": "support"})
        assert corrected.status_code == 200, corrected.text
        assert corrected.json()["id"] == before["id"]
        past = client.get(
            url, params={"as_of": "2025-04-01", "recorded_as_of": before["recorded_at"]}
        )
        assert [item["category"] for item in past.json() if item["id"] == before["id"]] == [
            "regular"
        ]
        changed = client.post(
            f"{route}/change",
            json={**assignment, "valid_from": "2025-04-01", "category": "other"},
        )
        assert changed.status_code == 201, changed.text
        before_change = client.get(url, params={"as_of": "2025-03-31"}).json()
        after_change = client.get(url, params={"as_of": "2025-04-01"}).json()
        assert any(
            item["id"] == before["id"] and item["category"] == "support" for item in before_change
        )
        assert not any(item["id"] == before["id"] for item in after_change)
        assert any(item["id"] == changed.json()["id"] for item in after_change)

        contract_route = f"{url}/{contract.json()['id']}/end"
        assert client.post(contract_route, json={"end_date": "2025-05-01"}).status_code == 200
        assert len(client.get(url, params={"as_of": "2025-05-01"}).json()) == 2
        assert _login(client, "corp-a", "staff-001") == 200
        assert client.get("/api/auth/me").json()["roles"] == []
        assert _login(client, "corp-b") == 200
        assert client.get(url, params={"as_of": "2025-04-01"}).status_code == 404


def test_transferred_store_does_not_reactivate_old_assignment(staff_db: Path) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        stores = app.state.store_commands
        store_id = stores.register_store(
            RegisterStoreInput("譲渡店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        assert _login(client, "corp-a") == 200
        person = client.post("/api/tenant/staff", json=_REGISTRATION).json()
        url = f"/api/tenant/staff/{person['id']}/relations"
        assignment = {
            "kind": "assignment",
            "category": "support",
            "store_id": store_id,
            "valid_from": "2025-02-01",
        }
        created = client.post(url, json=assignment)
        assert created.status_code == 201, created.text
        stores.transfer_corporation(
            store_id, TransferStoreCorporationInput("corp-b", effective_date=date(2025, 3, 1))
        )
        stores.transfer_corporation(
            store_id, TransferStoreCorporationInput("corp-a", effective_date=date(2025, 4, 1))
        )

        assert client.get(url, params={"as_of": "2025-02-28"}).json() == [created.json()]
        assert client.get(url, params={"as_of": "2025-03-01"}).json() == []
        assert client.get(url, params={"as_of": "2025-04-01"}).json() == []
        assert client.post(url, json=assignment).status_code == 422
        assert (
            client.post(
                url, json={**assignment, "valid_from": "2025-02-01", "valid_to": "2025-03-01"}
            ).status_code
            == 201
        )


def test_staff_recorded_cutoff_respects_order_when_clock_repeats(
    staff_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        assert _login(client, "corp-a") == 200
        person = client.post("/api/tenant/staff", json=_REGISTRATION).json()
        url = f"/api/tenant/staff/{person['id']}/relations"
        service: StaffRelationsService = app.state.staff_relations_service
        stamp = datetime.now(UTC)
        monkeypatch.setattr(service._clock, "now", lambda: stamp)
        body = {"kind": "contract", "category": "雇用", "valid_from": "2025-01-01"}

        original = client.post(url, json=body).json()
        correction = client.put(f"{url}/{original['id']}", json={**body, "category": "派遣"}).json()
        added = client.post(url, json={**body, "category": "委託"}).json()

        assert original["recorded_at"] < correction["recorded_at"] < added["recorded_at"]
        at_original = client.get(
            url, params={"as_of": "2025-02-01", "recorded_as_of": original["recorded_at"]}
        )
        assert at_original.json() == [original]


def test_staff_recorded_cutoff_includes_ownership_used_when_recording(
    staff_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        assert _login(client, "corp-a") == 200
        person = client.post("/api/tenant/staff", json=_REGISTRATION).json()
        url = f"/api/tenant/staff/{person['id']}/relations"
        stamp = datetime.now(UTC)

        class FixedClock:
            def now(self) -> datetime:
                return stamp

        service: StaffRelationsService = app.state.staff_relations_service
        monkeypatch.setattr(service, "_clock", FixedClock())
        store = app.state.store_commands.register_store(
            RegisterStoreInput("本店", "corp-a", effective_from=date(2025, 1, 1))
        )
        created = client.post(
            url,
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": store.id,
                "valid_from": "2025-02-01",
            },
        )
        assert created.status_code == 201, created.text
        item = created.json()

        snapshot = client.get(
            url, params={"as_of": "2025-02-01", "recorded_as_of": item["recorded_at"]}
        )
        assert snapshot.json() == [item]


def test_qualification_correction_preserves_history_and_tenant_boundary(staff_db: Path) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        assert _login(client, "corp-a") == 200
        person = client.post("/api/tenant/staff", json=_REGISTRATION).json()
        url = f"/api/tenant/staff/{person['id']}/qualifications"
        request = {
            "kind": "保険薬剤師",
            "identifier": "資格-123",
            "experience_years": "5.25",
            "valid_from": "2025-01-01",
            "valid_to": "2025-12-31",
        }

        assert client.post(url, json={**request, "experience_years": "-1"}).status_code == 422
        assert client.post(url, json={**request, "confirmed": True}).status_code == 422
        extreme_cutoff = client.get(
            url,
            params={"as_of": "2025-03-01", "recorded_as_of": "0001-01-01T00:00:00+01:00"},
        )
        assert extreme_cutoff.status_code == 422
        initial = client.post(url, json=request)
        assert initial.status_code == 201, initial.text
        original = initial.json()
        assert original["recorded_by"] == "admin-corp-a"
        assert original["identifier"] == "資格-123"
        assert original["experience_years"] == "5.25"
        assert client.get(url, params={"as_of": "2025-12-31"}).json() == []

        route = f"{url}/{original['id']}"
        updated = client.put(route, json={**request, "experience_years": "6.5", "valid_to": None})
        assert updated.status_code == 200, updated.text
        assert updated.json()["id"] == original["id"]
        assert client.get(url, params={"as_of": "2026-01-01"}).json() == [updated.json()]
        historical = client.get(
            url, params={"as_of": "2025-03-01", "recorded_as_of": original["recorded_at"]}
        )
        assert historical.json() == [original]

        assert _login(client, "corp-b") == 200
        assert client.get(url, params={"as_of": "2026-01-01"}).status_code == 404
        assert client.put(route, json=request).status_code == 404


def test_store_schedule_access_is_explicit_and_ends_at_transfer(
    staff_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(Settings(database_path=str(staff_db)))

    class Clock:
        instant = datetime.now(UTC)

        def now(self) -> datetime:
            return self.instant

    clock = Clock()
    today = clock.instant.astimezone(JAPAN_TIME).date()
    transfer_day = today + timedelta(days=1)
    reacquisition_day = today + timedelta(days=2)
    with TestClient(app, headers=_HEADERS) as client:
        stores = app.state.store_commands
        store_id = stores.register_store(
            RegisterStoreInput("譲渡店舗", "corp-a", effective_from=today)
        ).id
        other_store = stores.register_store(
            RegisterStoreInput("別店舗", "corp-a", effective_from=today)
        ).id
        assert _login(client, "corp-a") == 200
        person = client.post("/api/tenant/staff", json=_REGISTRATION).json()
        assignment = {
            "kind": "assignment",
            "category": "support",
            "store_id": store_id,
            "valid_from": today.isoformat(),
            "valid_to": transfer_day.isoformat(),
        }
        staff = f"/api/tenant/staff/{person['id']}"
        assert client.post(f"{staff}/relations", json=assignment).status_code == 201
        url = f"/api/tenant/stores/{store_id}/schedule"
        body = {
            "data": {"weekly": [{"weekday": 1, "intervals": [{"start": "09:00", "end": "18:00"}]}]}
        }
        user_id = person["user_id"]
        legacy_grant = f"{staff}/store-schedule-access/{store_id}"

        # 旧スタッフ営業時間個別付与エンドポイントは廃止（404）
        assert client.put(legacy_grant).status_code == 404
        assert client.delete(legacy_grant).status_code == 404

        # 法人管理者は追加付与なしで営業時間を参照・登録できる
        assert client.post(url, json=body).status_code == 201
        assert client.get(url).json()["weekly"][0]["weekday"] == 1

        # 店舗配属のみの店舗一般者、および store_settings_manage なしの店舗管理者は 403 拒否
        assert _login(client, "corp-a", _REGISTRATION["login_id"]) == 200
        assert client.get(url).status_code == 403
        assert client.post(url, json=body).status_code == 403

        assert _login(client, "corp-a") == 200
        assert (
            client.put(f"/api/tenant/access/accounts/{user_id}/store-admins/{store_id}").status_code
            == 200
        )
        assert _login(client, "corp-a", _REGISTRATION["login_id"]) == 200
        assert client.get(url).status_code == 403
        assert client.post(url, json=body).status_code == 403

        # 店舗管理者 + store_settings_manage 付与で対象店舗のみ許可（別店舗・他法人は 403）
        assert _login(client, "corp-a") == 200
        clock.instant = datetime.now(UTC)
        monkeypatch.setattr(app.state.staff_schedule_service, "_clock", clock)
        monkeypatch.setattr(app.state.tenant_access_service, "_clock", clock)
        monkeypatch.setattr(stores, "_clock", clock)
        assert (
            client.post(
                f"/api/tenant/access/accounts/{user_id}/permissions/grant",
                json={
                    "operation": "store_settings_manage",
                    "target_scope": "store",
                    "store_id": store_id,
                },
            ).status_code
            == 200
        )
        assert _login(client, "corp-a", _REGISTRATION["login_id"]) == 200
        assert client.get(f"/api/tenant/stores/{other_store}/schedule").status_code == 403
        updated_body = {
            "data": {"weekly": [{"weekday": 2, "intervals": [{"start": "10:00", "end": "19:00"}]}]}
        }
        result = client.post(url, json=updated_body)
        assert result.status_code == 201, result.text
        assert result.json()["recorded_by"] == user_id
        assert client.get(url).json()["weekly"][0]["weekday"] == 2

        # 法人一般者（tenant_viewer）は参照のみ許可・更新は 403 拒否でデータ不変
        assert _login(client, "corp-a") == 200
        assert (
            client.post(
                "/api/tenant/staff",
                json={
                    **_PROFILE,
                    "login_id": "viewer-002",
                    "password": _PASSWORD,
                    "admin_role": "corporation_viewer",
                },
            ).status_code
            == 201
        )
        clock.instant = datetime.now(UTC)
        assert _login(client, "corp-a", "viewer-002") == 200
        assert client.get(url).status_code == 200
        assert client.post(url, json=body).status_code == 403
        assert client.get(url).json()["weekly"][0]["weekday"] == 2

        # 他テナントからは 403 拒否
        assert _login(client, "corp-b") == 200
        assert client.get(url).status_code == 403
        assert client.post(url, json=body).status_code == 403

        # 店舗が他法人へ譲渡・再取得された場合は旧所属期間中の権限が失効する
        assert _login(client, "corp-a", _REGISTRATION["login_id"]) == 200
        clock.instant += timedelta(days=1)
        stores.transfer_corporation(
            store_id, TransferStoreCorporationInput("corp-b", effective_date=transfer_day)
        )
        assert client.post(url, json=body).status_code == 403
        clock.instant += timedelta(days=1)
        stores.transfer_corporation(
            store_id, TransferStoreCorporationInput("corp-a", effective_date=reacquisition_day)
        )
        assert client.get(url).status_code == 403

        # 店舗設定権限の取消で即 403 になること（法人管理者権限確認用）
        assert _login(client, "corp-a") == 200
        assert (
            client.delete(
                f"/api/tenant/access/accounts/{user_id}/store-admins/{store_id}"
            ).status_code
            == 200
        )
        assert _login(client, "corp-a", _REGISTRATION["login_id"]) == 200
        assert client.get(url).status_code == 403


def test_staff_appointment_remains_effective_across_license_renewal(staff_db: Path) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        stores = app.state.store_commands
        a = stores.register_store(
            RegisterStoreInput("就任先", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        b = stores.register_store(
            RegisterStoreInput("別店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        foreign = stores.register_store(
            RegisterStoreInput("他法人店舗", "corp-b", effective_from=date(2025, 1, 1))
        ).id
        licenses = app.state.facility_licenses
        license_input = RegisterFacilityLicenseInput(
            kind="pharmacy_opening",
            holder="管理者",
            issuer="都知事",
            number="開設1",
            valid_from=date(2025, 1, 1),
            valid_to=None,
            expires_on=None,
            confirmed=True,
            predecessor_id=None,
            evidence=None,
            recorded_by="admin-corp-a",
        )
        first_license = licenses.register_facility_license(a, license_input)
        assert _login(client, "corp-a") == 200
        candidates = client.get("/api/tenant/staff/appointment-stores")
        assert candidates.status_code == 200
        assert {item["id"] for item in candidates.json()} == {a, b}
        staff = client.post("/api/tenant/staff", json=_REGISTRATION)
        assert staff.status_code == 201, staff.text
        qual = client.post(
            f"/api/tenant/staff/{staff.json()['id']}/qualifications",
            json={
                "kind": "薬剤師",
                "identifier": "PH-TEST-1",
                "experience_years": "5",
                "valid_from": "2020-01-01",
            },
        )
        assert qual.status_code == 201, qual.text
        url = f"/api/tenant/staff/{staff.json()['id']}/appointments"
        data = {
            "store_id": a,
            "valid_from": "2025-02-01",
            "valid_to": "2025-06-01",
            "tenure_from": "2025-01-01",
            "weekly_hours": "32.5",
        }

        assert client.post(url, json={**data, "store_id": foreign}).status_code == 422
        assert client.post(url, json={**data, "declaration": "confirmed"}).status_code == 422
        initial = client.post(url, json=data)
        assert initial.status_code == 201, initial.text
        initial_body = initial.json()
        assert initial_body["recorded_by"] == "admin-corp-a"
        assert initial_body["data"]["weekly_hours"] == "32.5"

        second_license = licenses.register_facility_license(
            a,
            replace(
                license_input,
                number="開設2",
                valid_from=date(2025, 4, 1),
                predecessor_id=first_license.id,
            ),
        )
        assert second_license.id != first_license.id
        assert client.get(url, params={"as_of": "2025-04-01"}).json() == [initial_body]
        assert client.post(url, json={**data, "store_id": b}).status_code == 409
        adjacent = client.post(
            url, json={**data, "store_id": b, "valid_from": "2025-06-01", "valid_to": None}
        )
        assert adjacent.status_code == 201, adjacent.text
        assert client.get(url, params={"as_of": "2025-06-01"}).json() == [adjacent.json()]

        detail = f"{url}/{initial_body['id']}"
        declared = client.put(detail, json={**data, "declaration": "declared"})
        assert declared.status_code == 200, declared.text
        confirmed = client.put(detail, json={**data, "declaration": "confirmed"})
        assert confirmed.status_code == 200, confirmed.text
        assert client.get(url, params={"as_of": "2025-04-01"}).json() == [confirmed.json()]
        previous = client.get(
            url,
            params={"as_of": "2025-04-01", "recorded_as_of": declared.json()["recorded_at"]},
        )
        assert previous.json() == [declared.json()]

        corrected = client.put(detail, json={**data, "weekly_hours": "33"})
        assert corrected.status_code == 200, corrected.text
        assert corrected.json()["data"]["declaration"] == "confirmed"

        assert _login(client, "corp-b") == 200
        assert client.get(url, params={"as_of": "2025-04-01"}).status_code == 404


@pytest.mark.parametrize("transfer_day", [date(2025, 1, 15), date(2025, 3, 1)])
def test_appointment_cutoff_includes_transfer_ending_previous_appointment(
    staff_db: Path, monkeypatch: pytest.MonkeyPatch, transfer_day: date
) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        stores = app.state.store_commands
        original = stores.register_store(
            RegisterStoreInput("旧店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        replacement = stores.register_store(
            RegisterStoreInput("新店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        assert _login(client, "corp-a") == 200
        person = client.post("/api/tenant/staff", json=_REGISTRATION)
        assert person.status_code == 201, person.text
        qual = client.post(
            f"/api/tenant/staff/{person.json()['id']}/qualifications",
            json={
                "kind": "薬剤師",
                "identifier": "PH-TEST-2",
                "experience_years": "5",
                "valid_from": "2020-01-01",
            },
        )
        assert qual.status_code == 201, qual.text
        path = f"/api/tenant/staff/{person.json()['id']}/appointments"
        data = {
            "store_id": original,
            "valid_from": "2025-02-01",
            "tenure_from": "2025-01-01",
            "weekly_hours": "40",
        }
        before_transfer = client.post(path, json=data)
        assert before_transfer.status_code == 201, before_transfer.text

        class TransferClock:
            def now(self) -> datetime:
                return transfer_time

        transfer_time = datetime.now(UTC) + timedelta(minutes=10)
        monkeypatch.setattr(stores, "_clock", TransferClock())
        stores.transfer_corporation(
            original, TransferStoreCorporationInput("corp-b", effective_date=transfer_day)
        )
        as_of = max(transfer_day, date(2025, 2, 1)).isoformat()
        after_transfer = client.post(
            path, json={**data, "store_id": replacement, "valid_from": as_of}
        )
        assert after_transfer.status_code == 201, after_transfer.text

        # 遡及譲渡後、譲受法人 corp-b 側は譲渡前の旧就任と期間が重なっても競合せず任命できる
        if transfer_day == date(2025, 1, 15):
            with TestClient(app, headers=_HEADERS) as corp_b_client:
                assert _login(corp_b_client, "corp-b") == 200
                b_person = corp_b_client.post(
                    "/api/tenant/staff",
                    json={**_REGISTRATION, "login_id": "corp-b-mgr"},
                )
                assert b_person.status_code == 201, b_person.text
                b_staff_id = b_person.json()["id"]
                b_qual = corp_b_client.post(
                    f"/api/tenant/staff/{b_staff_id}/qualifications",
                    json={
                        "kind": "薬剤師",
                        "identifier": "PH-CORPB-1",
                        "experience_years": "5",
                        "valid_from": "2020-01-01",
                    },
                )
                assert b_qual.status_code == 201, b_qual.text
                b_appt = corp_b_client.post(
                    f"/api/tenant/staff/{b_staff_id}/appointments",
                    json={
                        "store_id": original,
                        "valid_from": "2025-01-20",
                        "tenure_from": "2025-01-20",
                        "weekly_hours": "40",
                    },
                )
                assert b_appt.status_code == 201, b_appt.text
        assert datetime.fromisoformat(after_transfer.json()["recorded_at"]) >= transfer_time
        assert client.get(
            path,
            params={
                "as_of": as_of,
                "recorded_as_of": after_transfer.json()["recorded_at"],
            },
        ).json() == [after_transfer.json()]
        assert client.get(
            path,
            params={
                "as_of": as_of,
                "recorded_as_of": before_transfer.json()["recorded_at"],
            },
        ).json() == [before_transfer.json()]


def test_appointment_enforces_single_managing_pharmacist_per_store(staff_db: Path) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        stores = app.state.store_commands
        store_a = stores.register_store(
            RegisterStoreInput("専任検証店", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        assert _login(client, "corp-a") == 200

        staff_1 = client.post("/api/tenant/staff", json={**_REGISTRATION, "login_id": "mp-staff-1"})
        staff_2 = client.post("/api/tenant/staff", json={**_REGISTRATION, "login_id": "mp-staff-2"})
        assert staff_1.status_code == 201 and staff_2.status_code == 201
        id_1 = staff_1.json()["id"]
        id_2 = staff_2.json()["id"]

        for sid, ident in ((id_1, "PH-EX-1"), (id_2, "PH-EX-2")):
            qual = client.post(
                f"/api/tenant/staff/{sid}/qualifications",
                json={
                    "kind": "薬剤師",
                    "identifier": ident,
                    "experience_years": "5",
                    "valid_from": "2020-01-01",
                },
            )
            assert qual.status_code == 201, qual.text

        url_1 = f"/api/tenant/staff/{id_1}/appointments"
        url_2 = f"/api/tenant/staff/{id_2}/appointments"
        first = client.post(
            url_1,
            json={
                "store_id": store_a,
                "valid_from": "2026-04-01",
                "tenure_from": "2025-01-01",
                "weekly_hours": "40",
            },
        )
        assert first.status_code == 201, first.text

        # AC-03-1 / TC-01: 同一店舗・重複期間の別スタッフ就任は 409 拒否される。
        overlap_other = client.post(
            url_2,
            json={
                "store_id": store_a,
                "valid_from": "2026-05-01",
                "tenure_from": "2025-01-01",
                "weekly_hours": "40",
            },
        )
        assert overlap_other.status_code == 409
        assert client.get(url_2, params={"as_of": "2026-05-01"}).json() == []

        # AC-03-3 / TC-03: 同一スタッフ・同一店舗での重複新規就任も 409 拒否される。
        overlap_same = client.post(
            url_1,
            json={
                "store_id": store_a,
                "valid_from": "2026-05-01",
                "tenure_from": "2025-01-01",
                "weekly_hours": "40",
            },
        )
        assert overlap_same.status_code == 409

        # AC-03-2 / TC-02: 前任者を 2026-05-01 で終了させれば、同日開始で後任者が登録できる。
        ended = client.put(
            f"{url_1}/{first.json()['id']}",
            json={
                "store_id": store_a,
                "valid_from": "2026-04-01",
                "valid_to": "2026-05-01",
                "tenure_from": "2025-01-01",
                "weekly_hours": "40",
            },
        )
        assert ended.status_code == 200, ended.text

        handover = client.post(
            url_2,
            json={
                "store_id": store_a,
                "valid_from": "2026-05-01",
                "tenure_from": "2025-01-01",
                "weekly_hours": "40",
            },
        )
        assert handover.status_code == 201, handover.text

        # 店舗譲渡後は旧法人の就任記録（valid_to=None）と衝突せず、譲渡先法人で新規就任できる。
        stores.transfer_corporation(
            store_a, TransferStoreCorporationInput("corp-b", effective_date=date(2026, 6, 1))
        )
        assert _login(client, "corp-b") == 200
        staff_b = client.post("/api/tenant/staff", json={**_REGISTRATION, "login_id": "mp-staff-b"})
        assert staff_b.status_code == 201, staff_b.text
        qual_b = client.post(
            f"/api/tenant/staff/{staff_b.json()['id']}/qualifications",
            json={
                "kind": "薬剤師",
                "identifier": "PH-EX-B",
                "experience_years": "5",
                "valid_from": "2020-01-01",
            },
        )
        assert qual_b.status_code == 201, qual_b.text
        transferred = client.post(
            f"/api/tenant/staff/{staff_b.json()['id']}/appointments",
            json={
                "store_id": store_a,
                "valid_from": "2026-06-01",
                "tenure_from": "2026-06-01",
                "weekly_hours": "40",
            },
        )
        assert transferred.status_code == 201, transferred.text


def test_staff_work_rejects_concurrent_overlap_and_retains_corrections(staff_db: Path) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        stores = app.state.store_commands
        first = stores.register_store(
            RegisterStoreInput("一号店", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        second = stores.register_store(
            RegisterStoreInput("二号店", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        foreign = stores.register_store(
            RegisterStoreInput("別法人店舗", "corp-b", effective_from=date(2025, 1, 1))
        ).id
        assert _login(client, "corp-a") == 200
        person = client.post("/api/tenant/staff", json=_REGISTRATION)
        assert person.status_code == 201, person.text
        path = f"/api/tenant/staff/{person.json()['id']}/work-records"
        data = {
            "store_id": first,
            "kind": "planned",
            "span": {"start": "2025-04-01T22:00:00+09:00", "end": "2025-04-02T02:00:00+09:00"},
            "breaks": [{"start": "2025-04-01T23:50:00+09:00", "end": "2025-04-02T00:10:00+09:00"}],
        }
        planned = client.post(path, json=data)
        assert planned.status_code == 201, planned.text
        assert planned.json()["data"]["confirmed"] is False
        assert client.get(path).json() == [planned.json()]
        assert client.post(path, json={**data, "confirmed": True}).status_code == 422
        assert client.post(path, json={**data, "store_id": foreign}).status_code == 422

        barrier = Barrier(2)

        def record(store_id: str) -> int:
            barrier.wait(timeout=5)
            return cast(
                int,
                client.post(
                    path, json={**data, "kind": "actual", "store_id": store_id, "confirmed": True}
                ).status_code,
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            statuses = sorted(pool.map(record, (first, second)))
        assert statuses == [201, 409]

        saved = next(item for item in client.get(path).json() if item["data"]["kind"] == "actual")
        other = second if saved["data"]["store_id"] == first else first
        next_shift = {
            "store_id": other,
            "kind": "actual",
            "span": {"start": "2025-04-02T02:00:00+09:00", "end": "2025-04-02T06:00:00+09:00"},
        }
        added = client.post(path, json=next_shift)
        assert added.status_code == 201, added.text
        detail = f"{path}/{added.json()['id']}"
        correction = {
            **next_shift,
            "span": {"start": "2025-04-02T02:00:00+09:00", "end": "2025-04-02T05:30:00+09:00"},
            "confirmed": True,
        }
        assert client.put(detail, json=correction).status_code == 422
        no_confirmation = {key: value for key, value in correction.items() if key != "confirmed"}
        assert (
            client.put(
                detail, json={**no_confirmation, "correction_reason": "退勤時刻を訂正"}
            ).status_code
            == 422
        )
        revised = client.put(detail, json={**correction, "correction_reason": "退勤時刻を訂正"})
        assert revised.status_code == 200, revised.text
        assert revised.json()["correction_reason"] == "退勤時刻を訂正"
        assert revised.json()["data"]["confirmed"] is True
        assert client.get(f"{detail}/history").json() == [added.json(), revised.json()]
        cutoff = client.get(path, params={"recorded_as_of": added.json()["recorded_at"]})
        assert added.json() in cutoff.json()
        assert revised.json() not in cutoff.json()
        stores.transfer_corporation(
            first, TransferStoreCorporationInput("corp-b", effective_date=date(2025, 5, 1))
        )
        midnight = {
            "store_id": first,
            "kind": "actual",
            "span": {"start": "2025-04-30T23:00:00+09:00", "end": "2025-05-01T00:00:00+09:00"},
        }
        assert client.post(path, json=midnight).status_code == 201
        beyond_transfer = {
            **midnight,
            "span": {**midnight["span"], "end": "2025-05-01T00:00:01+09:00"},
        }
        assert client.post(path, json=beyond_transfer).status_code == 422

        assert _login(client, "corp-b") == 200
        assert client.get(f"{detail}/history").status_code == 404


def test_managing_pharmacist_assessment_uses_notification_and_effective_records(
    staff_db: Path,
) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        store = app.state.store_commands.register_store(
            RegisterStoreInput("判定店舗", "corp-a", effective_from=date(2024, 1, 1))
        ).id
        assert _login(client, "corp-a") == 200
        person = client.post("/api/tenant/staff", json=_REGISTRATION)
        assert person.status_code == 201, person.text
        staff = f"/api/tenant/staff/{person.json()['id']}"
        ph_qual = client.post(
            f"{staff}/qualifications",
            json={
                "kind": "薬剤師",
                "identifier": "PH-TEST-3",
                "experience_years": "5",
                "valid_from": "2020-01-01",
            },
        )
        assert ph_qual.status_code == 201, ph_qual.text
        assessment = f"{staff}/appointments/assessment"
        params = {"store_id": store, "as_of": "2025-04-01", "notification_status": "notified"}
        unavailable = client.get(
            assessment, params={**params, "notification_status": "not_notified"}
        )
        assert unavailable.status_code == 200, unavailable.text
        assert unavailable.json()["status"] == "not_applicable"
        assert client.get(assessment, params=params).json()["missing"] == ["appointment"]
        appointment = client.post(
            f"{staff}/appointments",
            json={
                "store_id": store,
                "valid_from": "2025-01-01",
                "tenure_from": "2024-04-01",
                "weekly_hours": "32",
            },
        )
        assert appointment.status_code == 201, appointment.text
        qualification = {
            "kind": "保険薬剤師",
            "identifier": "登録番号1",
            "experience_years": "5",
            "valid_from": "2025-04-01",
            "valid_to": "2026-04-01",
        }
        issued = client.post(f"{staff}/qualifications", json=qualification)
        assert issued.status_code == 201, issued.text

        previous_day = client.get(assessment, params={**params, "as_of": "2025-03-31"})
        assert previous_day.json()["missing"] == ["pharmacy_experience", "continuous_tenure"]
        assert client.get(assessment, params=params).json()["status"] == "compliant"
        expired = client.get(assessment, params={**params, "as_of": "2026-04-01"})
        assert expired.json()["missing"] == ["pharmacy_experience"]

        earlier = client.get(
            assessment, params={**params, "recorded_as_of": appointment.json()["recorded_at"]}
        )
        assert earlier.json()["missing"] == ["pharmacy_experience"]

        assert _login(client, "corp-b") == 200
        assert client.get(assessment, params=params).status_code == 404


def test_fte_uses_confirmed_store_hours_and_replays_original_revision(
    staff_db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        stores = app.state.store_commands
        store = stores.register_store(
            RegisterStoreInput("集計店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        other = stores.register_store(
            RegisterStoreInput("別店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        assert _login(client, "corp-a") == 200
        person = client.post("/api/tenant/staff", json=_REGISTRATION)
        assert person.status_code == 201, person.text
        work = f"/api/tenant/staff/{person.json()['id']}/work-records"
        fte = f"/api/tenant/stores/{store}/full-time-equivalents"
        report = {
            "purpose": "施設基準集計",
            "rule_version": "example-2025-1",
            "period": {"start": "2025-06-01T09:00+09:00", "end": "2025-06-01T17:00+09:00"},
            "denominator_hours": "4",
            "decimal_places": 2,
            "rounding": "half_up",
        }
        empty = client.post(fte, json=report)
        assert empty.status_code == 200, empty.text
        assert empty.json()["full_time_equivalents"] == "0.00"

        included = {
            "store_id": store,
            "kind": "actual",
            "span": {"start": "2025-06-01T08:00+09:00", "end": "2025-06-01T12:00+09:00"},
            "breaks": [{"start": "2025-06-01T08:30+09:00", "end": "2025-06-01T09:30+09:00"}],
            "confirmed": True,
        }
        actual = client.post(work, json=included)
        assert actual.status_code == 201, actual.text
        for kind, store_id, start, end, confirmed in (
            ("actual", store, "13:00", "14:00", False),
            ("actual", other, "14:00", "15:00", True),
            ("planned", store, "15:00", "16:00", False),
            ("actual", store, "17:00", "18:00", True),
        ):
            result = client.post(
                work,
                json={
                    "store_id": store_id,
                    "kind": kind,
                    "span": {
                        "start": f"2025-06-01T{start}+09:00",
                        "end": f"2025-06-01T{end}+09:00",
                    },
                    "confirmed": confirmed,
                },
            )
            assert result.status_code == 201, result.text

        class TransferClock:
            def now(self) -> datetime:
                return transfer_recorded_at

        transfer_recorded_at = datetime.now(UTC) + timedelta(minutes=2)
        monkeypatch.setattr(stores, "_clock", TransferClock())
        stores.transfer_corporation(
            store, TransferStoreCorporationInput("corp-b", effective_date=date(2025, 6, 2))
        )
        computed = client.post(fte, json=report)
        assert computed.status_code == 200, computed.text
        before = computed.json()
        assert datetime.fromisoformat(before["input"]["recorded_as_of"]) == transfer_recorded_at
        assert before["input"]["rule_version"] == "example-2025-1"
        assert before["net_work_seconds"] == "9000.000000"
        assert before["full_time_equivalents"] == "0.63"
        assert before["contributions"] == [
            {
                "work_id": actual.json()["id"],
                "staff_id": person.json()["id"],
                "staff_name": "山田 花子",
                "qualification_kinds": [],
                "recorded_at": actual.json()["recorded_at"],
                "net_work_seconds": "9000.000000",
            }
        ]
        moved = client.put(
            f"{work}/{actual.json()['id']}",
            json={**included, "store_id": other, "correction_reason": "勤務先を訂正"},
        )
        assert moved.status_code == 200, moved.text
        assert client.post(fte, json=report).json()["contributions"] == []
        assert client.post(fte, json=before["input"]).json() == before
        assert client.post(fte, json=empty.json()["input"]).json() == empty.json()
        assert _login(client, "corp-b") == 200
        assert client.post(fte, json=report).status_code == 404


def test_staff_valid_until_lifecycle_and_session_revocation(staff_db: Path) -> None:
    """スタッフ登録・更新時の valid_until 保存・省略時保持・過去日更新による失効を検証する。"""
    app = create_app(Settings(database_path=str(staff_db)))
    today = datetime.now(JAPAN_TIME).date()
    future_date = (today + timedelta(days=30)).isoformat()
    past_date = (today - timedelta(days=1)).isoformat()

    with TestClient(app, headers=_HEADERS) as admin, TestClient(app, headers=_HEADERS) as staff:
        assert _login(admin, "corp-a") == 200

        # Arrange & Act: 利用終了日付きでスタッフを登録
        created = admin.post(
            "/api/tenant/staff",
            json={**_REGISTRATION, "valid_until": future_date},
        )
        assert created.status_code == 201, created.text
        created_data = created.json()
        assert created_data["valid_until"] == future_date
        staff_id = created_data["id"]

        listed = admin.get("/api/tenant/staff").json()
        assert listed[0]["valid_until"] == future_date

        # Act: valid_until を省略して基本情報だけ更新した場合、既存の valid_until が保持される
        patched_omit = admin.patch(
            f"/api/tenant/staff/{staff_id}",
            json={**_PROFILE, "given_name": "次郎"},
        )
        assert patched_omit.status_code == 200, patched_omit.text
        assert patched_omit.json()["given_name"] == "次郎"
        assert patched_omit.json()["valid_until"] == future_date

        # 対象スタッフでログインしておく
        assert _login(staff, "corp-a", "staff-001") == 200
        assert staff.get("/api/auth/me").status_code == 200

        # Act: valid_until を過去日に変更すると既存セッションが即座に失効する
        patched_past = admin.patch(
            f"/api/tenant/staff/{staff_id}",
            json={**_PROFILE, "given_name": "次郎", "valid_until": past_date},
        )
        assert patched_past.status_code == 200, patched_past.text
        assert patched_past.json()["valid_until"] == past_date
        assert staff.get("/api/auth/me").status_code == 401
        assert staff.post("/api/auth/refresh").status_code == 401
        assert _login(staff, "corp-a", "staff-001") == 401

        # Act: valid_until を null で解除すると無期限になり再びログイン可能になる
        patched_clear = admin.patch(
            f"/api/tenant/staff/{staff_id}",
            json={**_PROFILE, "given_name": "次郎", "valid_until": None},
        )
        assert patched_clear.status_code == 200, patched_clear.text
        assert patched_clear.json()["valid_until"] is None
        assert _login(staff, "corp-a", "staff-001") == 200


def test_last_corporation_admin_cannot_be_expired_and_pre_expiry_sessions_stay_revoked(
    staff_db: Path,
) -> None:
    """最後の有効な法人管理者の期限切れロックアウトを拒否し、解除後も旧セッションは復活しない。"""
    app = create_app(Settings(database_path=str(staff_db)))
    today = datetime.now(JAPAN_TIME).date()
    past_date = (today - timedelta(days=1)).isoformat()

    with (
        TestClient(app, headers=_HEADERS) as primary_admin,
        TestClient(app, headers=_HEADERS) as second_admin,
    ):
        assert _login(primary_admin, "corp-a") == 200

        # 法人管理者として 1 人目のスタッフを登録し、自身を期限切れにできないことと
        # 唯一の有効管理者になった際も期限切れにできないことを検証する
        first_admin = primary_admin.post(
            "/api/tenant/staff",
            json={
                **_REGISTRATION,
                "login_id": "corp-admin-1",
                "admin_role": "corporation_admin",
            },
        )
        assert first_admin.status_code == 201, first_admin.text
        first_id = first_admin.json()["id"]

        # 本人が自分自身に過去日を設定することは拒否される
        assert _login(second_admin, "corp-a", "corp-admin-1") == 200
        self_expire = second_admin.patch(
            f"/api/tenant/staff/{first_id}",
            json={**_PROFILE, "valid_until": past_date},
        )
        assert self_expire.status_code == 409
        assert self_expire.json()["code"] == "LAST_CORPORATION_ADMIN_PROTECTED"
        assert second_admin.get("/api/auth/me").status_code == 200

        # 他管理者が別管理者を期限切れにする操作は、他に有効な法人管理者がいる間は許可される
        expire_first = primary_admin.patch(
            f"/api/tenant/staff/{first_id}",
            json={**_PROFILE, "valid_until": past_date},
        )
        assert expire_first.status_code == 200
        assert second_admin.post("/api/auth/refresh").status_code == 401

        # 期限切れ状態から valid_until=None へ解除しても、期限切れ前のトークンは復活しない
        restore_first = primary_admin.patch(
            f"/api/tenant/staff/{first_id}",
            json={**_PROFILE, "valid_until": None},
        )
        assert restore_first.status_code == 200
        assert second_admin.post("/api/auth/refresh").status_code == 401
        assert _login(second_admin, "corp-a", "corp-admin-1") == 200

        # seed 側 admin-corp-a を無効化して corp-admin-1 が最後の有効な法人管理者になった場合、
        # 別経路で更新されても最後の1名は期限切れにできない
        import sqlite3
        from contextlib import closing

        with closing(sqlite3.connect(staff_db)) as db, db:
            db.execute("UPDATE auth_users SET status = 'disabled' WHERE id = 'admin-corp-a'")

        # 別の法人管理者 corp-admin-2 を一旦追加する代わりに、corp-admin-1 自身への更新は 409
        last_self_expire = second_admin.patch(
            f"/api/tenant/staff/{first_id}",
            json={**_PROFILE, "valid_until": past_date},
        )
        assert last_self_expire.status_code == 409
        assert last_self_expire.json()["code"] == "LAST_CORPORATION_ADMIN_PROTECTED"


def test_admin_reset_password_sets_force_change_and_revokes_sessions(staff_db: Path) -> None:
    """管理者によるパスワード再設定で既存セッションが失効し、次回ログイン時変更強制になる。"""
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as admin, TestClient(app, headers=_HEADERS) as staff:
        assert _login(admin, "corp-a") == 200
        created = admin.post("/api/tenant/staff", json=_REGISTRATION).json()
        staff_id = created["id"]

        # 対象スタッフが初期パスワードを変更して通常セッションを得る
        assert _login(staff, "corp-a", "staff-001") == 200
        assert staff.get("/api/auth/me").json()["must_change_password"] is False
        pre_reset_access = staff.cookies.get("auth_access_token")
        assert pre_reset_access

        # 管理者がスタッフの仮パスワードを再設定
        reset_res = admin.post(
            f"/api/tenant/staff/{staff_id}/reset-password",
            json={"password": "ResetTempPass123!"},
        )
        assert reset_res.status_code == 200, reset_res.text

        # 既存リフレッシュ・アクセストークンは即座に失効する
        assert staff.post("/api/auth/refresh").status_code == 401
        stale_me = staff.get("/api/auth/me")
        assert stale_me.status_code == 401
        assert stale_me.json()["code"] == "AUTH_TOKEN_INVALID"

        # 仮パスワードでログインすると must_change_password=True となり保護APIが拒否される
        relogin = staff.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "tenant_id": "corp-a",
                "login_id": "staff-001",
                "password": "ResetTempPass123!",
            },
        )
        assert relogin.status_code == 200
        assert relogin.json()["user"]["must_change_password"] is True
        assert staff.get("/api/tenant/stores").status_code == 403

        # パスワード変更後に回復
        assert (
            staff.post(
                "/api/auth/change-password",
                json={
                    "current_password": "ResetTempPass123!",
                    "new_password": "StaffOwnFinal123!",
                },
            ).status_code
            == 200
        )
        assert staff.get("/api/tenant/stores").status_code == 200

        # 再設定前の旧アクセストークンは強制パスワード変更完了後も復活しない
        with TestClient(app, headers=_HEADERS) as stale_staff:
            stale_staff.cookies.set("auth_access_token", pre_reset_access)
            revived = stale_staff.get("/api/auth/me")
            assert revived.status_code == 401
            assert revived.json()["code"] == "AUTH_TOKEN_INVALID"

        # 利用停止済みスタッフへのパスワード再設定は 409
        assert admin.post(f"/api/tenant/staff/{staff_id}/deactivate").status_code == 200
        assert (
            admin.post(
                f"/api/tenant/staff/{staff_id}/reset-password",
                json={"password": "AnotherReset123!"},
            ).status_code
            == 409
        )


def test_fte_allows_tenant_viewer_and_denies_store_user_and_other_tenant(
    staff_db: Path,
) -> None:
    """AC-01-5c / TC-05c: 常勤換算 API の tenant_viewer 許可と権限外拒否を検証する。"""
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as admin:
        store = app.state.store_commands.register_store(
            RegisterStoreInput("FTE権限確認店", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        assert _login(admin, "corp-a") == 200
        viewer_res = admin.post(
            "/api/tenant/staff",
            json={**_REGISTRATION, "login_id": "viewer-01"},
        )
        assert viewer_res.status_code == 201
        viewer_id = viewer_res.json()["user_id"]
        assert (
            admin.put(
                f"/api/tenant/access/accounts/{viewer_id}/corporation-role",
                json={"role": "corporation_viewer"},
            ).status_code
            == 200
        )

        staff_res = admin.post(
            "/api/tenant/staff",
            json={**_REGISTRATION, "login_id": "store-user-01"},
        )
        assert staff_res.status_code == 201
        staff_id = staff_res.json()["user_id"]
        assert (
            admin.put(f"/api/tenant/access/accounts/{staff_id}/store-admins/{store}").status_code
            == 200
        )

    fte_url = f"/api/tenant/stores/{store}/full-time-equivalents"
    payload = {
        "purpose": "施設基準集計",
        "rule_version": "example-2025-1",
        "period": {"start": "2025-06-01T09:00+09:00", "end": "2025-06-01T17:00+09:00"},
        "denominator_hours": "4",
        "decimal_places": 2,
        "rounding": "half_up",
    }

    with TestClient(app, headers=_HEADERS) as viewer_client:
        assert _login(viewer_client, "corp-a", login_id="viewer-01") == 200
        assert viewer_client.post(fte_url, json=payload).status_code == 200

    with TestClient(app, headers=_HEADERS) as store_admin_client:
        assert _login(store_admin_client, "corp-a", login_id="store-user-01") == 200
        assert store_admin_client.post(fte_url, json=payload).status_code == 403

    with TestClient(app, headers=_HEADERS) as other_corp:
        assert _login(other_corp, "corp-b") == 200
        assert other_corp.post(fte_url, json=payload).status_code in (403, 404)


def test_work_record_confirm_planned_overlap_and_fte_qualification_filter(
    staff_db: Path,
) -> None:
    """勤務実績の確認専用操作・予定重複検出・FTE資格フィルタ・スタッフ別内訳を検証する。"""
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        stores = app.state.store_commands
        store = stores.register_store(
            RegisterStoreInput("集計店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        other_store = stores.register_store(
            RegisterStoreInput("応援店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        assert _login(client, "corp-a") == 200

        pharmacist = client.post(
            "/api/tenant/staff",
            json={**_PROFILE, "login_id": "pharm-01", "password": _PASSWORD},
        ).json()
        clerk = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "事務",
                "given_name": "次郎",
                "login_id": "clerk-01",
                "password": _PASSWORD,
            },
        ).json()
        viewer = client.post(
            "/api/tenant/staff",
            json={
                **_PROFILE,
                "login_id": "viewer-confirm",
                "password": _PASSWORD,
                "admin_role": "corporation_viewer",
            },
        ).json()
        assert viewer["id"]

        # 薬剤師に 2025-06-01 のみ有効な薬剤師資格を登録する
        qual_res = client.post(
            f"/api/tenant/staff/{pharmacist['id']}/qualifications",
            json={
                "kind": "薬剤師",
                "identifier": "P-1001",
                "experience_years": "5",
                "valid_from": "2025-01-01",
                "valid_to": "2025-06-02",
            },
        )
        assert qual_res.status_code == 201, qual_res.text

        pharm_work_url = f"/api/tenant/staff/{pharmacist['id']}/work-records"
        clerk_work_url = f"/api/tenant/staff/{clerk['id']}/work-records"

        # 1. 勤務予定（planned）の同時刻重複は同一店舗・別店舗跨ぎとも 409 拒否
        # （planned vs actual は許容）
        planned = client.post(
            pharm_work_url,
            json={
                "store_id": store,
                "kind": "planned",
                "span": {"start": "2025-06-01T09:00:00+09:00", "end": "2025-06-01T13:00:00+09:00"},
            },
        )
        assert planned.status_code == 201
        assert (
            client.post(
                pharm_work_url,
                json={
                    "store_id": other_store,
                    "kind": "planned",
                    "span": {
                        "start": "2025-06-01T11:00:00+09:00",
                        "end": "2025-06-01T15:00:00+09:00",
                    },
                },
            ).status_code
            == 409
        )

        # 2. 未確認の勤務実績を登録し、訂正理由なしの専用確認操作で単体・一括確認できること
        actual_1 = client.post(
            pharm_work_url,
            json={
                "store_id": store,
                "kind": "actual",
                "span": {"start": "2025-06-01T09:00:00+09:00", "end": "2025-06-01T13:00:00+09:00"},
                "confirmed": False,
            },
        ).json()
        actual_2 = client.post(
            pharm_work_url,
            json={
                "store_id": store,
                "kind": "actual",
                "span": {"start": "2025-06-01T14:00:00+09:00", "end": "2025-06-01T17:00:00+09:00"},
                "confirmed": False,
            },
        ).json()
        actual_expired = client.post(
            pharm_work_url,
            json={
                "store_id": store,
                "kind": "actual",
                "span": {"start": "2025-06-02T09:00:00+09:00", "end": "2025-06-02T13:00:00+09:00"},
                "confirmed": False,
            },
        ).json()
        clerk_actual = client.post(
            clerk_work_url,
            json={
                "store_id": store,
                "kind": "actual",
                "span": {"start": "2025-06-01T09:00:00+09:00", "end": "2025-06-01T17:00:00+09:00"},
                "confirmed": True,
            },
        ).json()
        assert clerk_actual["data"]["confirmed"] is True

        # 勤務予定への confirm は 422 拒否
        assert client.post(f"{pharm_work_url}/{planned.json()['id']}/confirm").status_code == 422

        # 単体確認（訂正理由なし）
        confirmed_1 = client.post(f"{pharm_work_url}/{actual_1['id']}/confirm")
        assert confirmed_1.status_code == 200, confirmed_1.text
        assert confirmed_1.json()["data"]["confirmed"] is True
        assert confirmed_1.json()["correction_reason"] is None
        # 冪等再呼び出しで履歴が増えないこと
        again_1 = client.post(f"{pharm_work_url}/{actual_1['id']}/confirm")
        assert again_1.status_code == 200
        assert len(client.get(f"{pharm_work_url}/{actual_1['id']}/history").json()) == 2

        # 一括確認：不正 ID が混ざる場合は 404 で 1 件も更新されないこと
        bad_bulk = client.post(
            f"{pharm_work_url}/confirm",
            json={"work_ids": [actual_2["id"], "non-existent-id"]},
        )
        assert bad_bulk.status_code == 404
        latest_before = {item["id"]: item for item in client.get(pharm_work_url).json()}
        assert latest_before[actual_2["id"]]["data"]["confirmed"] is False

        # 正常一括確認
        bulk_ok = client.post(
            f"{pharm_work_url}/confirm",
            json={"work_ids": [actual_2["id"], actual_expired["id"]]},
        )
        assert bulk_ok.status_code == 200, bulk_ok.text
        assert [row["data"]["confirmed"] for row in bulk_ok.json()] == [True, True]

        # 3. FTE 資格フィルタ（薬剤師のみ）と staff_id 別内訳
        fte_url = f"/api/tenant/stores/{store}/full-time-equivalents"
        fte_filtered = client.post(
            fte_url,
            json={
                "purpose": "施設基準集計",
                "rule_version": "example-2025-1",
                "period": {"start": "2025-06-01T09:00+09:00", "end": "2025-06-03T00:00+09:00"},
                "denominator_hours": "4",
                "decimal_places": 2,
                "rounding": "half_up",
                "qualification_kinds": ["薬剤師"],
            },
        )
        assert fte_filtered.status_code == 200, fte_filtered.text
        filtered_json = fte_filtered.json()
        # 2025-06-01 の 4h + 3h = 7h (25200s) のみ集計（事務・資格期限切れ 06-02 は除外）
        assert filtered_json["net_work_seconds"] == "25200.000000"
        assert filtered_json["full_time_equivalents"] == "1.75"
        assert [c["staff_id"] for c in filtered_json["contributions"]] == [
            pharmacist["id"],
            pharmacist["id"],
        ]
        assert filtered_json["contributions"][0]["staff_name"] == "山田 花子"
        assert filtered_json["contributions"][0]["qualification_kinds"] == ["薬剤師"]

        # フィルタなし時は事務も含む全件が返ること
        fte_all = client.post(
            fte_url,
            json={
                "purpose": "全スタッフ集計",
                "rule_version": "example-2025-1",
                "period": {"start": "2025-06-01T09:00+09:00", "end": "2025-06-03T00:00+09:00"},
                "denominator_hours": "4",
                "decimal_places": 2,
                "rounding": "half_up",
            },
        )
        assert fte_all.status_code == 200
        assert {c["staff_id"] for c in fte_all.json()["contributions"]} == {
            pharmacist["id"],
            clerk["id"],
        }

        # 4. 法人一般者（tenant_viewer）は FTE 参照可・確認操作は 403 拒否
        unconfirmed = client.post(
            pharm_work_url,
            json={
                "store_id": store,
                "kind": "actual",
                "span": {"start": "2025-06-03T09:00:00+09:00", "end": "2025-06-03T12:00:00+09:00"},
                "confirmed": False,
            },
        ).json()
        assert _login(client, "corp-a", "viewer-confirm") == 200
        assert (
            client.post(
                fte_url,
                json={
                    "purpose": "閲覧",
                    "rule_version": "example-2025-1",
                    "period": {
                        "start": "2025-06-01T09:00+09:00",
                        "end": "2025-06-03T00:00+09:00",
                    },
                    "denominator_hours": "4",
                    "decimal_places": 2,
                    "rounding": "half_up",
                    "qualification_kinds": ["薬剤師"],
                },
            ).status_code
            == 200
        )
        assert client.post(f"{pharm_work_url}/{unconfirmed['id']}/confirm").status_code == 403
        assert (
            client.post(
                f"{pharm_work_url}/confirm",
                json={"work_ids": [unconfirmed["id"]]},
            ).status_code
            == 403
        )
        assert _login(client, "corp-a") == 200
        latest_after = {item["id"]: item for item in client.get(pharm_work_url).json()}
        assert latest_after[unconfirmed["id"]]["data"]["confirmed"] is False

        # 他テナントからは 404/403 拒否
        assert _login(client, "corp-b") == 200
        assert client.post(f"{pharm_work_url}/{unconfirmed['id']}/confirm").status_code in (
            403,
            404,
        )

        # 5. Codex レビュー指摘回帰:
        # 勤務実績より後の資格登録反映（P1）および夜勤跨ぎの期間切出し判定（P2）
        assert _login(client, "corp-a") == 200
        # P1: 事務スタッフへ勤務実績登録後に「薬剤師」資格を追記しても FTE 集計へ即座に反映される
        late_qual = client.post(
            f"/api/tenant/staff/{clerk['id']}/qualifications",
            json={
                "kind": "薬剤師",
                "identifier": "P-2001",
                "experience_years": "2",
                "valid_from": "2025-06-01",
                "valid_to": "2025-06-02",
            },
        )
        assert late_qual.status_code == 201, late_qual.text
        fte_with_late_qual = client.post(
            fte_url,
            json={
                "purpose": "後付け資格確認",
                "rule_version": "example-2025-1",
                "period": {"start": "2025-06-01T09:00+09:00", "end": "2025-06-02T00:00+09:00"},
                "denominator_hours": "4",
                "decimal_places": 2,
                "rounding": "half_up",
                "qualification_kinds": ["薬剤師"],
            },
        )
        assert fte_with_late_qual.status_code == 200
        assert {c["staff_id"] for c in fte_with_late_qual.json()["contributions"]} == {
            pharmacist["id"],
            clerk["id"],
        }

        # P2: 夜勤跨ぎ（23:00〜翌02:00）で翌日から有効な資格は前日23:00〜24:00のFTE対象に含まれない
        overnight_staff = client.post(
            "/api/tenant/staff",
            json={
                "family_name": "夜勤",
                "given_name": "花子",
                "login_id": "overnight-01",
                "password": _PASSWORD,
            },
        ).json()
        assert (
            client.post(
                f"/api/tenant/staff/{overnight_staff['id']}/qualifications",
                json={
                    "kind": "保険薬剤師",
                    "identifier": "IP-3001",
                    "experience_years": "3",
                    "valid_from": "2025-07-02",
                    "valid_to": "2025-07-10",
                },
            ).status_code
            == 201
        )
        assert (
            client.post(
                f"/api/tenant/staff/{overnight_staff['id']}/work-records",
                json={
                    "store_id": store,
                    "kind": "actual",
                    "span": {
                        "start": "2025-07-01T23:00:00+09:00",
                        "end": "2025-07-02T02:00:00+09:00",
                    },
                    "confirmed": True,
                },
            ).status_code
            == 201
        )
        fte_overnight_pre = client.post(
            fte_url,
            json={
                "purpose": "夜勤跨ぎ境界",
                "rule_version": "example-2025-1",
                "period": {"start": "2025-07-01T23:00+09:00", "end": "2025-07-02T00:00+09:00"},
                "denominator_hours": "4",
                "decimal_places": 2,
                "rounding": "half_up",
                "qualification_kinds": ["保険薬剤師"],
            },
        )
        assert fte_overnight_pre.status_code == 200
        assert fte_overnight_pre.json()["full_time_equivalents"] == "0.00"
        assert fte_overnight_pre.json()["contributions"] == []


def test_relation_history_lists_all_periods_and_revisions_at_cutoff(staff_db: Path) -> None:
    """TC-01（AC-01・AC-05）: 全期間履歴・改訂照会と記録時点での版の確定を検証する。"""
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        # Arrange: 過去・現在・予定の配属と所属契約を用意する
        main_store = _register_store(app, "本店")
        branch_store = _register_store(app, "支店")
        assert _login(client, "corp-a") == 200
        person = _register_staff(client)
        url = f"/api/tenant/staff/{person['id']}/relations"

        past = client.post(
            url,
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": main_store,
                "valid_from": "2025-02-01",
                "valid_to": "2025-05-01",
            },
        )
        assert past.status_code == 201, past.text
        current = client.post(
            url,
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": branch_store,
                "valid_from": "2025-06-01",
            },
        )
        assert current.status_code == 201, current.text
        future = client.post(
            url,
            json={
                "kind": "assignment",
                "category": "support",
                "store_id": main_store,
                "valid_from": "2026-01-01",
            },
        )
        assert future.status_code == 201, future.text
        contract = client.post(
            url, json={"kind": "contract", "category": "雇用", "valid_from": "2025-01-01"}
        )
        assert contract.status_code == 201, contract.text
        corrected = client.put(
            f"{url}/{current.json()['id']}",
            json={
                "kind": "assignment",
                "category": "support",
                "store_id": branch_store,
                "valid_from": "2025-06-01",
            },
        )
        assert corrected.status_code == 200, corrected.text

        # Act: 全期間履歴を配属に限定して取得する
        history = client.get(f"{url}/history", params={"kind": "assignment"})
        revisions = client.get(f"{url}/{current.json()['id']}/revisions")

        # Assert: 店舗名・区分・期間・改訂数・記録者が返り、記録時点では訂正前の版になる
        assert history.status_code == 200, history.text
        items = history.json()
        assert [item["id"] for item in items] == [
            past.json()["id"],
            current.json()["id"],
            future.json()["id"],
        ]
        assert [item["store_name"] for item in items] == ["本店", "支店", "本店"]
        assert [item["revision_count"] for item in items] == [1, 2, 1]
        assert [item["category"] for item in items] == ["regular", "support", "support"]
        assert [item["effective_valid_to"] for item in items] == ["2025-05-01", None, None]
        assert all(item["cancelled"] is False for item in items)
        assert all(item["recorded_by"] == "admin-corp-a" for item in items)

        contracts = client.get(f"{url}/history", params={"kind": "contract"})
        assert contracts.status_code == 200
        assert [item["id"] for item in contracts.json()] == [contract.json()["id"]]
        assert contracts.json()[0]["store_name"] is None

        at_first = client.get(
            f"{url}/history",
            params={"kind": "assignment", "recorded_as_of": current.json()["recorded_at"]},
        )
        current_at_first = next(
            item for item in at_first.json() if item["id"] == current.json()["id"]
        )
        assert current_at_first["category"] == "regular"
        assert current_at_first["revision_count"] == 1
        assert current_at_first["recorded_at"] == current.json()["recorded_at"]

        assert revisions.status_code == 200, revisions.text
        assert [item["category"] for item in revisions.json()] == ["regular", "support"]
        assert [item["recorded_by"] for item in revisions.json()] == [
            "admin-corp-a",
            "admin-corp-a",
        ]
        assert revisions.json()[0]["recorded_at"] < revisions.json()[1]["recorded_at"]
        assert client.get(f"{url}/missing-relation/revisions").status_code == 404


def test_relation_cancellation_excludes_from_current_views_and_rejects_changes(
    staff_db: Path,
) -> None:
    """TC-02（AC-04）: 取消で現在系の照会から外れ、取消済みへの変更は履歴を増やさず拒否される。"""
    app = create_app(Settings(database_path=str(staff_db)))
    today = datetime.now(JAPAN_TIME).date()
    # Arrange: ベンダー管理者を用意し、本日の配属で現在系に含まれる状態を作る
    engine = create_app_engine(str(staff_db))
    try:
        stamp = AwareDatetime(datetime.now(UTC))
        with SqlAlchemyAuthUnitOfWork(engine) as uow:
            vendor = User.create_vendor_user(
                actor_id=UserId("vendor-admin-414"),
                user_id=UserId("vendor-admin-414"),
                email=UserEmail("vendor414@example.com"),
                display_name=UserDisplayName("ベンダー管理者"),
                password_hash=ScryptPasswordHasher().hash(PlainPassword("VendorExample123!")),
                now=stamp,
                must_change_password=False,
            )
            uow.users.add(vendor)
            uow.role_assignments.add(
                RoleAssignment.grant_to_user(
                    assignment_id=RoleAssignmentId("role-vendor-414"),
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

    with (
        TestClient(app, headers=_HEADERS) as client,
        TestClient(app, headers=_HEADERS) as vendor_client,
    ):
        store = _register_store(app, "取消確認店", effective_from=today - timedelta(days=60))
        assert _login(client, "corp-a") == 200
        person = _register_staff(client)
        url = f"/api/tenant/staff/{person['id']}/relations"
        created = client.post(
            url,
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": store,
                "valid_from": (today - timedelta(days=30)).isoformat(),
            },
        )
        assert created.status_code == 201, created.text
        before = created.json()
        route = f"{url}/{before['id']}"

        assert [
            item["id"] for item in client.get(url, params={"as_of": today.isoformat()}).json()
        ] == [before["id"]]
        account = client.get(f"/api/tenant/access/accounts/{person['user_id']}")
        assert account.status_code == 200, account.text
        assert store in {item["id"] for item in account.json()["affiliated_stores"]}
        assert (
            vendor_client.post(
                "/api/auth/login",
                json={
                    "scope_type": "vendor",
                    "email": "vendor414@example.com",
                    "password": "VendorExample123!",
                },
            ).status_code
            == 200
        )
        searched = vendor_client.get(
            "/api/vendor/tenant-users",
            params={"corporation_id": "corp-a", "store_id": store},
        )
        assert searched.status_code == 200, searched.text
        assert any(item["staff_id"] == person["id"] for item in searched.json())

        # Act: 誤登録として取り消す
        cancelled = client.post(f"{route}/cancel")
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["id"] == before["id"]
        assert cancelled.json()["cancelled"] is True
        assert cancelled.json()["recorded_at"] > before["recorded_at"]

        # Assert: 基準日・通常履歴・所属店舗・ベンダー検索から消える
        assert client.get(url, params={"as_of": today.isoformat()}).json() == []
        assert client.get(f"{url}/history", params={"kind": "assignment"}).json() == []
        with_cancelled = client.get(
            f"{url}/history", params={"kind": "assignment", "include_cancelled": True}
        )
        assert with_cancelled.status_code == 200
        assert with_cancelled.json()[0]["cancelled"] is True
        assert with_cancelled.json()[0]["revision_count"] == 2
        assert with_cancelled.json()[0]["store_name"] == "取消確認店"
        at_before = client.get(
            f"{url}/history",
            params={
                "kind": "assignment",
                "include_cancelled": True,
                "recorded_as_of": before["recorded_at"],
            },
        )
        assert at_before.json()[0]["cancelled"] is False
        assert at_before.json()[0]["revision_count"] == 1
        account_after = client.get(f"/api/tenant/access/accounts/{person['user_id']}")
        assert store not in {item["id"] for item in account_after.json()["affiliated_stores"]}
        searched_after = vendor_client.get(
            "/api/vendor/tenant-users",
            params={"corporation_id": "corp-a", "store_id": store},
        )
        assert searched_after.status_code == 200
        assert not any(item["staff_id"] == person["id"] for item in searched_after.json())

        # Assert: 改訂に取消前の版と取消版の両方が残る
        revisions = client.get(f"{route}/revisions")
        assert revisions.status_code == 200
        assert [item["cancelled"] for item in revisions.json()] == [False, True]

        # Assert: 取消済みへの訂正・終了・異動・再取消は 409 で、履歴が増えない
        assignment = {
            "kind": "assignment",
            "category": "support",
            "store_id": store,
            "valid_from": (today - timedelta(days=30)).isoformat(),
        }
        assert client.put(route, json=assignment).status_code == 409
        assert client.post(route + "/end", json={"end_date": today.isoformat()}).status_code == 409
        assert (
            client.post(
                route + "/change",
                json={**assignment, "valid_from": today.isoformat()},
            ).status_code
            == 409
        )
        assert client.post(route + "/cancel").status_code == 409
        # 取消済みへの訂正は配属先の妥当性に依らず409になる
        assert (
            client.put(route, json={**assignment, "store_id": "missing-store"}).status_code == 409
        )
        assert len(client.get(f"{route}/revisions").json()) == 2


def test_concurrent_cancel_and_correction_keep_revision_history_consistent(
    staff_db: Path,
) -> None:
    """TC-02（AC-04）: 同時の取消・訂正でも取消後への変更や二重取消が混入しない。"""
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        # Arrange
        store = _register_store(app, "同時操作店")
        assert _login(client, "corp-a") == 200
        person = _register_staff(client)
        url = f"/api/tenant/staff/{person['id']}/relations"
        created = client.post(
            url,
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": store,
                "valid_from": "2025-02-01",
            },
        )
        assert created.status_code == 201, created.text
        route = f"{url}/{created.json()['id']}"

        # Act: 取消と訂正を同時に実行する
        barrier = Barrier(2)

        def cancel() -> int:
            barrier.wait(timeout=5)
            return cast(int, client.post(route + "/cancel").status_code)

        def correct() -> int:
            barrier.wait(timeout=5)
            return cast(
                int,
                client.put(
                    route,
                    json={
                        "kind": "assignment",
                        "category": "support",
                        "store_id": store,
                        "valid_from": "2025-02-01",
                    },
                ).status_code,
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(cancel), pool.submit(correct)]
            statuses = [future.result(timeout=30) for future in futures]

        # Assert: 成功した操作の数だけ改訂が増え、取消より後の版は存在しない
        revisions = client.get(f"{route}/revisions").json()
        successes = sum(1 for status in statuses if status == 200)
        assert successes >= 1
        assert all(status in (200, 409) for status in statuses)
        assert len(revisions) == 1 + successes
        cancelled_indexes = [index for index, item in enumerate(revisions) if item["cancelled"]]
        assert len(cancelled_indexes) <= 1
        if cancelled_indexes:
            assert cancelled_indexes[0] == len(revisions) - 1
        recorded = [item["recorded_at"] for item in revisions]
        assert recorded == sorted(recorded)
        assert len(set(recorded)) == len(recorded)


def test_relation_history_reflects_transfer_single_day_and_move_cancellation(
    staff_db: Path,
) -> None:
    """TC-03（AC-02・AC-03・AC-06・AC-10）: 譲渡・単日・異動と異動先取消の境界を検証する。"""
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        # Arrange: 店舗・スタッフ・就任を用意し、操作前の権限と就任を記録する
        transferred = _register_store(app, "譲渡店舗")
        destination = _register_store(app, "異動先店舗")
        foreign = _register_store(app, "他法人店", corporation_id="corp-b")
        stores = app.state.store_commands
        assert _login(client, "corp-a") == 200
        person = _register_staff(client)
        url = f"/api/tenant/staff/{person['id']}/relations"
        qual = client.post(
            f"/api/tenant/staff/{person['id']}/qualifications",
            json={
                "kind": "薬剤師",
                "identifier": "PH-414-1",
                "experience_years": "5",
                "valid_from": "2020-01-01",
                "valid_to": "2030-01-01",
            },
        )
        assert qual.status_code == 201, qual.text
        appointments_url = f"/api/tenant/staff/{person['id']}/appointments"
        appointment = client.post(
            appointments_url,
            json={
                "store_id": transferred,
                "valid_from": "2025-02-01",
                "tenure_from": "2025-01-01",
                "weekly_hours": "40",
            },
        )
        assert appointment.status_code == 201, appointment.text
        account_before = client.get(f"/api/tenant/access/accounts/{person['user_id']}").json()
        appointments_before = client.get(appointments_url, params={"as_of": "2025-02-15"}).json()

        # Act / Assert: 単日配属は開始日だけ有効で、翌日には外れる（AC-02）
        single_day = client.post(
            url,
            json={
                "kind": "assignment",
                "category": "support",
                "store_id": destination,
                "valid_from": "2025-03-10",
                "valid_to": "2025-03-11",
            },
        )
        assert single_day.status_code == 201, single_day.text
        assert any(
            item["id"] == single_day.json()["id"]
            for item in client.get(url, params={"as_of": "2025-03-10"}).json()
        )
        assert not any(
            item["id"] == single_day.json()["id"]
            for item in client.get(url, params={"as_of": "2025-03-11"}).json()
        )

        # Act / Assert: 譲渡で実効終了日が切り詰められ、再取得後も旧配属は復活しない（AC-06）
        transferred_assignment = client.post(
            url,
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": transferred,
                "valid_from": "2025-02-01",
            },
        )
        assert transferred_assignment.status_code == 201, transferred_assignment.text
        stores.transfer_corporation(
            transferred,
            TransferStoreCorporationInput("corp-b", effective_date=date(2025, 3, 1)),
        )
        stores.transfer_corporation(
            transferred,
            TransferStoreCorporationInput("corp-a", effective_date=date(2025, 4, 1)),
        )
        history = client.get(f"{url}/history", params={"kind": "assignment"}).json()
        transferred_item = next(
            item for item in history if item["id"] == transferred_assignment.json()["id"]
        )
        assert transferred_item["effective_valid_to"] == "2025-03-01"
        assert transferred_item["store_name"] == "譲渡店舗"
        assert any(
            item["id"] == transferred_assignment.json()["id"]
            for item in client.get(url, params={"as_of": "2025-02-28"}).json()
        )
        assert not any(
            item["id"] == transferred_assignment.json()["id"]
            for item in client.get(url, params={"as_of": "2025-03-01"}).json()
        )
        assert not any(
            item["id"] == transferred_assignment.json()["id"]
            for item in client.get(url, params={"as_of": "2025-04-01"}).json()
        )

        # Act / Assert: 異動先が無効なら旧配属も変更されない（AC-03）
        movable = client.post(
            url,
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": destination,
                "valid_from": "2025-02-01",
            },
        )
        assert movable.status_code == 201, movable.text
        movable_route = f"{url}/{movable.json()['id']}"
        invalid_move = client.post(
            movable_route + "/change",
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": foreign,
                "valid_from": "2025-04-01",
            },
        )
        assert invalid_move.status_code == 422
        movable_revisions = client.get(f"{movable_route}/revisions").json()
        assert len(movable_revisions) == 1
        assert movable_revisions[0]["valid_to"] is None

        # Act / Assert: 異動では旧配属が切替前日で閉じる（AC-02・AC-03）
        moved = client.post(
            movable_route + "/change",
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": transferred,
                "valid_from": "2025-04-01",
            },
        )
        assert moved.status_code == 201, moved.text
        assert any(
            item["id"] == movable.json()["id"]
            for item in client.get(url, params={"as_of": "2025-03-31"}).json()
        )
        assert not any(
            item["id"] == movable.json()["id"]
            for item in client.get(url, params={"as_of": "2025-04-01"}).json()
        )

        # Act: 異動先の配属だけを取り消す（旧配属の終了は取り消されない）
        cancelled_move = client.post(f"{url}/{moved.json()['id']}/cancel")
        assert cancelled_move.status_code == 200, cancelled_move.text

        # Assert: 旧配属は終了したまま復活せず、権限・就任も変化しない（AC-04・AC-10）
        assert not any(
            item["id"] == movable.json()["id"]
            for item in client.get(url, params={"as_of": "2025-04-01"}).json()
        )
        assert any(
            item["id"] == movable.json()["id"]
            for item in client.get(url, params={"as_of": "2025-03-31"}).json()
        )
        assert not any(
            item["id"] == moved.json()["id"]
            for item in client.get(f"{url}/history", params={"kind": "assignment"}).json()
        )
        account_after = client.get(f"/api/tenant/access/accounts/{person['user_id']}").json()
        assert account_after["permissions"] == account_before["permissions"]
        assert account_after["managed_store_ids"] == account_before["managed_store_ids"]
        assert (
            client.get(appointments_url, params={"as_of": "2025-02-15"}).json()
            == appointments_before
        )


def test_relation_and_appointment_history_authorization_and_tenant_boundary(
    staff_db: Path,
) -> None:
    """TC-04（AC-07・AC-09）: 法人管理者・一般者の参照、店舗ロールと別法人の拒否を検証する。"""
    app = create_app(Settings(database_path=str(staff_db)))
    with (
        TestClient(app, headers=_HEADERS) as admin,
        TestClient(app, headers=_HEADERS) as viewer,
        TestClient(app, headers=_HEADERS) as store_admin,
        TestClient(app, headers=_HEADERS) as other_tenant,
    ):
        # Arrange: 自法人の配属・就任歴と、一般者・店舗管理者・別法人管理者を用意する
        main_store = _register_store(app, "本店")
        branch_store = _register_store(app, "支店")
        assert _login(admin, "corp-a") == 200
        person = _register_staff(admin)
        other_person = _register_staff(admin, login_id="staff-002")
        url = f"/api/tenant/staff/{person['id']}/relations"
        created = admin.post(
            url,
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": main_store,
                "valid_from": "2025-02-01",
            },
        )
        assert created.status_code == 201, created.text
        route = f"{url}/{created.json()['id']}"
        qual = admin.post(
            f"/api/tenant/staff/{person['id']}/qualifications",
            json={
                "kind": "薬剤師",
                "identifier": "PH-414-2",
                "experience_years": "5",
                "valid_from": "2020-01-01",
                "valid_to": "2030-01-01",
            },
        )
        assert qual.status_code == 201, qual.text
        appointments_url = f"/api/tenant/staff/{person['id']}/appointments"
        for store_id, valid_from, valid_to in (
            (main_store, "2025-02-01", "2025-06-01"),
            (main_store, "2025-06-01", "2025-09-01"),
            (branch_store, "2026-01-01", None),
        ):
            appointment = admin.post(
                appointments_url,
                json={
                    "store_id": store_id,
                    "valid_from": valid_from,
                    "valid_to": valid_to,
                    "tenure_from": "2025-01-01",
                    "weekly_hours": "40",
                },
            )
            assert appointment.status_code == 201, appointment.text

        _register_staff(admin, login_id="viewer-414", admin_role="corporation_viewer")
        store_admin_person = _register_staff(admin, login_id="store-admin-414")
        assert (
            admin.put(
                f"/api/tenant/access/accounts/{store_admin_person['user_id']}"
                f"/store-admins/{main_store}"
            ).status_code
            == 200
        )
        assert _login(viewer, "corp-a", "viewer-414") == 200
        assert _login(store_admin, "corp-a", "store-admin-414") == 200
        assert _login(other_tenant, "corp-b") == 200

        # Assert: 法人管理者は配属・改訂・就任歴（過去・現在・予定）を参照できる
        history = admin.get(f"{url}/history", params={"kind": "assignment"})
        assert history.status_code == 200, history.text
        assert [item["id"] for item in history.json()] == [created.json()["id"]]
        assert admin.get(f"{route}/revisions").status_code == 200
        appointments_history = admin.get(f"{appointments_url}/history")
        assert appointments_history.status_code == 200, appointments_history.text
        assert [
            (item["store_name"], item["valid_from"], item["valid_to"])
            for item in appointments_history.json()
        ] == [
            ("本店", "2025-02-01", "2025-06-01"),
            ("本店", "2025-06-01", "2025-09-01"),
            ("支店", "2026-01-01", None),
        ]

        # Assert: 法人一般者は参照できるが変更は拒否される
        assert viewer.get(f"{url}/history", params={"kind": "assignment"}).status_code == 200
        assert viewer.get(f"{route}/revisions").status_code == 200
        assert viewer.get(f"{appointments_url}/history").status_code == 200
        assert viewer.post(f"{route}/cancel").status_code == 403
        assert (
            viewer.post(
                url,
                json={
                    "kind": "assignment",
                    "category": "regular",
                    "store_id": main_store,
                    "valid_from": "2025-03-01",
                },
            ).status_code
            == 403
        )

        # Assert: 店舗管理者は配属履歴 API を利用できない
        assert store_admin.get(f"{url}/history", params={"kind": "assignment"}).status_code == 403
        assert store_admin.get(f"{route}/revisions").status_code == 403
        assert store_admin.get(f"{appointments_url}/history").status_code == 403
        assert store_admin.post(f"{route}/cancel").status_code == 403

        # Assert: 別法人からは対象を参照できず、保存状態も変わらない
        assert other_tenant.get(f"{url}/history", params={"kind": "assignment"}).status_code == 404
        assert other_tenant.get(f"{route}/revisions").status_code == 404
        assert other_tenant.get(f"{appointments_url}/history").status_code == 404
        assert other_tenant.post(f"{route}/cancel").status_code == 404

        # Assert: 別スタッフの配属 ID を組み合わせても対象を開示・変更しない
        other_url = f"/api/tenant/staff/{other_person['id']}/relations"
        assert admin.get(f"{other_url}/{created.json()['id']}/revisions").status_code == 404
        assert admin.post(f"{other_url}/{created.json()['id']}/cancel").status_code == 404
        after = admin.get(f"{route}/revisions")
        assert after.status_code == 200
        assert [item["cancelled"] for item in after.json()] == [False]


def test_contract_cancellation_excludes_from_current_views(staff_db: Path) -> None:
    """TC-02（AC-04）: 所属契約も配属と同じ取消規則で扱われる。"""
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        # Arrange
        assert _login(client, "corp-a") == 200
        person = _register_staff(client)
        url = f"/api/tenant/staff/{person['id']}/relations"
        created = client.post(
            url, json={"kind": "contract", "category": "雇用", "valid_from": "2025-01-01"}
        )
        assert created.status_code == 201, created.text
        route = f"{url}/{created.json()['id']}"
        assert [item["id"] for item in client.get(url, params={"as_of": "2025-02-01"}).json()] == [
            created.json()["id"]
        ]

        # Act
        cancelled = client.post(route + "/cancel")
        assert cancelled.status_code == 200, cancelled.text
        assert cancelled.json()["cancelled"] is True

        # Assert: 基準日・契約履歴から消え、取消済みへの訂正は409で履歴が増えない
        assert client.get(url, params={"as_of": "2025-02-01"}).json() == []
        assert client.get(f"{url}/history", params={"kind": "contract"}).json() == []
        with_cancelled = client.get(
            f"{url}/history", params={"kind": "contract", "include_cancelled": True}
        )
        assert with_cancelled.json()[0]["cancelled"] is True
        assert with_cancelled.json()[0]["revision_count"] == 2
        assert (
            client.put(
                route,
                json={"kind": "contract", "category": "派遣", "valid_from": "2025-01-01"},
            ).status_code
            == 409
        )
        assert len(client.get(f"{route}/revisions").json()) == 2


def test_relation_history_without_containing_ownership_has_empty_effective_period(
    staff_db: Path,
) -> None:
    """TC-03（AC-06）: 開始日を含む所属期間が無い配属は実効期間を持たない。"""
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        # Arrange: 配属開始日より前の効力日で譲渡される店舗の配属を作る
        store = _register_store(app, "遡及譲渡店")
        stores = app.state.store_commands
        assert _login(client, "corp-a") == 200
        person = _register_staff(client)
        url = f"/api/tenant/staff/{person['id']}/relations"
        created = client.post(
            url,
            json={
                "kind": "assignment",
                "category": "regular",
                "store_id": store,
                "valid_from": "2025-02-01",
            },
        )
        assert created.status_code == 201, created.text
        stores.transfer_corporation(
            store,
            TransferStoreCorporationInput("corp-b", effective_date=date(2025, 1, 15)),
        )

        # Act
        history = client.get(f"{url}/history", params={"kind": "assignment"})

        # Assert: 店舗名は返らず、実効終了日は開始日（空期間）になる
        assert history.status_code == 200, history.text
        item = history.json()[0]
        assert item["store_name"] is None
        assert item["effective_valid_to"] == "2025-02-01"
        assert client.get(url, params={"as_of": "2025-02-01"}).json() == []


def test_appointment_history_transfer_boundary(staff_db: Path) -> None:
    """TC-04（AC-09）: 就任履歴は所属期間に開始日を含む就任だけを店舗名付きで返す。"""
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        # Arrange: 譲渡前に、譲渡前開始と譲渡後開始の就任を登録する
        store = _register_store(app, "就任譲渡店")
        stores = app.state.store_commands
        assert _login(client, "corp-a") == 200
        person = _register_staff(client)
        qual = client.post(
            f"/api/tenant/staff/{person['id']}/qualifications",
            json={
                "kind": "薬剤師",
                "identifier": "PH-414-3",
                "experience_years": "5",
                "valid_from": "2020-01-01",
                "valid_to": "2030-01-01",
            },
        )
        assert qual.status_code == 201, qual.text
        appointments_url = f"/api/tenant/staff/{person['id']}/appointments"
        before = client.post(
            appointments_url,
            json={
                "store_id": store,
                "valid_from": "2025-02-01",
                "valid_to": "2025-05-01",
                "tenure_from": "2025-01-01",
                "weekly_hours": "40",
            },
        )
        assert before.status_code == 201, before.text
        after = client.post(
            appointments_url,
            json={
                "store_id": store,
                "valid_from": "2025-05-01",
                "tenure_from": "2025-01-01",
                "weekly_hours": "40",
            },
        )
        assert after.status_code == 201, after.text
        stores.transfer_corporation(
            store,
            TransferStoreCorporationInput("corp-b", effective_date=date(2025, 3, 1)),
        )

        # Act
        history = client.get(f"{appointments_url}/history")

        # Assert: 旧法人期間に開始日を含む就任だけが店舗名付きで残る
        assert history.status_code == 200, history.text
        assert [(item["id"], item["store_name"]) for item in history.json()] == [
            (before.json()["id"], "就任譲渡店")
        ]
