"""#474 薬歴拡張仕様（追記・訂正、NSIPS 再完了、関連、引継ぎ）の公開 API 統合テスト。"""

from collections.abc import Iterator
from contextlib import ExitStack
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

import pytest
import sqlalchemy as sa
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.application.store.contracts import ChangeStoreBusinessStatusInput, RegisterStoreInput
from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import (
    care_patient_profiles_table,
    create_app_engine,
    tenant_audit_logs_table,
)
from app.main import create_app
from tests.integration.test_medication_history_api import (
    _HEADERS,
    _OCCURRED,
    _PATIENT,
    _grant,
    _login,
    _staff,
)
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_API = "/api/tenant/medication-history"
_ACCESS = "/api/tenant/access/accounts"
_PASSWORD = "TenantExample123!"


@dataclass(frozen=True)
class ExtensionScenario:
    """拡張仕様の検証に使う法人・店舗・記録者の組。"""

    app: FastAPI
    admin: TestClient
    writer: TestClient
    tenant_b: TestClient
    store_a: str
    store_b: str
    foreign_store: str
    writer_id: str
    writer_staff_id: str


def _store(app: FastAPI, name: str, tenant: str) -> str:
    """検証用の店舗を登録して ID を返す。"""
    result = app.state.store_commands.register_store(
        RegisterStoreInput(
            name, tenant, business_status="open", effective_from=datetime.now(JAPAN_TIME).date()
        )
    )
    return str(result.id)


@pytest.fixture
def scenario(store_access_db: Path) -> Iterator[ExtensionScenario]:
    """追記・訂正の本人確定ができる記録者（保険薬剤師・確定権限付き）を用意する。"""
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
                        "tenant_id": "corp-b",
                        "patient_id": _PATIENT,
                        "allergies": ["検証用B"],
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
        writer_id, writer_staff_id = _staff(admin, "ext-writer")
        today = datetime.now(JAPAN_TIME).date()
        saved = admin.post(
            f"/api/tenant/staff/{writer_staff_id}/qualifications",
            json={
                "kind": "保険薬剤師",
                "identifier": "検証用資格番号",
                "experience_years": "1",
                "valid_from": today.isoformat(),
                "valid_to": None,
            },
        )
        assert saved.status_code == 201, saved.text
        for store in (store_a, store_b):
            assert _grant(admin, writer_id, "medication_history_write", store).status_code == 200
            assert _grant(admin, writer_id, "medication_history_read", store).status_code == 200
            assert _grant(admin, writer_id, "medication_history_confirm", store).status_code == 200
        _login(writer, "corp-a", "ext-writer")
        yield ExtensionScenario(
            app,
            admin,
            writer,
            tenant_b,
            store_a,
            store_b,
            foreign_store,
            writer_id,
            writer_staff_id,
        )


def _create(client: TestClient, store: str) -> str:
    """イベントを作成して ID を返す。"""
    response = client.post(
        f"{_API}/stores/{store}/events",
        json={"patient_id": _PATIENT, "event_type_id": "prescription", "occurred_at": _OCCURRED},
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def _draft(client: TestClient, store: str, event: str, version: int, text: str):
    """下書きを記録する。"""
    return client.put(
        f"{_API}/stores/{store}/events/{event}/draft",
        json={"version": version, "entries": {"SOAP": text}},
    )


def _confirm(client: TestClient, store: str, event: str, version: int):
    """イベントを確定する。"""
    return client.post(f"{_API}/stores/{store}/events/{event}/confirm", json={"version": version})


def _confirmed_event(client: TestClient, store: str, text: str = "腹痛あり") -> tuple[str, int]:
    """下書き・確定まで進めたイベントを用意し、確定後の版を返す。"""
    event = _create(client, store)
    assert _draft(client, store, event, 1, text).status_code == 200
    assert _confirm(client, store, event, 2).status_code == 200
    return event, 3


def _revision(
    client: TestClient, store: str, event: str, version: int, text: str = "腹痛と吐き気あり"
):
    """確定済み薬歴への訂正履歴を作成する。"""
    return client.post(
        f"{_API}/stores/{store}/events/{event}/revisions",
        json={
            "kind": "correction",
            "entries": {"SOAP": text},
            "reason": "聞き取り内容の誤りを訂正する",
            "base_version": version,
        },
    )


def _nsips_change(client: TestClient, store: str, event: str, receipt: int, base: int):
    """NSIPS 再受信を反映する。"""
    return client.post(
        f"{_API}/stores/{store}/events/{event}/nsips-change",
        json={"receipt_version": receipt, "base_version": base},
    )


def _nsips_recomplete(client: TestClient, store: str, event: str, receipt: int, base: int):
    """差分確認のみで再完了する。"""
    return client.post(
        f"{_API}/stores/{store}/events/{event}/nsips-recomplete",
        json={"receipt_version": receipt, "base_version": base},
    )


def _link(client: TestClient, store: str, source: str, target: str, relation: str = "related"):
    """イベント間に関連を登録する。"""
    return client.post(
        f"{_API}/stores/{store}/event-links",
        json={"source_event_id": source, "target_event_id": target, "relation_type": relation},
    )


def _handover(client: TestClient, receiving_store: str, source: str):
    """フォローアップを引継ぎ先店舗へ引き継ぐ。"""
    return client.post(
        f"{_API}/stores/{receiving_store}/follow-up-handovers",
        json={
            "source_event_id": source,
            "event_type_id": "follow_up",
            "occurred_at": _OCCURRED,
        },
    )


def _audit_counts(database: str, tenant: str) -> dict[tuple[str, str], int]:
    """監査ログの件数を（資源種別・操作種別）ごとに集計する。"""
    engine = create_app_engine(database)
    try:
        with engine.begin() as connection:
            rows = connection.execute(
                sa.select(
                    tenant_audit_logs_table.c.resource_type,
                    tenant_audit_logs_table.c.operation_type,
                    sa.func.count(),
                )
                .where(tenant_audit_logs_table.c.tenant_id == tenant)
                .group_by(
                    tenant_audit_logs_table.c.resource_type,
                    tenant_audit_logs_table.c.operation_type,
                )
            ).all()
    finally:
        engine.dispose()
    return {(str(row[0]), str(row[1])): int(row[2]) for row in rows}


def test_ac01_revision_keeps_original_and_requires_self_confirm(
    scenario: ExtensionScenario,
) -> None:
    """AC-01: 確定後追記・訂正は原記載を残し、履歴として参照できる。"""
    event, version = _confirmed_event(scenario.writer, scenario.store_a)

    created = _revision(scenario.writer, scenario.store_a, event, version)
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["before_entries"] == {"SOAP": "腹痛あり"}
    assert body["entries"] == {"SOAP": "腹痛と吐き気あり"}
    assert body["confirmed_by"] is None
    revision_id = str(body["id"])

    confirmed = scenario.writer.post(
        f"{_API}/stores/{scenario.store_a}/events/{event}/revisions/{revision_id}/confirm"
    )
    assert confirmed.status_code == 200, confirmed.text
    assert confirmed.json()["confirmed_by"] == scenario.writer_id
    assert confirmed.json()["confirmed_at"] is not None

    listed = scenario.writer.get(f"{_API}/stores/{scenario.store_a}/events/{event}/revisions")
    assert listed.status_code == 200, listed.text
    assert [row["id"] for row in listed.json()] == [revision_id]

    history = scenario.writer.post(
        f"{_API}/stores/{scenario.store_a}/patient-history", json={"patient_id": _PATIENT}
    )
    assert history.status_code == 200
    record = next(row for row in history.json()["events"] if row["id"] == event)
    assert record["draft"] == {"SOAP": "腹痛あり"}
    assert record["version"] == version

    assert (
        _draft(scenario.writer, scenario.store_a, event, version, "確定後の上書き").status_code
        == 409
    )
    again = scenario.writer.post(
        f"{_API}/stores/{scenario.store_a}/events/{event}/revisions/{revision_id}/confirm"
    )
    assert again.status_code == 409


def test_ac02_nsips_links_handover_and_permission_boundaries(scenario: ExtensionScenario) -> None:
    """AC-02: NSIPS 差分確認再完了・関連・引継ぎは権限境界と閉店除外に従う。"""
    first, first_version = _confirmed_event(scenario.writer, scenario.store_a, "初回相談あり")
    second, _ = _confirmed_event(scenario.writer, scenario.store_a, "継続相談あり")

    changed = _nsips_change(scenario.writer, scenario.store_a, first, 1, first_version)
    assert changed.status_code == 200, changed.text
    assert changed.json()["reopen_pending"] is True
    assert changed.json()["version"] == first_version + 1

    reopened_version = int(changed.json()["version"])
    done = _nsips_recomplete(scenario.writer, scenario.store_a, first, 1, reopened_version)
    assert done.status_code == 200, done.text
    assert done.json()["reopen_pending"] is False

    history = scenario.writer.post(
        f"{_API}/stores/{scenario.store_a}/patient-history", json={"patient_id": _PATIENT}
    )
    record = next(row for row in history.json()["events"] if row["id"] == first)
    assert record["nsips_receipt_version"] == 1
    assert record["reopen_pending"] is False

    stale = _nsips_recomplete(scenario.writer, scenario.store_a, first, 1, reopened_version)
    assert stale.status_code == 409

    registered = _link(scenario.writer, scenario.store_a, first, second)
    assert registered.status_code == 201, registered.text
    links = scenario.writer.get(f"{_API}/stores/{scenario.store_a}/events/{first}/event-links")
    assert links.status_code == 200
    assert {row["source_event_id"] for row in links.json()} == {first}
    assert _link(scenario.writer, scenario.store_a, first, second).status_code == 409
    assert _link(scenario.writer, scenario.store_a, first, first).status_code == 422

    handed = _handover(scenario.writer, scenario.store_b, first)
    assert handed.status_code == 201, handed.text
    handover = handed.json()
    assert handover["source_event_id"] == first
    assert handover["source_store_id"] == scenario.store_a
    assert handover["receiving_store_id"] == scenario.store_b
    assert handover["receiving_event_id"] != first

    assert (
        _grant(
            scenario.tenant_b, "admin-corp-b", "medication_history_write", scenario.foreign_store
        ).status_code
        == 200
    )
    assert _link(scenario.tenant_b, scenario.foreign_store, first, second).status_code in (403, 404)
    assert _handover(scenario.tenant_b, scenario.foreign_store, first).status_code in (403, 404)

    today = datetime.now(JAPAN_TIME).date()
    scenario.app.state.store_commands.change_business_status(
        scenario.store_b, ChangeStoreBusinessStatusInput("closed", effective_date=today)
    )
    hidden = scenario.writer.post(
        f"{_API}/stores/{scenario.store_a}/patient-history", json={"patient_id": _PATIENT}
    )
    assert hidden.status_code == 200
    assert scenario.store_b not in {
        row["store_id"] for row in hidden.json()["events"] if "store_id" in row
    } or all(row["id"] != handover["receiving_event_id"] for row in hidden.json()["events"])
    assert hidden.json()["adverse_reactions"] == ["検証用副作用A"]
    assert _handover(scenario.writer, scenario.store_b, second).status_code == 403


@pytest.mark.parametrize("state", ["closed", "suspended"])
def test_ac02_closed_store_records_stay_hidden(
    scenario: ExtensionScenario, state: Literal["closed", "suspended"]
) -> None:
    """AC-02: 閉店・休止店舗の薬歴は他店舗の画面から参照できない。"""
    event, _ = _confirmed_event(scenario.writer, scenario.store_b, "他店閲覧を停止する内容")
    visible = scenario.writer.post(
        f"{_API}/stores/{scenario.store_a}/patient-history", json={"patient_id": _PATIENT}
    )
    assert {row["id"] for row in visible.json()["events"]} >= {event}

    today = datetime.now(JAPAN_TIME).date()
    scenario.app.state.store_commands.change_business_status(
        scenario.store_b, ChangeStoreBusinessStatusInput(state, effective_date=today)
    )
    hidden = scenario.writer.post(
        f"{_API}/stores/{scenario.store_a}/patient-history", json={"patient_id": _PATIENT}
    )
    assert all(row["id"] != event for row in hidden.json()["events"])
    assert _link(scenario.writer, scenario.store_b, event, event).status_code in (403, 404, 422)


def test_ac03_extension_operations_are_audited(scenario: ExtensionScenario) -> None:
    """AC-03: 閲覧・確定・追記訂正・関連・引継ぎは監査ログに残る。"""
    database = str(scenario.app.state.settings.database_path)
    before = _audit_counts(database, "corp-a")

    event, version = _confirmed_event(scenario.writer, scenario.store_a)
    assert (
        scenario.writer.post(
            f"{_API}/stores/{scenario.store_a}/patient-history", json={"patient_id": _PATIENT}
        ).status_code
        == 200
    )
    created = _revision(scenario.writer, scenario.store_a, event, version)
    revision_id = str(created.json()["id"])
    assert (
        scenario.writer.post(
            f"{_API}/stores/{scenario.store_a}/events/{event}/revisions/{revision_id}/confirm"
        ).status_code
        == 200
    )
    other, _ = _confirmed_event(scenario.writer, scenario.store_a, "関連づける相談あり")
    assert _link(scenario.writer, scenario.store_a, event, other).status_code == 201
    assert _handover(scenario.writer, scenario.store_b, event).status_code == 201

    after = _audit_counts(database, "corp-a")

    def gained(resource: str, operation: str) -> int:
        return after.get((resource, operation), 0) - before.get((resource, operation), 0)

    assert gained("patient_history", "read") >= 1
    assert gained("care_event", "create") >= 2
    assert gained("care_event", "confirm") >= 2
    assert gained("care_event_draft", "update") >= 2
    assert gained("medication_revision", "create") >= 1
    assert gained("medication_revision", "confirm") >= 1
    assert gained("care_event_link", "create") >= 1
    assert gained("follow_up_handover", "create") >= 1
