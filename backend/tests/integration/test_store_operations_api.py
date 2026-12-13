"""店舗運用情報を実際の API と SQLite マイグレーション経由で検証する。"""

from collections.abc import Iterator
from datetime import date
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.application.auth.contracts import AuthPrincipal
from app.application.store.contracts import RegisterStoreInput
from app.application.store.operation_ports import AuditedStoreOperation
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.store.identifiers import StoreId
from app.infrastructure.config import Settings
from app.infrastructure.persistence.store_operation_repository import (
    SqlAlchemyStoreOperationRepository,
)
from app.main import APP_ENGINE_RESOURCE_NAME, create_app
from app.presentation.dependencies import get_current_auth_principal

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
_CSRF_HEADERS = {"X-Requested-With": "XMLHttpRequest"}


def _vendor() -> AuthPrincipal:
    return AuthPrincipal(
        user_id="vendor-1",
        email="admin@vendor.example.com",
        display_name="システム管理者",
        scope_type="vendor",
        tenant_id=None,
        roles=("vendor_admin",),
    )


def _tenant() -> AuthPrincipal:
    return AuthPrincipal(
        user_id="tenant-1",
        email="admin@pharmacy.example.com",
        display_name="薬局管理者",
        scope_type="tenant",
        tenant_id="corporation-1",
        roles=("tenant_admin",),
    )


@pytest.fixture
def registered_store(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[FastAPI, TestClient, str, str, str]]:
    db_path = str(tmp_path / "store_operations.db")
    monkeypatch.setenv("DATABASE_PATH", db_path)
    alembic = Config(str(_ALEMBIC_INI))
    command.upgrade(alembic, "0013_store_locations_and_brands")
    app = create_app(Settings(database_path=db_path))
    app.dependency_overrides[get_current_auth_principal] = _vendor
    with TestClient(app, headers=_CSRF_HEADERS) as client:
        engine = app.state.resources.require(APP_ENGINE_RESOURCE_NAME, sa.Engine)
        with engine.begin() as conn:
            conn.execute(
                sa.text(
                    "INSERT INTO corporations "
                    "(id, category, name, representative_name, corporate_number, address, "
                    "status, usage_status, created_at, updated_at) "
                    "VALUES ('corp-ops-1', 'individual', 'ひかり薬局', '薬局花子', NULL, '', "
                    "'active', 'active', '2025-01-01T00:00:00+00:00', "
                    "'2025-01-01T00:00:00+00:00')"
                )
            )

        stores = []
        for name in ("ひかり薬局本店", "ひかり薬局支店"):
            store = app.state.store_commands.register_store(
                RegisterStoreInput(
                    name=name,
                    corporation_id="corp-ops-1",
                    business_status="open",
                    effective_from=date(2025, 1, 1),
                )
            )
            stores.append(store)
    command.upgrade(alembic, "head")
    with TestClient(app, headers=_CSRF_HEADERS) as client:
        yield (
            app,
            client,
            f"/api/stores/{stores[0].id}",
            f"/api/stores/{stores[1].id}",
            stores[0].created_at.isoformat(),
        )


def test_basic_operations_save_is_atomic(
    registered_store: tuple[FastAPI, TestClient, str, str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _, client, path, _, _ = registered_store
    valid_from = "2026-06-01"
    body = {
        "valid_from": valid_from,
        "contact": {"phone": "03-1234-5678"},
        "schedule": {"weekly": [{"weekday": 1, "intervals": [{"start": "17:00", "end": "09:00"}]}]},
    }
    rejected = client.post(f"{path}/operations/basic", json=body)
    assert rejected.status_code == 422, rejected.text
    snapshot = client.get(f"{path}/operations", params={"as_of": valid_from}).json()
    assert snapshot["contact"] is None
    assert snapshot["schedule"] is None

    weekly = [{"weekday": 1, "intervals": [{"start": "09:00", "end": "17:00"}]}]
    body["schedule"] = {"weekly": weekly}
    original_add = SqlAlchemyStoreOperationRepository.add
    writes = 0

    def fail_on_second_write(
        repo: SqlAlchemyStoreOperationRepository,
        store_id: StoreId,
        operation: AuditedStoreOperation,
    ) -> None:
        nonlocal writes
        writes += 1
        if writes == 2:
            raise DomainValidationError("営業時間を書き込めませんでした。")
        original_add(repo, store_id, operation)

    with monkeypatch.context() as patch:
        patch.setattr(SqlAlchemyStoreOperationRepository, "add", fail_on_second_write)
        failed = client.post(f"{path}/operations/basic", json=body)
        assert failed.status_code == 422, failed.text
        assert writes == 2
    snapshot = client.get(f"{path}/operations", params={"as_of": valid_from}).json()
    assert snapshot["contact"] is None
    assert snapshot["schedule"] is None

    saved = client.post(f"{path}/operations/basic", json=body)
    assert saved.status_code == 201, saved.text
    snapshot = client.get(f"{path}/operations", params={"as_of": valid_from}).json()
    assert snapshot["contact"]["data"]["phone"] == "03-1234-5678"
    assert snapshot["schedule"]["data"]["weekly"] == weekly
    schedule_before = snapshot["schedule"]
    contact_only = client.post(
        f"{path}/operations/basic",
        json={"valid_from": "2026-07-01", "contact": {"phone": "03-7777-8888"}},
    )
    assert contact_only.status_code == 201, contact_only.text
    snapshot = client.get(f"{path}/operations", params={"as_of": "2026-07-01"}).json()
    assert snapshot["contact"]["data"]["phone"] == "03-7777-8888"
    assert snapshot["schedule"] == schedule_before


def test_settings_save_is_atomic(
    registered_store: tuple[FastAPI, TestClient, str, str, str],
) -> None:
    _, client, path, _, _ = registered_store
    rejected = client.patch(
        f"{path}/settings", json={"name": "改称後", "business_status": "preparing"}
    )
    assert rejected.status_code == 422, rejected.text
    assert client.get(path).json()["name"] == "ひかり薬局本店"

    saved = client.patch(
        f"{path}/settings",
        json={"name": "改称後", "business_status": "suspended", "system_input_status": "read_only"},
    )
    assert saved.status_code == 200, saved.text
    store = client.get(path).json()
    assert (store["name"], store["business_status"], store["system_input_status"]) == (
        "改称後",
        "suspended",
        "read_only",
    )


def test_api_round_trip_and_bitemporal_snapshots(
    registered_store: tuple[FastAPI, TestClient, str, str, str],
) -> None:
    _, client, path, other, registered_at = registered_store
    day = {"as_of": "2026-06-01"}
    initial = client.get(f"{path}/operations", params=day)
    assert initial.status_code == 200
    assert initial.json() == {
        "as_of": "2026-06-01",
        "contact": None,
        "schedule": None,
        "postings": None,
    }
    assert client.get(f"{path}/opening-hours", params={"on": day["as_of"]}).json() is None

    contact = {"phone": "03-1234-5678", "fax": "03-1234-5679", "email": "info@pharmacy.example.com"}
    first = client.post(
        f"{path}/operations/contact",
        json={"valid_from": "2026-01-01", "data": contact, "evidence": "開局時の案内"},
    )
    assert first.status_code == 201, first.text
    assert first.json()["recorded_by"] == "vendor-1"
    assert first.json()["evidence"] == "開局時の案内"

    postings = {
        "confirmations": [
            {
                "topic": "free_itemized_statement_including_zero_payment",
                "premises_confirmed": True,
                "website_confirmed": False,
            },
            {
                "topic": "itemized_statement_opt_out",
                "premises_confirmed": False,
                "website_confirmed": True,
            },
        ]
    }
    response = client.post(
        f"{path}/operations/postings", json={"valid_from": "2026-01-01", "data": postings}
    )
    assert response.status_code == 201, response.text
    for invalid_flags in (
        {"premises_confirmed": "yes", "website_confirmed": False},
        {"premises_confirmed": True, "website_confirmed": 0},
    ):
        invalid_posting = client.post(
            f"{path}/operations/postings",
            json={
                "valid_from": "2026-01-01",
                "data": {"confirmations": [{"topic": "opening_hours", **invalid_flags}]},
            },
        )
        assert invalid_posting.status_code == 422, invalid_posting.text

    future = client.post(
        f"{path}/operations/contact",
        json={"valid_from": "2099-09-01", "data": {"phone": "03-2222-3333"}},
    )
    correction = client.post(
        f"{path}/operations/contact",
        json={"valid_from": "2026-01-01", "data": {**contact, "fax": None}},
    )
    assert future.status_code == correction.status_code == 201

    current_response = client.get(f"{path}/operations", params=day)
    prior_response = client.get(
        f"{path}/operations", params={**day, "recorded_as_of": first.json()["recorded_at"]}
    )
    assert current_response.status_code == prior_response.status_code == 200
    current = current_response.json()
    prior = prior_response.json()
    assert current["contact"]["data"] == {**contact, "fax": None}
    assert current["postings"]["data"] == postings
    assert current["postings"]["revision"] == response.json()
    assert prior["contact"]["data"] == contact
    assert prior["postings"] is None
    assert (
        client.get(f"{path}/operations", params={**day, "recorded_as_of": registered_at}).json()[
            "contact"
        ]
        is None
    )
    next_day = client.get(f"{path}/operations", params={"as_of": "2099-09-01"}).json()
    assert next_day["contact"]["data"]["phone"] == "03-2222-3333"
    assert client.get(f"{other}/operations", params=day).json()["contact"] is None


def test_api_returns_daily_hours_and_all_classifications(
    registered_store: tuple[FastAPI, TestClient, str, str, str],
) -> None:
    _, client, path, _, _ = registered_store
    regular = [{"start": "09:00", "end": "17:00"}]
    holiday = [{"start": "02:00", "end": "04:00"}]
    rotation = [{"start": "10:00", "end": "12:00"}]
    data = {
        "weekly": [{"weekday": 1, "intervals": regular}, {"weekday": 2, "intervals": regular}],
        "exceptions": [
            {"on": "2026-06-01", "kind": "holiday", "intervals": holiday},
            {"on": "2026-06-02", "kind": "temporary_closure"},
        ],
        "rotations": [{"on": "2026-06-01", "intervals": rotation}],
    }
    first = client.post(
        f"{path}/operations/schedule", json={"valid_from": "2026-01-01", "data": data}
    )
    assert first.status_code == 201, first.text

    day = client.get(f"{path}/opening-hours", params={"on": "2026-06-01"})
    assert day.status_code == 200, day.text
    assert day.json() == {
        "on": "2026-06-01",
        "regular_intervals": regular,
        "opening_intervals": holiday,
        "rotation_intervals": rotation,
        "exception_kind": "holiday",
        "status": None,
    }
    for at, expected in (
        ("2026-05-31T17:00:00Z", "within_business_hours"),
        ("2026-06-01T04:00:00+09:00", "outside_hours"),
        ("2026-06-01T10:00:00+09:00", "holiday_rotation"),
        ("2026-06-02T10:00:00+09:00", "temporary_closure"),
    ):
        resolved = client.get(f"{path}/opening-hours/status", params={"at": at})
        assert resolved.status_code == 200, resolved.text
        assert resolved.json()["status"] == expected

    for week in (
        {"weekday": 1, "intervals": [{"start": "12:00", "end": "09:00"}]},
        {"weekday": True, "intervals": regular},
        {"weekday": 1.0, "intervals": regular},
    ):
        invalid = client.post(
            f"{path}/operations/schedule",
            json={"valid_from": "2026-01-01", "data": {"weekly": [week]}},
        )
        assert invalid.status_code == 422, invalid.text
    assert client.get(f"{path}/opening-hours", params={"on": "2026-06-01"}).json() == day.json()

    corrected = client.post(
        f"{path}/operations/schedule", json={"valid_from": "2026-01-01", "data": {"weekly": []}}
    )
    assert corrected.status_code == 201, corrected.text
    params = {"at": "2026-06-01T10:00:00+09:00"}
    assert (
        client.get(f"{path}/opening-hours/status", params=params).json()["status"]
        == "outside_hours"
    )
    historical = client.get(
        f"{path}/opening-hours/status",
        params={**params, "recorded_as_of": first.json()["recorded_at"]},
    )
    assert historical.status_code == 200, historical.text
    assert historical.json()["status"] == "holiday_rotation"


def test_api_applies_vendor_authorization_and_csrf(
    registered_store: tuple[FastAPI, TestClient, str, str, str],
) -> None:
    app, client, path, _, _ = registered_store
    csrf = client.post(
        f"{path}/operations/contact", headers={"X-Requested-With": ""}, json={"data": {}}
    )
    assert csrf.status_code == 403
    assert csrf.json()["code"] == "CSRF_VALIDATION_FAILED"

    app.dependency_overrides[get_current_auth_principal] = _tenant
    assert client.get(f"{path}/operations").status_code == 403
    assert client.get(f"{path}/opening-hours", params={"on": "2026-06-01"}).status_code == 403
    assert client.post(f"{path}/operations/postings", json={"data": {}}).status_code == 403


def test_basic_operations_supports_optional_evidence(
    registered_store: tuple[FastAPI, TestClient, str, str, str],
) -> None:
    """基本情報一括保存で evidence の省略・非空指定がいずれも機能することを検証する。"""
    _, client, path, _, _ = registered_store

    without_evidence = client.post(
        f"{path}/operations/basic",
        json={"valid_from": "2026-01-01", "contact": {"phone": "03-1111-2222"}},
    )
    assert without_evidence.status_code == 201, without_evidence.text
    assert without_evidence.json()[0]["evidence"] is None

    with_evidence = client.post(
        f"{path}/operations/basic",
        json={
            "valid_from": "2026-01-02",
            "contact": {"phone": "03-3333-4444"},
            "evidence": "電話回線切替案内",
        },
    )
    assert with_evidence.status_code == 201, with_evidence.text
    assert with_evidence.json()[0]["evidence"] == "電話回線切替案内"


def test_schedule_save_rejected_for_closed_and_suspended_stores(
    registered_store: tuple[FastAPI, TestClient, str, str, str],
) -> None:
    """閉店・休止店舗の営業時間保存が拒否され、既存記録が残ることを検証する。"""
    _, client, path, other_path, _ = registered_store
    weekly = [{"weekday": 1, "intervals": [{"start": "09:00", "end": "17:00"}]}]

    saved = client.post(
        f"{path}/operations/schedule", json={"valid_from": "2026-01-01", "data": {"weekly": weekly}}
    )
    assert saved.status_code == 201, saved.text

    closed = client.patch(
        f"{path}/business-status",
        json={"business_status": "closed", "effective_date": "2026-06-01"},
    )
    assert closed.status_code == 200, closed.text

    rejected = client.post(
        f"{path}/operations/schedule",
        json={"valid_from": "2026-06-15", "data": {"weekly": []}},
    )
    assert rejected.status_code == 422, rejected.text
    assert rejected.json()["code"] == "INVALID_STORE_UPDATE"
    assert rejected.json()["details"] == {"business_status": "closed"}

    basic_rejected = client.post(
        f"{path}/operations/basic",
        json={
            "valid_from": "2026-06-15",
            "contact": {"phone": "03-9999-9999"},
            "schedule": {"weekly": weekly},
        },
    )
    assert basic_rejected.status_code == 422, basic_rejected.text
    snapshot = client.get(f"{path}/operations", params={"as_of": "2026-06-15"}).json()
    assert snapshot["contact"] is None

    hours = client.get(f"{path}/opening-hours", params={"on": "2026-06-15"})
    assert hours.status_code == 200, hours.text
    assert hours.json()["regular_intervals"] == [{"start": "09:00", "end": "17:00"}]

    contact = client.post(
        f"{path}/operations/contact",
        json={"valid_from": "2026-06-15", "data": {"phone": "03-1234-5678"}},
    )
    assert contact.status_code == 201, contact.text

    suspended = client.patch(
        f"{other_path}/business-status",
        json={"business_status": "suspended", "effective_date": "2026-06-01"},
    )
    assert suspended.status_code == 200, suspended.text

    rejected_suspended = client.post(
        f"{other_path}/operations/schedule",
        json={"valid_from": "2026-06-15", "data": {"weekly": weekly}},
    )
    assert rejected_suspended.status_code == 422, rejected_suspended.text
    assert rejected_suspended.json()["code"] == "INVALID_STORE_UPDATE"
    assert rejected_suspended.json()["details"] == {"business_status": "suspended"}
