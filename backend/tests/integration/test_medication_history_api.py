"""#262 の薬歴認可・設定の公開 API 統合テスト。"""

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Literal, cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select

from app.application.store.contracts import ChangeStoreBusinessStatusInput, RegisterStoreInput
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.clock import SystemClock
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import (
    care_events_table,
    care_patient_profiles_table,
    create_app_engine,
    tenant_audit_logs_table,
)
from app.main import create_app
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_API = "/api/tenant/medication-history"
_ACCESS = "/api/tenant/access/accounts"
_PASSWORD = "TenantExample123!"
_HEADERS = {"X-Requested-With": "XMLHttpRequest"}
_PATIENT = "synthetic-patient"
_OCCURRED = "2026-01-01T10:00:00+09:00"


@dataclass(frozen=True)
class CareScenario:
    app: FastAPI
    admin: TestClient
    writer: TestClient
    tenant_b: TestClient
    store_a: str
    store_b: str
    foreign_store: str
    writer_id: str


def _login(client: TestClient, tenant: str, user: str = "admin") -> None:
    for pw in (_PASSWORD, f"{_PASSWORD}Changed1"):
        response = client.post(
            "/api/auth/login",
            json={
                "scope_type": "tenant",
                "tenant_id": tenant,
                "login_id": user,
                "password": pw,
            },
        )
        if response.status_code == 200:
            if response.json()["user"].get("must_change_password"):
                changed = client.post(
                    "/api/auth/change-password",
                    json={
                        "current_password": pw,
                        "new_password": f"{_PASSWORD}Changed1",
                    },
                )
                assert changed.status_code == 200, changed.text
            return
    assert response.status_code == 200, response.text


def _staff(client: TestClient, login_id: str) -> tuple[str, str]:
    response = client.post(
        "/api/tenant/staff",
        json={
            "family_name": "検証",
            "given_name": "スタッフ",
            "login_id": login_id,
            "password": _PASSWORD,
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    return str(body["user_id"]), str(body["id"])


def _grant(
    client: TestClient, user: str, operation: str, store: str | None, action: str = "grant"
) -> Response:
    return cast(
        Response,
        client.post(
            f"{_ACCESS}/{user}/permissions/{action}",
            json={
                "operation": operation,
                "target_scope": "store" if store else "self",
                "store_id": store,
            },
        ),
    )


def _store(app: FastAPI, name: str, tenant: str) -> str:
    result = app.state.store_commands.register_store(
        RegisterStoreInput(
            name, tenant, business_status="open", effective_from=datetime.now(JAPAN_TIME).date()
        )
    )
    return str(result.id)


@pytest.fixture
def care(store_access_db: Path) -> Iterator[CareScenario]:
    database = str(store_access_db)
    engine = create_app_engine(database)
    try:
        with engine.begin() as connection:
            connection.execute(
                care_patient_profiles_table.insert(),
                [
                    {
                        "tenant_id": "corp-a",
                        "patient_id": _PATIENT,
                        "allergies": ["検証用A"],
                        "adverse_reactions": ["検証用副作用A"],
                    },
                    {
                        "tenant_id": "corp-a",
                        "patient_id": "another-patient",
                        "allergies": [],
                        "adverse_reactions": [],
                    },
                    {
                        "tenant_id": "corp-b",
                        "patient_id": _PATIENT,
                        "allergies": ["検証用B"],
                        "adverse_reactions": [],
                    },
                    {
                        "tenant_id": "corp-b",
                        "patient_id": "foreign-only",
                        "allergies": [],
                        "adverse_reactions": [],
                    },
                ],
            )
    finally:
        engine.dispose()

    app = create_app(Settings(database_path=database))
    with ExitStack() as stack:
        admin, writer, tenant_b = (
            stack.enter_context(TestClient(app, headers=_HEADERS)) for _ in range(3)
        )
        _login(admin, "corp-a")
        _login(tenant_b, "corp-b")
        store_a = _store(app, "A店", "corp-a")
        store_b = _store(app, "B店", "corp-a")
        foreign_store = _store(app, "他法人店舗", "corp-b")
        writer_id, _ = _staff(admin, "writer")
        for store in (store_a, store_b):
            assert _grant(admin, writer_id, "medication_history_write", store).status_code == 200
        assert _grant(admin, writer_id, "medication_history_read", store_a).status_code == 200
        _login(writer, "corp-a", "writer")
        yield CareScenario(app, admin, writer, tenant_b, store_a, store_b, foreign_store, writer_id)


def _import_demo(
    client: TestClient, store: str, patient: str = _PATIENT, **changes: str
) -> Response:
    payload = {
        "format": "pharmacy-demo-nsips/v1",
        "receiptId": "demo-001",
        "patientId": patient,
        "receivedAt": _OCCURRED,
        **changes,
    }
    return cast(
        Response,
        client.post(
            f"{_API}/stores/{store}/nsips-import",
            json={"patient_id": patient, "payload": json.dumps(payload)},
        ),
    )


def test_demo_nsips_parallel_retry_reuses_event_and_preserves_draft(
    care: CareScenario, store_access_db: Path
) -> None:
    with ThreadPoolExecutor(max_workers=2) as executor:
        attempts = [executor.submit(_import_demo, care.writer, care.store_a) for _ in range(2)]
        first, second = (attempt.result() for attempt in attempts)
    assert first.status_code == second.status_code == 200, (first.text, second.text)
    assert first.json() == second.json()
    event_id = first.json()["id"]
    draft = care.writer.put(
        f"{_API}/stores/{care.store_a}/events/{event_id}/draft",
        json={"version": 1, "entries": {"SOAP": "架空の記載"}},
    )
    assert draft.status_code == 200, draft.text

    retry = _import_demo(care.writer, care.store_a, receivedAt="2026-01-01T01:00:00Z")
    updated = _import_demo(care.writer, care.store_a, receivedAt="2026-01-01T11:00:00+09:00")
    history = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history", json={"patient_id": _PATIENT}
    )

    assert retry.status_code == 200 and retry.json() == draft.json()
    assert updated.status_code == 200 and updated.json() == {"id": event_id, "version": 3}
    assert _import_demo(care.writer, care.store_a, "another-patient").status_code == 409
    assert history.status_code == 200, history.text
    assert [event["id"] for event in history.json()["events"]] == [event_id]
    assert history.json()["events"][0]["draft"] == {"SOAP": "架空の記載"}
    assert datetime.fromisoformat(history.json()["events"][0]["occurred_at"]) == (
        datetime.fromisoformat("2026-01-01T11:00:00+09:00")
    )

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as connection:
            events = care_events_table
            stored = connection.execute(select(events).where(events.c.id == event_id)).one()
            logs = tenant_audit_logs_table
            audits = connection.execute(
                select(logs).where(
                    logs.c.resource_id == event_id,
                    logs.c.resource_type == "care_event_nsips_import",
                )
            ).all()
    finally:
        engine.dispose()
    assert stored.source_receipt_id == "demo-001"
    # 初回作成・並行再送・同一時刻再送・同日別時刻更新の4回分が記録される。
    assert len(audits) == 4
    assert {audit.operation_type for audit in audits} == {"create", "update"}
    assert {
        (audit.tenant_id, audit.store_id, audit.patient_id, audit.outcome) for audit in audits
    } == {("corp-a", care.store_a, _PATIENT, "success")}
    created = next(
        audit
        for audit in audits
        if audit.after_summary == {"event_type_id": "prescription", "version": 1}
    )
    assert (
        created.operation_type,
        created.tenant_id,
        created.store_id,
        created.patient_id,
        created.outcome,
        created.after_summary,
    ) == (
        "create",
        "corp-a",
        care.store_a,
        _PATIENT,
        "success",
        {"event_type_id": "prescription", "version": 1},
    )


def test_demo_nsips_denies_ineligible_store_patient_and_time(
    care: CareScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime.now(JAPAN_TIME)
    monkeypatch.setattr(SystemClock, "now", lambda _clock: now)
    assert _import_demo(care.writer, care.foreign_store).status_code == 403
    assert _import_demo(care.writer, care.store_a, "foreign-only").status_code == 404
    assert _import_demo(care.writer, care.store_a, "not-registered").status_code == 404
    assert _import_demo(care.writer, care.store_a, patientId="foreign-only").status_code == 422
    assert (
        _import_demo(
            care.writer, care.store_a, receivedAt=(now + timedelta(microseconds=1)).isoformat()
        ).status_code
        == 422
    )
    assert (
        _grant(
            care.admin, care.writer_id, "medication_history_write", care.store_a, "revoke"
        ).status_code
        == 200
    )
    assert _import_demo(care.writer, care.store_a).status_code == 403
    history = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history", json={"patient_id": _PATIENT}
    )
    assert history.status_code == 200, history.text
    assert history.json()["events"] == []
    assert _import_demo(care.writer, care.store_b, receivedAt=now.isoformat()).status_code == 200


def test_demo_nsips_import_reports_unavailable_prescription_type(
    care: CareScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    import app.infrastructure.persistence.nsips_care_reception_gateway as gateway_module

    gateway = gateway_module.SqlAlchemyNsipsCareReceptionGateway
    original = gateway._resolve_event_type
    monkeypatch.setattr(
        gateway,
        "_resolve_event_type",
        lambda self, tenant_id, event_type_id: (
            (None, "")
            if event_type_id == "prescription"
            else original(self, tenant_id, event_type_id)
        ),
    )
    response = _import_demo(care.writer, care.store_a)
    assert response.status_code == 422, response.text
    assert "受付取込用" in response.text


def _create(client: TestClient, store: str, kind: str = "prescription") -> Response:
    return cast(
        Response,
        client.post(
            f"{_API}/stores/{store}/events",
            json={
                "patient_id": _PATIENT,
                "event_type_id": kind,
                "occurred_at": _OCCURRED,
            },
        ),
    )


def _draft(client: TestClient, store: str, event: str, version: int, text: str) -> Response:
    return cast(
        Response,
        client.put(
            f"{_API}/stores/{store}/events/{event}/draft",
            json={
                "version": version,
                "entries": {"SOAP": text},
            },
        ),
    )


def _confirm(client: TestClient, store: str, event: str, version: int) -> Response:
    return cast(
        Response,
        client.post(f"{_API}/stores/{store}/events/{event}/confirm", json={"version": version}),
    )


def _read(client: TestClient, store: str, patient: str = _PATIENT) -> Response:
    return cast(
        Response,
        client.post(f"{_API}/stores/{store}/patient-history", json={"patient_id": patient}),
    )


def _settings(client: TestClient, store: str | None = None) -> Response:
    path = "corporation" if store is None else f"stores/{store}"
    return cast(Response, client.get(f"{_API}/settings/{path}"))


def _save(
    client: TestClient,
    path: str,
    version: str | None,
    checklists: dict[str, list[str]],
    policy: str | None = None,
) -> Response:
    return cast(
        Response,
        client.put(
            f"{_API}/settings/{path}",
            json={
                "version": version,
                "checklists": checklists,
                "nsips_change_policy": policy,
            },
        ),
    )


def test_patient_history_crosses_stores_but_not_corporations(care: CareScenario) -> None:
    assert (
        _grant(
            care.tenant_b, "admin-corp-b", "medication_history_write", care.foreign_store
        ).status_code
        == 200
    )
    foreign = _create(care.tenant_b, care.foreign_store)
    other_store = _create(care.writer, care.store_b)
    assert foreign.status_code == other_store.status_code == 201
    assert (
        _draft(care.writer, care.store_b, other_store.json()["id"], 1, "B店の薬歴").status_code
        == 200
    )
    assert (
        _draft(
            care.tenant_b, care.foreign_store, foreign.json()["id"], 1, "別法人の薬歴"
        ).status_code
        == 200
    )

    response = _read(care.writer, care.store_a)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "private, no-store"
    history = response.json()
    assert history["allergies"] == ["検証用A"]
    assert [(row["id"], row["draft"]) for row in history["events"]] == [
        (other_store.json()["id"], {"SOAP": "B店の薬歴"})
    ]
    assert _read(care.writer, care.store_a, "foreign-only").status_code == 404
    assert _read(care.writer, care.foreign_store).status_code == 403
    assert _read(care.admin, care.store_a).status_code == 403


@pytest.mark.parametrize("imported", [False, True], ids=["manual", "nsips"])
def test_draft_and_confirmation_require_distinct_origin_store_permissions(
    care: CareScenario, imported: bool
) -> None:
    assert (
        _save(care.admin, "corporation", None, {"prescription": ["SOAP", "残薬"]}).status_code
        == 200
    )
    pending = (
        _import_demo(care.writer, care.store_a) if imported else _create(care.writer, care.store_a)
    )
    assert pending.status_code == (200 if imported else 201)
    event = pending.json()["id"]
    assert _draft(care.writer, care.store_a, event, 1, "記載者の薬歴").status_code == 200
    assert _draft(care.writer, care.store_a, event, 1, "古い版からの編集").status_code == 409
    assert _draft(care.writer, care.store_b, event, 2, "別店舗経路からの編集").status_code == 404
    assert _confirm(care.writer, care.store_a, event, 2).status_code == 403

    manager_id, staff_id = _staff(care.admin, "manager")
    grant = care.admin.put(f"{_ACCESS}/{manager_id}/store-admins/{care.store_a}")
    assert grant.status_code == 200
    today = datetime.now(JAPAN_TIME).date()
    qualification_url = f"/api/tenant/staff/{staff_id}/qualifications"
    qualification = {
        "kind": "保険薬剤師",
        "identifier": "検証用資格番号",
        "experience_years": "1",
        "valid_from": (today - timedelta(days=2)).isoformat(),
        "valid_to": None,
    }
    saved = care.admin.post(qualification_url, json=qualification)
    assert saved.status_code == 201
    with TestClient(care.app, headers=_HEADERS) as manager:
        _login(manager, "corp-a", "manager")
        assert _read(manager, care.store_a).status_code == 403
        assert _create(manager, care.store_a).status_code == 403
        assert _draft(manager, care.store_a, event, 2, "店舗管理者だけでの編集").status_code == 403
        assert _confirm(manager, care.store_a, event, 2).status_code == 403
        assert (
            _grant(care.admin, manager_id, "medication_history_confirm", care.store_b).status_code
            == 200
        )
        assert (
            _grant(care.admin, manager_id, "medication_history_confirm", care.store_a).status_code
            == 200
        )

        # 資格が期限切れになると確定実行は 403 で拒否される。
        expired = care.admin.put(
            f"{qualification_url}/{saved.json()['id']}",
            json={**qualification, "valid_to": today.isoformat()},
        )
        assert expired.status_code == 200
        assert _confirm(manager, care.store_a, event, 2).status_code == 403
        record = _read(care.writer, care.store_a).json()["events"][0]
        assert record["version"] == 2
        assert record["confirmed_at"] is None
        assert record["draft"] == {"SOAP": "記載者の薬歴"}

        corrected = care.admin.put(
            f"{qualification_url}/{saved.json()['id']}", json={**qualification, "valid_to": None}
        )
        assert corrected.status_code == 200
        assert _confirm(manager, care.store_b, event, 2).status_code == 404
        denied = _confirm(manager, care.store_a, event, 2)
        assert denied.status_code == 409
        assert denied.json()["code"] == "CARE_CHECK_ITEMS_MISSING"
        assert _read(care.writer, care.store_a).json()["events"][0]["confirmed_at"] is None
        accepted = manager.post(
            f"{_API}/stores/{care.store_a}/events/{event}/confirm",
            json={"version": 2, "acknowledge_missing": True},
        )
        assert accepted.status_code == 200
        if imported:
            confirmed = _read(care.writer, care.store_a).json()["events"][0]
            retry = _import_demo(care.writer, care.store_a)
            assert retry.status_code == 200 and retry.json() == accepted.json()
            assert _read(care.writer, care.store_a).json()["events"] == [confirmed]

    record = _read(care.writer, care.store_a).json()["events"][0]
    assert record["author_id"] == care.writer_id
    assert record["confirmed_by"] == manager_id
    assert record["confirmed_at"] is not None
    assert _draft(care.writer, care.store_a, event, 3, "確定後の上書き").status_code == 409


def test_event_keeps_resolved_checklist_and_nsips_policy_at_creation(care: CareScenario) -> None:
    defaults = _save(
        care.admin,
        "corporation",
        None,
        {
            "prescription": ["SOAP"],
            "phone": ["家族からの相談"],
        },
        "keep_completed",
    )
    override = _save(care.admin, f"stores/{care.store_a}", None, {"prescription": []}, "reopen")
    assert defaults.status_code == override.status_code == 200
    corporation_version = defaults.json()["local"]["version"]
    store_version = override.json()["local"]["version"]
    assert override.json()["inherited"] == defaults.json()["local"]
    assert _save(care.admin, "corporation", None, {}).status_code == 409

    old_a = _create(care.writer, care.store_a).json()["id"]
    phone = _create(care.writer, care.store_a, "phone").json()["id"]
    old_b = _create(care.writer, care.store_b).json()["id"]
    changed = _save(care.admin, "corporation", corporation_version, {"prescription": ["残薬"]})
    assert changed.status_code == 200
    assert _save(care.admin, f"stores/{care.store_a}", store_version, {}).status_code == 200
    new_a = _create(care.writer, care.store_a).json()["id"]

    events = {
        row["id"]: row["settings"] for row in _read(care.writer, care.store_a).json()["events"]
    }
    assert events[old_a] == {
        "corporation_version": corporation_version,
        "store_version": store_version,
        "checklist": [],
        "nsips_change_policy": "reopen",
    }
    assert events[phone]["checklist"] == ["家族からの相談"]
    assert events[old_b] == {
        "corporation_version": corporation_version,
        "store_version": None,
        "checklist": ["SOAP"],
        "nsips_change_policy": "keep_completed",
    }
    assert events[new_a]["checklist"] == ["残薬"]
    assert events[new_a]["nsips_change_policy"] == "reopen"


def test_delegated_store_settings_and_personal_settings(care: CareScenario) -> None:
    grant_path = f"{_ACCESS}/{care.writer_id}/store-admins/{care.store_a}"
    assert care.admin.put(grant_path).status_code == 200
    destination = f"stores/{care.store_a}"
    denied = _save(care.writer, destination, None, {"prescription": ["未付与"]})
    assert denied.status_code == 403
    assert _settings(care.admin, care.store_a).json()["local"]["version"] is None
    assert (
        _grant(care.admin, care.writer_id, "store_settings_manage", care.store_a).status_code == 200
    )
    original = _save(care.writer, destination, None, {"prescription": ["店舗で設定"]})
    assert original.status_code == 200
    version = original.json()["local"]["version"]

    assert _save(care.writer, f"stores/{care.store_b}", None, {}).status_code == 403
    assert _save(care.writer, f"stores/{care.foreign_store}", None, {}).status_code == 403
    assert _save(care.writer, "corporation", None, {}).status_code == 403
    assert (
        _grant(care.writer, care.writer_id, "store_settings_manage", care.store_a).status_code
        == 403
    )
    event_types = f"{_API}/settings/event-types"
    assert care.writer.post(event_types, json={"name": "訪問後相談"}).status_code == 403
    created = care.admin.post(event_types, json={"name": "訪問後相談"})
    assert created.status_code == 201
    kind = created.json()["id"]
    existing = _create(care.writer, care.store_a, kind)
    assert existing.status_code == 201
    assert care.writer.post(f"{event_types}/{kind}/stop").status_code == 403
    assert care.admin.post(f"{event_types}/{kind}/stop").status_code == 204
    assert _create(care.writer, care.store_a, kind).status_code == 422
    assert _read(care.writer, care.store_a).json()["events"][0]["event_type_name"] == "訪問後相談"
    foreign_settings = _settings(care.tenant_b)
    assert kind not in {item["id"] for item in foreign_settings.json()["event_types"]}

    assert (
        _grant(
            care.admin, care.writer_id, "store_settings_manage", care.store_a, "revoke"
        ).status_code
        == 200
    )
    assert _save(care.writer, destination, version, {}).status_code == 403
    assert _settings(care.admin, care.store_a).json()["local"] == original.json()["local"]

    personal = f"{_API}/settings/personal"
    assert care.writer.put(personal, json={"history_order": "oldest_first"}).status_code == 403
    assert _grant(care.admin, care.writer_id, "personal_settings_manage", None).status_code == 200
    assert _grant(care.admin, "admin-corp-a", "personal_settings_manage", None).status_code == 200
    assert (
        care.writer.put(
            personal,
            json={
                "history_order": "oldest_first",
                "user_id": "admin-corp-a",
            },
        ).status_code
        == 422
    )
    assert care.writer.put(personal, json={"history_order": "oldest_first"}).status_code == 200
    assert care.writer.get(personal).json() == {
        "history_order": "oldest_first",
        "footer_display": None,
    }
    assert care.admin.get(personal).json() == {
        "history_order": "newest_first",
        "footer_display": None,
    }


@pytest.mark.parametrize("state", ["closed", "suspended"])
def test_closed_or_suspended_records_are_filtered_independently_of_profile(
    care: CareScenario, state: Literal["closed", "suspended"]
) -> None:
    response = _create(care.writer, care.store_b)
    assert response.status_code == 201
    event = response.json()["id"]
    assert _draft(care.writer, care.store_b, event, 1, "他店閲覧を停止する内容").status_code == 200
    assert _read(care.writer, care.store_a).json()["events"][0]["id"] == event
    assert (
        _grant(care.admin, care.writer_id, "medication_history_read", care.store_b).status_code
        == 200
    )
    assert _read(care.writer, care.store_b).status_code == 200
    today = datetime.now(JAPAN_TIME).date()
    care.app.state.store_commands.change_business_status(
        care.store_b, ChangeStoreBusinessStatusInput(state, effective_date=today)
    )

    hidden = _read(care.writer, care.store_a)

    assert hidden.json()["events"] == []
    assert hidden.json()["adverse_reactions"] == ["検証用副作用A"]
    assert _read(care.writer, care.store_b).status_code == 403
    assert _draft(care.writer, care.store_b, event, 2, "状態変更後の編集").status_code == 403
    with TestClient(care.app, headers=_HEADERS) as vendor:
        assert _login_vendor(vendor) == 200
        option = f"/api/stores/{care.store_b}/closed-view-option"
        assert vendor.put(option, json={"enabled": True}).status_code == 200
        visible = _read(care.writer, care.store_a)
        assert visible.json()["events"][0]["id"] == event
        assert _read(care.writer, care.store_b).json()["events"][0]["id"] == event
        assert _import_demo(care.writer, care.store_b).status_code == 403
        assert _save(care.admin, f"stores/{care.store_b}", None, {}).status_code == 403
        assert vendor.put(option, json={"enabled": False}).status_code == 200
    assert _read(care.writer, care.store_a).json()["events"] == []
    assert _read(care.writer, care.store_b).status_code == 403
