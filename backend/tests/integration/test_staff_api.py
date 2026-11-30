"""スタッフ登録とアカウントの一体性を API で検証する。"""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from threading import Barrier

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.application.staff.relations_service import StaffRelationsService
from app.application.store.contracts import (
    RegisterFacilityLicenseInput,
    RegisterStoreInput,
    TransferStoreCorporationInput,
)
from app.domain.auth.entities import RoleAssignment, User
from app.domain.auth.identifiers import RoleAssignmentId, TenantId, UserId
from app.domain.auth.primitives import PlainPassword, UserDisplayName, UserEmail
from app.domain.auth.value_objects import AuthScope, RoleName
from app.domain.foundation.primitives import AwareDatetime
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.config import Settings
from app.infrastructure.persistence.auth_unit_of_work import SqlAlchemyAuthUnitOfWork
from app.infrastructure.persistence.database import (
    corporations_table,
    create_app_engine,
    staff_schedule_grants_table,
    staff_schedule_revocations_table,
)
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
            "role": "担当",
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
        corrected = client.put(route, json={**assignment, "role": "窓口"})
        assert corrected.status_code == 200, corrected.text
        assert corrected.json()["id"] == before["id"]
        past = client.get(
            url, params={"as_of": "2025-04-01", "recorded_as_of": before["recorded_at"]}
        )
        assert [item["role"] for item in past.json()] == ["担当"]
        changed = client.post(
            f"{route}/change",
            json={**assignment, "valid_from": "2025-04-01", "role": "在庫"},
        )
        assert changed.status_code == 201, changed.text
        before_change = client.get(url, params={"as_of": "2025-03-31"}).json()
        after_change = client.get(url, params={"as_of": "2025-04-01"}).json()
        assert any(item["id"] == before["id"] and item["role"] == "窓口" for item in before_change)
        assert not any(item["id"] == before["id"] for item in after_change)
        assert any(item["id"] == changed.json()["id"] for item in after_change)

        contract_route = f"{url}/{contract.json()['id']}/end"
        assert client.post(contract_route, json={"end_date": "2025-05-01"}).status_code == 200
        assert len(client.get(url, params={"as_of": "2025-05-01"}).json()) == 2
        assert _login(client, "corp-a", "staff@example.com") == 200
        assert client.get("/api/auth/me").json()["roles"] == ["clerk"]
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
            "role": "担当",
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
                "role": "担当",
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
            "role": "担当",
            "store_id": store_id,
            "valid_from": today.isoformat(),
            "valid_to": transfer_day.isoformat(),
        }
        staff = f"/api/tenant/staff/{person['id']}"
        assert client.post(f"{staff}/relations", json=assignment).status_code == 201
        grant = f"{staff}/store-schedule-access/{store_id}"
        url = f"/api/tenant/stores/{store_id}/schedule"
        body = {
            "data": {"weekly": [{"weekday": 1, "intervals": [{"start": "09:00", "end": "18:00"}]}]}
        }

        assert _login(client, "corp-a", _REGISTRATION["email"]) == 200
        assert client.get(url).status_code == 403
        assert client.put(grant).status_code == 403
        assert _login(client, "corp-b") == 200
        assert client.put(grant).status_code == 404
        assert _login(client, "corp-a") == 200
        clock.instant = datetime.now(UTC)
        monkeypatch.setattr(app.state.staff_schedule_service, "_clock", clock)
        monkeypatch.setattr(stores, "_clock", clock)
        assert client.put(grant).status_code == 204
        assert _login(client, "corp-a", _REGISTRATION["email"]) == 200
        assert client.get(f"/api/tenant/stores/{other_store}/schedule").status_code == 403
        result = client.post(url, json=body)
        assert result.status_code == 201, result.text
        assert result.json()["recorded_by"] == person["user_id"]
        assert client.get(url).json()["weekly"][0]["weekday"] == 1

        assert _login(client, "corp-a") == 200
        assert client.delete(grant).status_code == 204
        assert _login(client, "corp-a", _REGISTRATION["email"]) == 200
        assert client.post(url, json=body).status_code == 403
        assert _login(client, "corp-a") == 200
        assert client.put(grant).status_code == 204
        assert _login(client, "corp-a", _REGISTRATION["email"]) == 200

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

    engine = create_app_engine(str(staff_db))
    try:
        with engine.connect() as connection:
            grants = connection.execute(select(staff_schedule_grants_table)).mappings().all()
            revocations = (
                connection.execute(select(staff_schedule_revocations_table)).mappings().all()
            )
    finally:
        engine.dispose()
    assert len(grants) == 2
    assert len(revocations) == 1
    revoked = revocations[0]
    initial_grant = next(
        grant_row for grant_row in grants if grant_row["id"] == revoked["grant_id"]
    )
    assert initial_grant["granted_by"] == revoked["revoked_by"] == "admin-corp-a"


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
        staff = client.post("/api/tenant/staff", json=_REGISTRATION)
        assert staff.status_code == 201, staff.text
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
            return client.post(
                path, json={**data, "kind": "actual", "store_id": store_id, "confirmed": True}
            ).status_code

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


def test_csv_work_import_is_atomic_and_retries_keep_the_original(staff_db: Path) -> None:
    app = create_app(Settings(database_path=str(staff_db)))
    with TestClient(app, headers=_HEADERS) as client:
        stores = app.state.store_commands
        store = stores.register_store(
            RegisterStoreInput("勤怠取込店舗", "corp-a", effective_from=date(2025, 1, 1))
        ).id
        foreign_store = stores.register_store(
            RegisterStoreInput("他社取込店舗", "corp-b", effective_from=date(2025, 1, 1))
        ).id
        assert _login(client, "corp-b") == 200
        foreign_staff = client.post("/api/tenant/staff", json=_REGISTRATION)
        assert foreign_staff.status_code == 201, foreign_staff.text
        assert _login(client, "corp-a") == 200
        person = client.post("/api/tenant/staff", json=_REGISTRATION)
        assert person.status_code == 201, person.text
        staff_id = person.json()["id"]
        work = f"/api/tenant/staff/{staff_id}/work-records"
        path = "/api/tenant/work-record-imports"
        header = "record_id,staff_code,store_code,start,end,breaks\n"
        original = (
            "entry1,E1,S1,2025-05-01T09:00:00+09:00,2025-05-01T18:00:00+09:00,"
            "2025-05-01T12:00:00+09:00/2025-05-01T13:00:00+09:00"
        )
        options = {
            "source": "time-system",
            "staff_map": {"E1": staff_id, "other": foreign_staff.json()["id"]},
            "store_map": {"S1": store, "foreign": foreign_store},
        }

        malformed = client.post(
            path,
            json={**options, "csv_text": header + original, "staff_map": {"private-code": None}},
        )
        assert malformed.status_code == 422
        assert "private-code" not in malformed.text

        imported = client.post(path, json={**options, "csv_text": header + original})
        assert imported.status_code == 200, imported.text
        assert imported.json() == {"imported": 1, "skipped": 0}
        initial = client.get(work).json()[0]
        assert initial["data"]["kind"] == "actual"
        assert initial["data"]["confirmed"] is False
        assert len(initial["data"]["breaks"]) == 1
        normalized = (
            "entry1,E1,S1,2025-05-01T00:00:00Z,2025-05-01T09:00:00Z,"
            "2025-05-01T03:00:00Z/2025-05-01T04:00:00Z"
        )
        repeated = client.post(path, json={**options, "csv_text": header + normalized})
        assert repeated.status_code == 200, repeated.text
        assert repeated.json() == {"imported": 0, "skipped": 1}
        different = original.replace("18:00:00", "18:30:00")
        assert (
            client.post(path, json={**options, "csv_text": header + different}).status_code == 409
        )

        fresh = "entry2,E1,S1,2025-05-02T00:00:00Z,2025-05-02T09:00:00Z,"
        extra = fresh.replace("entry2", "entry3")
        for invalid, status in (
            (extra, 409),
            (extra.replace("E1", "missing"), 422),
            (extra.replace("E1", "other"), 422),
            (extra.replace("S1", "foreign"), 422),
        ):
            batch = client.post(path, json={**options, "csv_text": header + fresh + "\n" + invalid})
            assert batch.status_code == status, batch.text
            assert batch.json()["details"]["row"] == 3
            assert client.get(work).json() == [initial]

        committed = client.post(path, json={**options, "csv_text": header + fresh})
        assert committed.json() == {"imported": 1, "skipped": 0}
        verified = client.put(
            f"{work}/{initial['id']}",
            json={**initial["data"], "confirmed": True, "correction_reason": "取込結果を確認"},
        )
        assert verified.status_code == 200, verified.text
        assert client.post(path, json={**options, "csv_text": header + original}).json() == {
            "imported": 0,
            "skipped": 1,
        }

        stores.transfer_corporation(
            store, TransferStoreCorporationInput("corp-b", effective_date=date(2025, 5, 1))
        )
        historical_retry = client.post(path, json={**options, "csv_text": header + original})
        assert historical_retry.status_code == 422
        assert historical_retry.json()["details"]["row"] == 2
