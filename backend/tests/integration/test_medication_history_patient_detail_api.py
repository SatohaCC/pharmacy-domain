"""#823 患者詳細・プロフィール更新・公開参照キー受付登録の HTTP API 統合テスト。"""

from collections.abc import Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import cast

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Connection, select

from app.application.store.contracts import ChangeStoreBusinessStatusInput, RegisterStoreInput
from app.infrastructure.clock import SystemClock
from app.infrastructure.config import Settings
from app.infrastructure.persistence.database import (
    care_events_table,
    care_patient_profiles_table,
    create_app_engine,
    staff_qualification_revisions_table,
    staff_table,
    tenant_audit_logs_table,
)
from app.main import create_app
from tests.integration.test_medication_history_api import _HEADERS, _grant, _login, _staff
from tests.integration.test_tenant_store_access_api import _login_vendor
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_API = "/api/tenant/medication-history"
_ACCESS = "/api/tenant/access/accounts"
_FIXED_NOW = datetime(2027, 1, 15, 3, 0, 0, tzinfo=UTC)  # JST 2027-01-15 12:00:00


@dataclass(frozen=True)
class PatientDetailScenario:
    app: FastAPI
    db_path: str
    admin: TestClient
    store_admin: TestClient
    pharmacist: TestClient
    expired_pharmacist: TestClient
    read_only_staff: TestClient
    tenant_b: TestClient
    store_a: str
    store_b: str
    suspended_store: str
    ungranted_store: str
    foreign_store: str
    pharmacist_id: str


def _register_store(app: FastAPI, name: str, tenant: str) -> str:
    result = app.state.store_commands.register_store(
        RegisterStoreInput(name, tenant, business_status="open", effective_from=date(2025, 1, 1))
    )
    return str(result.id)


@contextmanager
def _database(db_path: str) -> Iterator[Connection]:
    engine = create_app_engine(db_path)
    try:
        with engine.begin() as connection:
            yield connection
    finally:
        engine.dispose()


def _canonical_utc(iso_text: str) -> str:
    return datetime.fromisoformat(iso_text).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _insert_detail_profile(
    db_path: str,
    *,
    tenant_id: str,
    patient_id: str,
    public_ref: str,
    full_name: str,
    full_name_kana: str,
    birth_date: str | None = "1990-01-15",
    sex: str = "male",
    height_cm: str | None = None,
    weight_kg: str | None = None,
    address: str = "",
    phone: str = "",
    allergies: list[str] | None = None,
    adverse_reactions: list[str] | None = None,
    has_ongoing_precaution: bool = False,
    version: int = 1,
) -> None:
    """患者詳細テスト用の患者プロフィール行を直接投入する。"""
    with _database(db_path) as connection:
        connection.execute(
            care_patient_profiles_table.insert().values(
                tenant_id=tenant_id,
                patient_id=patient_id,
                public_ref=public_ref,
                full_name=full_name,
                full_name_kana=full_name_kana,
                birth_date=birth_date,
                sex=sex,
                height_cm=height_cm,
                weight_kg=weight_kg,
                address=address,
                phone=phone,
                allergies=allergies if allergies is not None else [],
                adverse_reactions=adverse_reactions if adverse_reactions is not None else [],
                has_ongoing_precaution=has_ongoing_precaution,
                version=version,
                updated_at=_FIXED_NOW.isoformat(),
            )
        )


def _insert_detail_event(
    db_path: str,
    *,
    event_id: str,
    public_ref: str,
    tenant_id: str,
    patient_id: str,
    store_id: str,
    created_by: str,
    occurred_at: str,
    created_at: str = "2027-01-14T00:00:00+00:00",
    event_type_id: str = "prescription",
    event_type_name: str = "処方箋受付",
    scheduled_at: str | None = None,
    is_scheduled_only: bool = False,
    draft_entries: dict[str, str] | None = None,
    confirmed_at: str | None = None,
    confirmed_by: str | None = None,
) -> None:
    """患者詳細テスト用の受付イベント行を直接投入する。"""
    reference_iso = scheduled_at if is_scheduled_only and scheduled_at is not None else occurred_at
    with _database(db_path) as connection:
        connection.execute(
            care_events_table.insert().values(
                id=event_id,
                public_ref=public_ref,
                tenant_id=tenant_id,
                patient_id=patient_id,
                store_id=store_id,
                event_type_id=event_type_id,
                event_type_name=event_type_name,
                occurred_at=occurred_at,
                created_at=created_at,
                created_by=created_by,
                checklist=[],
                nsips_change_policy="reopen",
                version=3 if confirmed_at else (2 if draft_entries else 1),
                draft_entries=draft_entries,
                author_id=created_by if draft_entries is not None else None,
                confirmed_by=confirmed_by,
                confirmed_at=confirmed_at,
                scheduled_at=scheduled_at,
                is_scheduled_only=is_scheduled_only,
                reference_at_utc=_canonical_utc(reference_iso),
                created_at_utc=_canonical_utc(created_at),
            )
        )


@pytest.fixture
def detail_scenario(
    store_access_db: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[PatientDetailScenario]:
    """患者詳細 API 検証用の法人・店舗・権限・資格フィクスチャを構成する。"""
    # 操作時計を保持し、資格改訂の記録時刻以降へ進められるようにする。
    clock_now = {"value": _FIXED_NOW}
    monkeypatch.setattr(SystemClock, "now", lambda _clock: clock_now["value"])
    db_path = str(store_access_db)
    app = create_app(Settings(database_path=db_path))
    with ExitStack() as stack:
        admin, store_admin, pharmacist, expired_pharmacist, read_only_staff, tenant_b, vendor = (
            stack.enter_context(TestClient(app, headers=_HEADERS)) for _ in range(7)
        )
        _login(admin, "corp-a")
        _login(tenant_b, "corp-b")
        assert _login_vendor(vendor) == 200

        store_a = _register_store(app, "さくら本店", "corp-a")
        store_b = _register_store(app, "さくら支店", "corp-a")
        suspended_store = _register_store(app, "休止閲覧店", "corp-a")
        ungranted_store = _register_store(app, "未付与店舗", "corp-a")
        foreign_store = _register_store(app, "他法人店舗", "corp-b")

        pharmacist_id, pharmacist_staff_id = _staff(admin, "detail-pharmacist")
        expired_id, expired_staff_id = _staff(admin, "detail-expired-pharm")
        read_only_id, _ = _staff(admin, "detail-read-only")
        store_admin_id, _ = _staff(admin, "detail-store-admin")

        valid_qual = admin.post(
            f"/api/tenant/staff/{pharmacist_staff_id}/qualifications",
            json={
                "kind": "保険薬剤師",
                "identifier": "Q-D01",
                "experience_years": "5",
                "valid_from": "2020-01-01",
                "valid_to": None,
            },
        )
        assert valid_qual.status_code == 201, valid_qual.text

        expired_qual_payload = {
            "kind": "保険薬剤師",
            "identifier": "Q-D02",
            "experience_years": "3",
            "valid_from": "2020-01-01",
            "valid_to": None,
        }
        expired_qual = admin.post(
            f"/api/tenant/staff/{expired_staff_id}/qualifications",
            json=expired_qual_payload,
        )
        assert expired_qual.status_code == 201, expired_qual.text

        for op in (
            "medication_history_read",
            "medication_history_write",
            "medication_history_confirm",
        ):
            assert _grant(admin, pharmacist_id, op, store_a).status_code == 200
            assert _grant(admin, pharmacist_id, op, suspended_store).status_code == 200
            assert _grant(admin, expired_id, op, store_a).status_code == 200
        # 確定権限付与後に保険薬剤師資格を基準日（2027-01-15、半開区間）で失効させる。
        expired_update = admin.put(
            f"/api/tenant/staff/{expired_staff_id}/qualifications/{expired_qual.json()['id']}",
            json={**expired_qual_payload, "valid_to": "2027-01-15"},
        )
        assert expired_update.status_code == 200, expired_update.text
        # 改訂の記録時刻は厳密順序付けで操作時計より 1µs 後になるため進める。
        clock_now["value"] = _FIXED_NOW + timedelta(microseconds=1)
        assert _grant(admin, pharmacist_id, "medication_history_read", store_b).status_code == 200
        assert _grant(admin, read_only_id, "medication_history_read", store_a).status_code == 200
        assert admin.put(f"{_ACCESS}/{store_admin_id}/store-admins/{store_a}").status_code == 200

        # 休止店舗を閲覧専用（closed-view-option 有効）にする。
        app.state.store_commands.change_business_status(
            suspended_store,
            ChangeStoreBusinessStatusInput("suspended", effective_date=date(2027, 1, 15)),
        )
        assert (
            vendor.put(
                f"/api/stores/{suspended_store}/closed-view-option",
                json={"enabled": True},
            ).status_code
            == 200
        )

        _login(pharmacist, "corp-a", "detail-pharmacist")
        _login(expired_pharmacist, "corp-a", "detail-expired-pharm")
        _login(read_only_staff, "corp-a", "detail-read-only")
        _login(store_admin, "corp-a", "detail-store-admin")

        yield PatientDetailScenario(
            app=app,
            db_path=db_path,
            admin=admin,
            store_admin=store_admin,
            pharmacist=pharmacist,
            expired_pharmacist=expired_pharmacist,
            read_only_staff=read_only_staff,
            tenant_b=tenant_b,
            store_a=store_a,
            store_b=store_b,
            suspended_store=suspended_store,
            ungranted_store=ungranted_store,
            foreign_store=foreign_store,
            pharmacist_id=pharmacist_id,
        )


def _get_detail(
    client: TestClient,
    store_id: str,
    patient_ref: str,
    *,
    reception_ref: str | None = None,
    page: int | None = None,
    page_size: int | None = None,
) -> Response:
    params: dict[str, object] = {}
    if reception_ref is not None:
        params["reception_ref"] = reception_ref
    if page is not None:
        params["page"] = page
    if page_size is not None:
        params["page_size"] = page_size
    return cast(
        Response,
        client.get(f"{_API}/stores/{store_id}/patients/{patient_ref}", params=params),
    )


def _put_profile(
    client: TestClient, store_id: str, patient_ref: str, payload: dict[str, object]
) -> Response:
    return cast(
        Response,
        client.put(f"{_API}/stores/{store_id}/patients/{patient_ref}/profile", json=payload),
    )


def _post_patient_event(
    client: TestClient, store_id: str, patient_ref: str, payload: dict[str, object]
) -> Response:
    return cast(
        Response,
        client.post(f"{_API}/stores/{store_id}/patients/{patient_ref}/events", json=payload),
    )


def test_patient_detail_profile_fetch_update_snapshot_immutability_and_no_secret_exposure(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-02 / INV-E6 / INV-D1: 4項目更新、スナップショット不変、禁止識別子非露出を検証する。"""
    s = detail_scenario
    internal_patient_id = "internal-secret-patient-01"
    patient_ref = "pat_0123456789ab"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=internal_patient_id,
        public_ref=patient_ref,
        full_name="山田 太郎",
        full_name_kana="ヤマダ タロウ",
        birth_date="1990-01-15",
        sex="male",
        height_cm="170.5",
        weight_kg="65.2",
        address="東京都千代田区1-1-1",
        phone="03-1111-2222",
        allergies=["ペニシリン"],
        adverse_reactions=["発疹"],
        has_ongoing_precaution=False,
        version=1,
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-confirmed-1",
        public_ref="cev_000000000001",
        tenant_id="corp-a",
        patient_id=internal_patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
    )

    draft_res = s.pharmacist.put(
        f"{_API}/stores/{s.store_a}/events/ev-confirmed-1/draft",
        json={"version": 1, "entries": {"SOAP": "初回指導の記載"}},
    )
    assert draft_res.status_code == 200, draft_res.text
    confirm_res = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/events/ev-confirmed-1/confirm",
        json={"version": draft_res.json()["version"]},
    )
    assert confirm_res.status_code == 200, confirm_res.text

    fetched = _get_detail(s.pharmacist, s.store_a, patient_ref)
    assert fetched.status_code == 200, fetched.text
    assert fetched.headers["cache-control"] == "private, no-store"
    body = fetched.json()
    profile = body["profile"]
    assert profile["public_ref"] == patient_ref
    assert profile["full_name"] == "山田 太郎"
    assert profile["full_name_kana"] == "ヤマダ タロウ"
    assert profile["birth_date"] == "1990-01-15"
    assert profile["age"] == 37
    assert profile["sex"] == "male"
    assert profile["last_visit_date"] == "2027-01-15"
    assert profile["height_cm"] == "170.5"
    assert profile["weight_kg"] == "65.2"
    assert profile["address"] == "東京都千代田区1-1-1"
    assert profile["phone"] == "03-1111-2222"
    assert profile["allergies"] == ["ペニシリン"]
    assert profile["adverse_reactions"] == ["発疹"]
    assert profile["concomitant_medications"] == []
    assert profile["has_ongoing_precaution"] is False
    assert profile["version"] == 1
    assert internal_patient_id not in fetched.text
    for forbidden_key in (
        "patient_id",
        "clinical_profile_number",
        "insurance_number",
        "external_patient_number",
        "receipt_number",
    ):
        assert forbidden_key not in profile

    updated = _put_profile(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "version": 1,
            "height_cm": "171.0",
            "weight_kg": "64.8",
            "address": "東京都港区2-2-2",
            "phone": "03-9999-8888",
            "allergies": ["ペニシリン", "花粉"],
            "adverse_reactions": ["眠気"],
            "concomitant_medications": [{"brand_name": "併用薬A"}],
            "has_ongoing_precaution": True,
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.headers["cache-control"] == "private, no-store"
    updated_body = updated.json()
    assert updated_body["version"] == 2
    assert updated_body["height_cm"] == "171.0"
    assert updated_body["weight_kg"] == "64.8"
    assert updated_body["address"] == "東京都港区2-2-2"
    assert updated_body["phone"] == "03-9999-8888"
    assert updated_body["allergies"] == ["ペニシリン", "花粉"]
    assert updated_body["adverse_reactions"] == ["眠気"]
    assert updated_body["has_ongoing_precaution"] is True
    assert internal_patient_id not in updated.text

    # 過去確定済み薬歴のスナップショットはプロフィール更新の影響を受けない。
    refetched = _get_detail(s.pharmacist, s.store_a, patient_ref)
    assert refetched.status_code == 200, refetched.text
    snapshot = refetched.json()["selected_event"]["clinical_profile_snapshot"]
    assert snapshot["allergies"] == ["ペニシリン"]
    assert snapshot["adverse_reactions"] == ["発疹"]
    assert snapshot["concomitant_medications"] == []
    assert snapshot["has_ongoing_precaution"] is False

    # 既存患者登録 API でも 4 項目を任意で受け付けられる（後方互換）。
    registered = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/patients",
        json={
            "full_name": "新規 任意項目",
            "full_name_kana": "シンキ ニンイコウモク",
            "birth_date": "1995-05-05",
            "sex": "female",
            "allergies": [],
            "height_cm": "160.2",
            "weight_kg": "52.4",
            "address": "大阪府大阪市1-2-3",
            "phone": "06-1234-5678",
        },
    )
    assert registered.status_code == 201, registered.text
    assert "patient_id" not in registered.json()

    # 監査ログに内部患者ID・機密プロフィール値を含めず、対象は public_ref で記録する。
    with _database(s.db_path) as connection:
        logs = tenant_audit_logs_table
        rows = connection.execute(
            select(logs).where(
                logs.c.resource_type.in_(
                    ("patient_detail", "patient_profile", "care_event_draft", "care_event")
                )
            )
        ).all()
    assert len(rows) >= 4
    assert all(row.patient_id is None for row in rows)
    detail_and_profile_rows = [
        row for row in rows if row.resource_type in ("patient_detail", "patient_profile")
    ]
    assert len(detail_and_profile_rows) >= 2
    assert {row.resource_id for row in detail_and_profile_rows} == {patient_ref}
    for secret in (
        internal_patient_id,
        "山田 太郎",
        "東京都千代田区1-1-1",
        "東京都港区2-2-2",
        "03-1111-2222",
        "03-9999-8888",
    ):
        assert secret not in str(rows)


def test_patient_detail_reception_selection_excludes_future_and_rejects_invalid_ref(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-03 / INV-E3 / INV-X1: 最新受付選択・過去連動・未来/予定除外・不正指定404を検証する。"""
    s = detail_scenario
    patient_ref = "pat_000000000002"
    other_patient_ref = "pat_000000000003"
    zero_actual_ref = "pat_000000000004"

    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-rec-main",
        public_ref=patient_ref,
        full_name="受付 検証子",
        full_name_kana="ウケツケ ケンショウコ",
    )
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-rec-other",
        public_ref=other_patient_ref,
        full_name="別患者 次郎",
        full_name_kana="ベツカンジャ ジロウ",
    )
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-rec-zero",
        public_ref=zero_actual_ref,
        full_name="実績ゼロ 花子",
        full_name_kana="ジッセキゼロ ハナコ",
    )

    _insert_detail_event(
        s.db_path,
        event_id="ev-past",
        public_ref="cev_aaaaaaaaaaa1",
        tenant_id="corp-a",
        patient_id="p-rec-main",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-10T10:00:00+09:00",
        draft_entries={"SOAP": "過去の記載"},
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-latest",
        public_ref="cev_aaaaaaaaaaa2",
        tenant_id="corp-a",
        patient_id="p-rec-main",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T11:00:00+09:00",
        draft_entries={"SOAP": "最新の記載"},
    )
    # 未来時刻のイベントは最新受付に選ばない（現在 JST 12:00）。
    _insert_detail_event(
        s.db_path,
        event_id="ev-future",
        public_ref="cev_aaaaaaaaaaa3",
        tenant_id="corp-a",
        patient_id="p-rec-main",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T13:00:00+09:00",
    )
    # 予定のみのイベントも最新受付に選ばない。
    _insert_detail_event(
        s.db_path,
        event_id="ev-scheduled",
        public_ref="cev_aaaaaaaaaaa4",
        tenant_id="corp-a",
        patient_id="p-rec-main",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        event_type_id="follow_up",
        event_type_name="フォローアップ",
        occurred_at="2027-01-15T11:30:00+09:00",
        scheduled_at="2027-01-15T11:30:00+09:00",
        is_scheduled_only=True,
    )
    # 権限外店舗のイベントも最新受付・直接指定から除外する。
    _insert_detail_event(
        s.db_path,
        event_id="ev-ungranted",
        public_ref="cev_aaaaaaaaaaa5",
        tenant_id="corp-a",
        patient_id="p-rec-main",
        store_id=s.ungranted_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T11:50:00+09:00",
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-other-patient",
        public_ref="cev_bbbbbbbbbbb1",
        tenant_id="corp-a",
        patient_id="p-rec-other",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
    )

    latest = _get_detail(s.pharmacist, s.store_a, patient_ref)
    assert latest.status_code == 200, latest.text
    latest_body = latest.json()
    assert latest_body["latest_event_ref"] == "cev_aaaaaaaaaaa2"
    assert latest_body["selected_event"]["public_ref"] == "cev_aaaaaaaaaaa2"
    assert latest_body["is_viewing_past_reception"] is False
    assert [event["public_ref"] for event in latest_body["events"]] == [
        "cev_aaaaaaaaaaa2",
        "cev_aaaaaaaaaaa1",
    ]

    past = _get_detail(s.pharmacist, s.store_a, patient_ref, reception_ref="cev_aaaaaaaaaaa1")
    assert past.status_code == 200, past.text
    past_body = past.json()
    assert past_body["latest_event_ref"] == "cev_aaaaaaaaaaa2"
    assert past_body["selected_event"]["public_ref"] == "cev_aaaaaaaaaaa1"
    assert past_body["is_viewing_past_reception"] is True

    # 実績 0 件患者は latest_event_ref / selected_event ともに None。
    zero = _get_detail(s.pharmacist, s.store_a, zero_actual_ref)
    assert zero.status_code == 200, zero.text
    zero_body = zero.json()
    assert zero_body["latest_event_ref"] is None
    assert zero_body["selected_event"] is None
    assert zero_body["is_viewing_past_reception"] is False

    # 不正・未来・予定のみ・権限外店舗・他患者の受付参照はすべて隠蔽 404。
    for invalid_ref in (
        "cev_nonexistent0",
        "cev_aaaaaaaaaaa3",
        "cev_aaaaaaaaaaa4",
        "cev_aaaaaaaaaaa5",
        "cev_bbbbbbbbbbb1",
    ):
        denied = _get_detail(s.pharmacist, s.store_a, patient_ref, reception_ref=invalid_ref)
        assert denied.status_code == 404, (invalid_ref, denied.status_code, denied.text)


def test_patient_detail_write_confirm_authorization_evidence_and_optimistic_lock(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-04 / INV-E2/E3/S1/A1: 受付作成・認可・evidence拒否・競合409を検証する。"""
    s = detail_scenario
    patient_ref = "pat_000000000005"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-auth-01",
        public_ref=patient_ref,
        full_name="認可 検証太郎",
        full_name_kana="ニンカ ケンショウタロウ",
        version=1,
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-suspended-1",
        public_ref="cev_ccccccccccc1",
        tenant_id="corp-a",
        patient_id="p-auth-01",
        store_id=s.suspended_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-14T10:00:00+09:00",
        draft_entries={"SOAP": "休止前の記載"},
    )

    valid_event_payload: dict[str, object] = {
        "event_type_id": "prescription",
        "occurred_at": "2027-01-15T11:30:00+09:00",
    }

    # 閲覧専用店舗・閲覧専用職員・法人管理者単独・店舗管理者単独は新規受付不可（403）。
    assert (
        _post_patient_event(
            s.pharmacist, s.suspended_store, patient_ref, valid_event_payload
        ).status_code
        == 403
    )
    for actor in (s.read_only_staff, s.admin, s.store_admin):
        assert (
            _post_patient_event(actor, s.store_a, patient_ref, valid_event_payload).status_code
            == 403
        )

    # 未来日時・evidence 送信・内部 patient_id 送信は 422。
    assert (
        _post_patient_event(
            s.pharmacist,
            s.store_a,
            patient_ref,
            {"event_type_id": "prescription", "occurred_at": "2027-01-15T12:00:01+09:00"},
        ).status_code
        == 422
    )
    assert (
        _post_patient_event(
            s.pharmacist,
            s.store_a,
            patient_ref,
            valid_event_payload | {"evidence": "unsupported-evidence"},
        ).status_code
        == 422
    )
    assert (
        _post_patient_event(
            s.pharmacist,
            s.store_a,
            patient_ref,
            valid_event_payload | {"patient_id": "p-auth-01"},
        ).status_code
        == 422
    )

    # 記載権限を持つ薬剤師が通常店舗で新規受付を作成できる。
    created = _post_patient_event(s.pharmacist, s.store_a, patient_ref, valid_event_payload)
    assert created.status_code == 201, created.text
    created_event = created.json()
    assert created_event["public_ref"].startswith("cev_")
    assert len(created_event["public_ref"]) == 16
    assert created_event["store_id"] == s.store_a
    assert created_event["version"] == 1
    assert "p-auth-01" not in created.text
    event_id = created_event["id"]

    # 記載・確定の認可境界（閲覧専用店舗・権限不足・保険薬剤師資格切れは 403）。
    for actor in (s.read_only_staff, s.admin, s.store_admin):
        assert (
            actor.put(
                f"{_API}/stores/{s.store_a}/events/{event_id}/draft",
                json={"version": 1, "entries": {"SOAP": "不正記載"}},
            ).status_code
            == 403
        )
    assert (
        s.pharmacist.put(
            f"{_API}/stores/{s.suspended_store}/events/ev-suspended-1/draft",
            json={"version": 2, "entries": {"SOAP": "休止店への編集"}},
        ).status_code
        == 403
    )

    drafted = s.pharmacist.put(
        f"{_API}/stores/{s.store_a}/events/{event_id}/draft",
        json={"version": 1, "entries": {"SOAP": "通常記載"}},
    )
    assert drafted.status_code == 200, drafted.text
    draft_version = drafted.json()["version"]

    # 保険薬剤師資格切れの職員は確定できない（403）。
    assert (
        s.expired_pharmacist.post(
            f"{_API}/stores/{s.store_a}/events/{event_id}/confirm",
            json={"version": draft_version},
        ).status_code
        == 403
    )
    assert (
        s.pharmacist.post(
            f"{_API}/stores/{s.suspended_store}/events/ev-suspended-1/confirm",
            json={"version": 2},
        ).status_code
        == 403
    )
    for actor in (s.read_only_staff, s.admin, s.store_admin):
        assert (
            actor.post(
                f"{_API}/stores/{s.store_a}/events/{event_id}/confirm",
                json={"version": draft_version},
            ).status_code
            == 403
        )

    confirmed = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/events/{event_id}/confirm",
        json={"version": draft_version},
    )
    assert confirmed.status_code == 200, confirmed.text

    # プロフィール更新の認可境界・evidence 拒否・楽観的排他 409。
    profile_payload: dict[str, object] = {
        "version": 1,
        "height_cm": "168.0",
        "weight_kg": "60.5",
        "address": "東京都新宿区1-1-1",
        "phone": "03-2222-3333",
        "allergies": [],
        "adverse_reactions": [],
        "concomitant_medications": [],
        "has_ongoing_precaution": False,
    }
    assert (
        _put_profile(s.pharmacist, s.suspended_store, patient_ref, profile_payload).status_code
        == 403
    )
    for actor in (s.read_only_staff, s.admin, s.store_admin):
        assert _put_profile(actor, s.store_a, patient_ref, profile_payload).status_code == 403

    for extra_field in (
        {"evidence": "forbidden"},
        {"insurance_number": "12345678"},
        {"patient_id": "p-auth-01"},
    ):
        assert (
            _put_profile(
                s.pharmacist, s.store_a, patient_ref, profile_payload | extra_field
            ).status_code
            == 422
        )

    first_update = _put_profile(s.pharmacist, s.store_a, patient_ref, profile_payload)
    assert first_update.status_code == 200, first_update.text
    assert first_update.json()["version"] == 2

    # 古い版番号での更新は 409 で拒否され、現在の値を上書きしない。
    stale_update = _put_profile(
        s.pharmacist,
        s.store_a,
        patient_ref,
        profile_payload | {"address": "上書きされてはいけない住所"},
    )
    assert stale_update.status_code == 409, stale_update.text

    current = _get_detail(s.pharmacist, s.store_a, patient_ref)
    assert current.status_code == 200
    assert current.json()["profile"]["address"] == "東京都新宿区1-1-1"
    assert current.json()["profile"]["version"] == 2


def test_patient_detail_hides_unreadable_store_only_and_foreign_tenant_with_404(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-05 / INV-A1 / INV-X1: 権限外・他法人の隠蔽404と自法人権限不足403を検証する。"""
    s = detail_scenario
    unreadable_only_ref = "pat_000000000006"
    shared_ref = "pat_000000000007"
    foreign_ref = "pat_000000000008"

    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-unreadable-only",
        public_ref=unreadable_only_ref,
        full_name="権限外 専用",
        full_name_kana="ケンゲンガイ センヨウ",
        address="秘匿住所",
    )
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-shared",
        public_ref=shared_ref,
        full_name="複数店舗 共有",
        full_name_kana="フクスウテンポ キョウユウ",
    )
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-b",
        patient_id="p-foreign",
        public_ref=foreign_ref,
        full_name="他法人 患者",
        full_name_kana="タホウジン カンジャ",
    )

    _insert_detail_event(
        s.db_path,
        event_id="ev-unreadable-only",
        public_ref="cev_ddddddddddd1",
        tenant_id="corp-a",
        patient_id="p-unreadable-only",
        store_id=s.ungranted_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T09:00:00+09:00",
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-shared-visible",
        public_ref="cev_ddddddddddd2",
        tenant_id="corp-a",
        patient_id="p-shared",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-shared-hidden",
        public_ref="cev_ddddddddddd3",
        tenant_id="corp-a",
        patient_id="p-shared",
        store_id=s.ungranted_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T11:00:00+09:00",
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-foreign",
        public_ref="cev_ddddddddddd4",
        tenant_id="corp-b",
        patient_id="p-foreign",
        store_id=s.foreign_store,
        created_by="admin-corp-b",
        occurred_at="2027-01-15T10:00:00+09:00",
    )

    # 閲覧権限なし店舗の記録のみを持つ患者は隠蔽 404（取得・更新・受付登録すべて）。
    hidden_detail = _get_detail(s.pharmacist, s.store_a, unreadable_only_ref)
    assert hidden_detail.status_code == 404
    assert "秘匿住所" not in hidden_detail.text
    assert (
        _put_profile(
            s.pharmacist,
            s.store_a,
            unreadable_only_ref,
            {
                "version": 1,
                "height_cm": None,
                "weight_kg": None,
                "address": "",
                "phone": "",
                "allergies": [],
                "adverse_reactions": [],
                "concomitant_medications": [],
                "has_ongoing_precaution": False,
            },
        ).status_code
        == 404
    )
    assert (
        _post_patient_event(
            s.pharmacist,
            s.store_a,
            unreadable_only_ref,
            {"event_type_id": "prescription", "occurred_at": "2027-01-15T10:00:00+09:00"},
        ).status_code
        == 404
    )

    # 他法人患者・他法人店舗・不存在店舗はすべて隠蔽 404。
    assert _get_detail(s.pharmacist, s.store_a, foreign_ref).status_code == 404
    assert _get_detail(s.pharmacist, s.foreign_store, shared_ref).status_code == 404
    assert _get_detail(s.pharmacist, "absent-store-id", shared_ref).status_code == 404

    # 同一法人で閲覧可能店舗と権限外店舗の両方に記録がある患者は、閲覧可能店舗の記録のみ返す。
    visible = _get_detail(s.pharmacist, s.store_a, shared_ref)
    assert visible.status_code == 200, visible.text
    assert [event["public_ref"] for event in visible.json()["events"]] == ["cev_ddddddddddd2"]
    assert visible.json()["latest_event_ref"] == "cev_ddddddddddd2"

    # 自法人の権限不足（法人管理者単独・店舗管理者単独）は 403。
    assert _get_detail(s.admin, s.store_a, shared_ref).status_code == 403
    assert _get_detail(s.store_admin, s.store_a, shared_ref).status_code == 403


def test_patient_detail_events_pagination_and_page_size_limit(
    detail_scenario: PatientDetailScenario,
) -> None:
    """INV-E5: 患者詳細のイベント一覧が page_size 上限 50 とページングを守ることを検証する。"""
    s = detail_scenario
    patient_ref = "pat_000000000009"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-paging",
        public_ref=patient_ref,
        full_name="ページング 患者",
        full_name_kana="ページング カンジャ",
    )
    for idx in range(55):
        day = 1 + (idx // 24)
        hour = idx % 24
        _insert_detail_event(
            s.db_path,
            event_id=f"ev-page-{idx:03}",
            public_ref=f"cev_eeee{idx:08x}",
            tenant_id="corp-a",
            patient_id="p-paging",
            store_id=s.store_a,
            created_by=s.pharmacist_id,
            occurred_at=f"2027-01-{day:02}T{hour:02}:00:00+09:00",
        )

    page1 = _get_detail(s.pharmacist, s.store_a, patient_ref, page=1, page_size=50)
    assert page1.status_code == 200, page1.text
    body1 = page1.json()
    assert body1["total_count"] == 55
    assert body1["page"] == 1
    assert body1["page_size"] == 50
    assert body1["has_next"] is True
    assert len(body1["events"]) == 50

    page2 = _get_detail(s.pharmacist, s.store_a, patient_ref, page=2, page_size=50)
    assert page2.status_code == 200, page2.text
    body2 = page2.json()
    assert body2["total_count"] == 55
    assert body2["page"] == 2
    assert body2["page_size"] == 50
    assert body2["has_next"] is False
    assert len(body2["events"]) == 5

    # page_size 上限 50 超過および 0 以下ページ指定は 422。
    assert (
        _get_detail(s.pharmacist, s.store_a, patient_ref, page=1, page_size=51).status_code == 422
    )
    assert (
        _get_detail(s.pharmacist, s.store_a, patient_ref, page=0, page_size=50).status_code == 422
    )


def test_insurance_pharmacist_future_revision_and_future_effective_date_not_applied(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-04: 操作時点より後に記録された改訂と将来発効の改訂は現在の資格判定に使われない。"""
    s = detail_scenario
    patient_ref = "pat_89abcdef0123"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-future-qual",
        public_ref=patient_ref,
        full_name="未来 資格",
        full_name_kana="ミライ シカク",
    )
    for event_id, public_ref_suffix in (("ev-future-qual-1", "a1"), ("ev-future-qual-2", "a2")):
        _insert_detail_event(
            s.db_path,
            event_id=event_id,
            public_ref=f"cev_0000000000{public_ref_suffix}",
            tenant_id="corp-a",
            patient_id="p-future-qual",
            store_id=s.store_a,
            created_by=s.pharmacist_id,
            occurred_at="2027-01-15T10:00:00+09:00",
            draft_entries={"SOAP": "未来改訂検証の記載"},
        )

    with _database(s.db_path) as connection:
        staff_id = connection.execute(
            select(staff_table.c.id).where(staff_table.c.user_id == s.pharmacist_id)
        ).scalar_one()
        qualification_id = connection.execute(
            select(staff_qualification_revisions_table.c.qualification_id).where(
                staff_qualification_revisions_table.c.staff_id == staff_id
            )
        ).scalar_one()
        # 操作時点より後に記録された失効改訂を投入する（現在判定には使われない）。
        connection.execute(
            staff_qualification_revisions_table.insert().values(
                qualification_id=qualification_id,
                staff_id=staff_id,
                kind="保険薬剤師",
                identifier="Q-D01",
                experience_years="5",
                valid_from="2020-01-01",
                valid_to="2027-01-15",
                recorded_at=(_FIXED_NOW + timedelta(days=1)).isoformat(timespec="microseconds"),
                recorded_by=s.pharmacist_id,
            )
        )

    # 未来の改訂は無視されるため、有効な現行資格で確定できる。
    confirmed = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/events/ev-future-qual-1/confirm",
        json={"version": 2},
    )
    assert confirmed.status_code == 200, confirmed.text

    with _database(s.db_path) as connection:
        # 操作時点までに記録された将来発効（JST 暦日）の改訂を投入する。
        connection.execute(
            staff_qualification_revisions_table.insert().values(
                qualification_id=qualification_id,
                staff_id=staff_id,
                kind="保険薬剤師",
                identifier="Q-D01",
                experience_years="5",
                valid_from="2028-01-01",
                valid_to=None,
                recorded_at=(_FIXED_NOW + timedelta(microseconds=1)).isoformat(
                    timespec="microseconds"
                ),
                recorded_by=s.pharmacist_id,
            )
        )

    # 将来発効の改訂が最新になると、現在の JST 暦日では資格期間に含まれず確定できない（403）。
    denied = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/events/ev-future-qual-2/confirm",
        json={"version": 2},
    )
    assert denied.status_code == 403, denied.text


def test_patient_detail_resolves_off_page_linked_source_without_runtime_error(
    detail_scenario: PatientDetailScenario,
) -> None:
    """表示ページ外のリンク元イベントがあっても dict 走査例外を起こさず linked_sources を返す。"""
    s = detail_scenario
    patient_ref = "pat_0000000000aa"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-offpage-link",
        public_ref=patient_ref,
        full_name="リンク 検証",
        full_name_kana="リンク ケンショウ",
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-offpage-src",
        public_ref="cev_f00000000001",
        tenant_id="corp-a",
        patient_id="p-offpage-link",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-10T10:00:00+09:00",
    )
    _insert_detail_event(
        s.db_path,
        event_id="ev-offpage-tgt",
        public_ref="cev_f00000000002",
        tenant_id="corp-a",
        patient_id="p-offpage-link",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        event_type_id="follow_up",
        event_type_name="フォローアップ",
    )
    link_res = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/event-links",
        json={
            "source_event_id": "ev-offpage-src",
            "target_event_id": "ev-offpage-tgt",
            "relation_type": "follow_up_source",
        },
    )
    assert link_res.status_code == 201, link_res.text

    # page_size=1 のため ev-offpage-src は表示ページ外。RuntimeError なく linked_sources を返す。
    res = _get_detail(s.pharmacist, s.store_a, patient_ref, page=1, page_size=1)
    assert res.status_code == 200, res.text
    body = res.json()
    assert len(body["events"]) == 1
    assert body["events"][0]["public_ref"] == "cev_f00000000002"
    assert [src["event_ref"] for src in body["events"][0]["linked_sources"]] == [
        "cev_f00000000001"
    ]
    assert [src["event_ref"] for src in body["selected_event"]["linked_sources"]] == [
        "cev_f00000000001"
    ]
