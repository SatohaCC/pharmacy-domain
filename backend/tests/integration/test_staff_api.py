"""スタッフ登録とアカウントの一体性を API で検証する。"""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.auth.primitives import PlainPassword, UserDisplayName, UserEmail
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.foundation.primitives import AwareDatetime
from app.infrastructure.config import Settings
from app.infrastructure.persistence.auth_unit_of_work import SqlAlchemyAuthUnitOfWork
from app.infrastructure.persistence.database import corporations_table, create_app_engine
from app.infrastructure.persistence.staff_repository import SqlAlchemyStaffRepository
from app.infrastructure.security.password_hasher import ScryptPasswordHasher
from app.main import create_app

_PASSWORD = "TenantExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}
_PROFILE = {"family_name": "山田", "given_name": "花子"}
_REGISTRATION = {**_PROFILE, "email": "staff@example.com", "password": _PASSWORD, "role": "clerk"}


def seed_staff_admins(database_target: str) -> None:
    engine = create_app_engine(database_target)
    stamp = AwareDatetime(datetime.now(UTC))
    try:
        with engine.begin() as connection:
            for tenant in ("corp-a", "corp-b"):
                connection.execute(
                    corporations_table.insert().values(
                        id=tenant,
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
    command.upgrade(Config(str(Path(__file__).resolve().parents[2] / "alembic.ini")), "head")
    seed_staff_admins(str(path))
    return path


def _login(client: TestClient, tenant: str, email: str = "admin@example.com") -> int:
    return client.post(
        "/api/auth/login",
        json={"scope_type": "tenant", "tenant_id": tenant, "email": email, "password": _PASSWORD},
    ).status_code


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
        assert _login(staff, "corp-a", "staff@example.com") == 200
        assert staff.get("/api/tenant/staff").status_code == 403
        assert _login(other, "corp-b") == 200
        assert other.get("/api/tenant/staff").json() == []
        assert other.patch(route, json=_PROFILE).status_code == 404
        assert other.post(f"{route}/deactivate").status_code == 404
        same_email = other.post("/api/tenant/staff", json=_REGISTRATION)
        assert same_email.status_code == 201, same_email.text
        assert same_email.json()["user_id"] != person["user_id"]
        assert same_email.json()["id"] != person["id"]
        updated = admin.patch(route, json={**_PROFILE, "given_name": "太郎"})
        assert updated.status_code == 200, updated.text
        assert updated.json()["given_name"] == "太郎"
        disabled = admin.post(f"{route}/deactivate")
        assert disabled.status_code == 200, disabled.text
        assert disabled.json()["active"] is False
        assert staff.get("/api/auth/me").status_code == 401
        assert staff.post("/api/auth/refresh").status_code == 401
        assert _login(staff, "corp-a", "staff@example.com") == 401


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
        assert _login(client, "corp-a", "staff@example.com") == 401
    engine = create_app_engine(str(staff_db))
    try:
        with SqlAlchemyAuthUnitOfWork(engine) as uow:
            assert (
                uow.users.get_by_email_in_scope(
                    UserEmail("staff@example.com"), AuthScope.tenant(TenantId("corp-a"))
                )
                is None
            )
    finally:
        engine.dispose()


def test_staff_migration_refuses_downgrade_with_registered_staff(staff_db: Path) -> None:
    config = Config(str(Path(__file__).resolve().parents[2] / "alembic.ini"))
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        assert _login(client, "corp-a") == 200
        assert client.post("/api/tenant/staff", json=_REGISTRATION).status_code == 201

        with pytest.raises(RuntimeError, match="スタッフが登録されている"):
            command.downgrade(config, "0017_corporation_store_brands")

        assert len(client.get("/api/tenant/staff").json()) == 1
