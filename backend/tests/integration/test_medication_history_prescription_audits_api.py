"""#830 患者詳細フッター「処方監査（PrescriptionAudit）」API の HTTP 統合テスト。"""

import threading
from collections.abc import Iterator, Mapping
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from typing import cast

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import delete, event, select, update

from app.application.store.contracts import ChangeStoreBusinessStatusInput
from app.domain.auth.identifiers import TenantId
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.identifiers import CarePatientId, PrescriptionAuditId
from app.domain.store.identifiers import StoreId
from app.infrastructure.clock import SystemClock
from app.infrastructure.persistence.database import (
    care_events_table,
    care_patient_external_ids_table,
    care_prescription_audits_table,
    care_prescription_inquiries_table,
    create_app_engine,
    tenant_audit_logs_table,
)
from app.infrastructure.persistence.medication_history_repository import (
    SqlAlchemyMedicationHistoryRepository,
)
from tests.integration.medication_history_access_cases import (
    ACCESS_CASES,
    CONCEALED_PATIENT_DETAIL,
    FORBIDDEN_DETAIL,
    AccessCase,
    assert_same_concealed_404,
)
from tests.integration.test_medication_history_api import _HEADERS, _grant
from tests.integration.test_medication_history_patient_detail_api import (
    _API,
    PatientDetailScenario,
    _canonical_utc,
    _database,
    _insert_detail_event,
    _insert_detail_profile,
    _register_store,
)
from tests.integration.test_medication_history_patient_detail_api import (
    detail_scenario as detail_scenario,
)
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db


@pytest.fixture(autouse=True)
def _prescription_audit_clock_advances_per_call(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> Iterator[None]:
    """登録ごとに操作時計を1µs進め、同一監査日時の並び順を決定的にする。"""
    if "detail_scenario" not in request.fixturenames:
        yield
        return
    request.getfixturevalue("detail_scenario")
    original_now = SystemClock.now
    lock = threading.Lock()
    next_now: dict[str, datetime | None] = {"value": None}

    def advancing_now(clock: SystemClock) -> datetime:
        with lock:
            base = next_now["value"]
            if base is None:
                base = original_now(clock)
            advanced = base + timedelta(microseconds=1)
            next_now["value"] = advanced
            return advanced

    monkeypatch.setattr(SystemClock, "now", advancing_now)
    yield


def _list_prescription_audits(
    client: TestClient,
    store_id: str,
    patient_ref: str,
    *,
    page: int | None = None,
    page_size: int | None = None,
) -> Response:
    params: dict[str, int] = {}
    if page is not None:
        params["page"] = page
    if page_size is not None:
        params["page_size"] = page_size
    return cast(
        Response,
        client.get(
            f"{_API}/stores/{store_id}/patients/{patient_ref}/prescription-audits",
            params=params,
        ),
    )


def _register_prescription_audit(
    client: TestClient,
    store_id: str,
    patient_ref: str,
    payload: Mapping[str, object],
) -> Response:
    return cast(
        Response,
        client.post(
            f"{_API}/stores/{store_id}/patients/{patient_ref}/prescription-audits",
            json=dict(payload),
        ),
    )


def _record_prescription_inquiry(
    client: TestClient,
    store_id: str,
    patient_ref: str,
    audit_id: str,
    payload: Mapping[str, object],
) -> Response:
    return cast(
        Response,
        client.post(
            f"{_API}/stores/{store_id}/patients/{patient_ref}/prescription-audits/{audit_id}/inquiries",
            json=dict(payload),
        ),
    )


def _insert_audit_row(
    db_path: str,
    *,
    audit_id: str,
    tenant_id: str = "corp-a",
    patient_id: str,
    event_id: str,
    store_id: str,
    audited_at: str = "2027-01-15T01:00:00+00:00",
    interaction_status: str = "no_issue",
    duplication_status: str = "no_issue",
    contraindication_status: str = "no_issue",
    confirmation_summary: str = "相互作用・重複・禁忌を確認済み",
    recorded_by: str,
    recorded_at: str | None = None,
) -> None:
    """処方監査検証用の追記行を DB へ直接投入する。"""
    resolved_recorded = recorded_at or audited_at
    with _database(db_path) as connection:
        connection.execute(
            care_prescription_audits_table.insert().values(
                id=audit_id,
                tenant_id=tenant_id,
                patient_id=patient_id,
                event_id=event_id,
                store_id=store_id,
                audited_at=audited_at,
                audited_at_utc=_canonical_utc(audited_at),
                interaction_status=interaction_status,
                duplication_status=duplication_status,
                contraindication_status=contraindication_status,
                confirmation_summary=confirmation_summary,
                recorded_by=recorded_by,
                recorded_at=resolved_recorded,
                recorded_at_utc=_canonical_utc(resolved_recorded),
            )
        )


def _insert_inquiry_row(
    db_path: str,
    *,
    inquiry_id: str,
    audit_id: str,
    tenant_id: str = "corp-a",
    patient_id: str,
    store_id: str,
    inquired_at: str = "2027-01-15T01:00:00+00:00",
    inquiry_content: str = "重複投薬について照会",
    response_content: str | None = "継続調剤可との回答",
    prescription_changed: bool = False,
    recorded_by: str,
    recorded_at: str | None = None,
) -> None:
    """疑義照会検証用の追記行を DB へ直接投入する。"""
    resolved_recorded = recorded_at or inquired_at
    with _database(db_path) as connection:
        connection.execute(
            care_prescription_inquiries_table.insert().values(
                id=inquiry_id,
                audit_id=audit_id,
                tenant_id=tenant_id,
                patient_id=patient_id,
                store_id=store_id,
                inquired_at=inquired_at,
                inquired_at_utc=_canonical_utc(inquired_at),
                inquiry_content=inquiry_content,
                response_content=response_content,
                prescription_changed=prescription_changed,
                recorded_by=recorded_by,
                recorded_at=resolved_recorded,
                recorded_at_utc=_canonical_utc(resolved_recorded),
            )
        )


def test_prescription_audits_register_with_and_without_inquiry_and_order_newest_first(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01/02/INV-E1/D1: 監査登録・疑義照会連動・新しい監査日順・物理更新禁止を検証する。"""
    s = detail_scenario
    patient_id = "p-audit-01"
    patient_ref = "pat_830000000001"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="監査 太郎",
        full_name_kana="カンサ タロウ",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-audit-old",
        public_ref="cev_830000000001",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-10T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-audit-new",
        public_ref="cev_830000000002",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-14T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-audit-store-b",
        public_ref="cev_830000000003",
        patient_id=patient_id,
        store_id=s.store_b,
        occurred_at="2027-01-12T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    assert (
        _grant(s.admin, s.pharmacist_id, "medication_history_write", s.store_b).status_code == 200
    )

    # 1. 古い受付へ単独の処方監査を登録する（201）。
    r_old = _register_prescription_audit(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "reception_ref": "cev_830000000001",
            "audited_at": "2027-01-10T10:30:00+09:00",
            "interaction_status": "no_issue",
            "duplication_status": "no_issue",
            "contraindication_status": "no_issue",
            "confirmation_summary": "併用薬との相互作用・重複・禁忌なし",
        },
    )
    assert r_old.status_code == 201, r_old.text
    old_id = r_old.json()["id"]
    assert r_old.json()["inquiries"] == []

    # 2. 別店舗（store_b）の受付へ疑義照会同時連動の処方監査を登録する（201）。
    r_mid = _register_prescription_audit(
        s.pharmacist,
        s.store_b,
        patient_ref,
        {
            "reception_ref": "cev_830000000003",
            "audited_at": "2027-01-12T11:00:00+09:00",
            "interaction_status": "needs_caution",
            "duplication_status": "concern",
            "contraindication_status": "no_issue",
            "confirmation_summary": "同効薬重複の可能性を確認し処方医へ照会",
            "inquiry": {
                "inquired_at": "2027-01-12T11:10:00+09:00",
                "inquiry_content": "降圧薬の重複処方について継続可否を確認",
                "response_content": "旧処方を中止し今回処方へ切替",
                "prescription_changed": True,
            },
        },
    )
    assert r_mid.status_code == 201, r_mid.text
    assert len(r_mid.json()["inquiries"]) == 1
    assert r_mid.json()["inquiries"][0]["prescription_changed"] is True

    # 3. 最新受付へ監査登録後、後続エンドポイントから疑義照会を連動記録する（201）。
    r_new = _register_prescription_audit(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "reception_ref": "cev_830000000002",
            "audited_at": "2027-01-14T15:00:00+09:00",
            "interaction_status": "concern",
            "duplication_status": "no_issue",
            "contraindication_status": "needs_caution",
            "confirmation_summary": "併用注意薬あり、腎機能確認の上で処方医へ確認",
        },
    )
    assert r_new.status_code == 201, r_new.text
    new_id = r_new.json()["id"]

    r_inq = _record_prescription_inquiry(
        s.pharmacist,
        s.store_a,
        patient_ref,
        new_id,
        {
            "inquired_at": "2027-01-14T15:15:00+09:00",
            "inquiry_content": "併用注意薬の用量調整要否を確認",
            "response_content": "現行用量のまま経過観察で可",
            "prescription_changed": False,
        },
    )
    assert r_inq.status_code == 201, r_inq.text
    assert r_inq.json()["audit_id"] == new_id

    # 4. 一覧取得（store_a から閲覧可能全店舗横断）で新しい監査日順に並ぶ。
    listed = _list_prescription_audits(s.pharmacist, s.store_a, patient_ref)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["patient_ref"] == patient_ref
    assert body["total_count"] == 3
    assert body["has_next"] is False
    assert [item["id"] for item in body["items"]] == [new_id, r_mid.json()["id"], old_id]
    assert [item["store_id"] for item in body["items"]] == [s.store_a, s.store_b, s.store_a]
    assert all(item["store_name"] for item in body["items"])
    assert body["items"][0]["inquiries"][0]["inquiry_content"] == "併用注意薬の用量調整要否を確認"
    assert body["items"][0]["inquiries"][0]["response_content"] == "現行用量のまま経過観察で可"
    assert body["items"][1]["inquiries"][0]["prescription_changed"] is True

    # 5. INV-E1: care_prescription_audits / care_prescription_inquiries の物理 UPDATE/DELETE 禁止。
    engine = create_app_engine(s.db_path)
    try:
        with pytest.raises(RuntimeError, match="追記専用テーブル"), engine.begin() as conn:
            conn.execute(
                update(care_prescription_audits_table)
                .where(care_prescription_audits_table.c.id == old_id)
                .values(confirmation_summary="改ざん")
            )
        with pytest.raises(RuntimeError, match="追記専用テーブル"), engine.begin() as conn:
            conn.execute(
                delete(care_prescription_audits_table).where(
                    care_prescription_audits_table.c.id == old_id
                )
            )
        with pytest.raises(RuntimeError, match="追記専用テーブル"), engine.begin() as conn:
            conn.execute(
                update(care_prescription_inquiries_table)
                .where(care_prescription_inquiries_table.c.audit_id == new_id)
                .values(inquiry_content="改ざん")
            )
        with pytest.raises(RuntimeError, match="追記専用テーブル"), engine.begin() as conn:
            conn.execute(
                delete(care_prescription_inquiries_table).where(
                    care_prescription_inquiries_table.c.audit_id == new_id
                )
            )
    finally:
        engine.dispose()


def test_prescription_audits_read_only_store_and_other_store_write_rejected_403(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / INV-A1 / INV-X1: 閲覧専用店舗および別店舗からの登録・照会連動は403で拒否する。"""
    s = detail_scenario
    patient_id = "p-audit-02"
    patient_ref = "pat_830000000002"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="閲覧専用 患者",
        full_name_kana="エツランセンヨウ カンジャ",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-ro-1",
        public_ref="cev_830000000010",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-12T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-ro-2",
        public_ref="cev_830000000011",
        patient_id=patient_id,
        store_id=s.suspended_store,
        occurred_at="2027-01-13T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_audit_row(
        s.db_path,
        audit_id="audit-ro-a",
        patient_id=patient_id,
        event_id="ev-ro-1",
        store_id=s.store_a,
        recorded_by=s.pharmacist_id,
    )

    # store_b に記載権限がある状態で store_a の受付・監査へ書込すると 403（422より優先）。
    assert (
        _grant(s.admin, s.pharmacist_id, "medication_history_write", s.store_b).status_code == 200
    )
    cross_store_audit = _register_prescription_audit(
        s.pharmacist,
        s.store_b,
        patient_ref,
        {
            "reception_ref": "cev_830000000010",
            "audited_at": "2027-01-20T01:00:00+00:00",  # 未来日時だが422より先に403で拒否する
            "interaction_status": "no_issue",
            "duplication_status": "no_issue",
            "contraindication_status": "no_issue",
            "confirmation_summary": "別店舗からの監査試み",
        },
    )
    assert cross_store_audit.status_code == 403, cross_store_audit.text

    cross_store_inquiry = _record_prescription_inquiry(
        s.pharmacist,
        s.store_b,
        patient_ref,
        "audit-ro-a",
        {
            "inquired_at": "2027-01-20T01:00:00+00:00",  # 未来日時だが422より先に403で拒否する
            "inquiry_content": "別店舗からの照会試み",
        },
    )
    assert cross_store_inquiry.status_code == 403, cross_store_inquiry.text

    # 閲覧専用店舗（suspended_store）では一覧 GET は 200 だが、登録 POST・照会連動 POST は 403。
    ro_list = _list_prescription_audits(s.pharmacist, s.suspended_store, patient_ref)
    assert ro_list.status_code == 200, ro_list.text
    assert ro_list.json()["total_count"] == 1

    ro_post_audit = _register_prescription_audit(
        s.pharmacist,
        s.suspended_store,
        patient_ref,
        {
            "reception_ref": "cev_830000000011",
            "audited_at": "2027-01-14T10:00:00+09:00",
            "interaction_status": "no_issue",
            "duplication_status": "no_issue",
            "contraindication_status": "no_issue",
            "confirmation_summary": "閲覧専用店舗からの監査登録",
        },
    )
    assert ro_post_audit.status_code == 403, ro_post_audit.text

    _insert_audit_row(
        s.db_path,
        audit_id="audit-ro-b",
        patient_id=patient_id,
        event_id="ev-ro-2",
        store_id=s.suspended_store,
        recorded_by=s.pharmacist_id,
    )
    ro_post_inquiry = _record_prescription_inquiry(
        s.pharmacist,
        s.suspended_store,
        patient_ref,
        "audit-ro-b",
        {
            "inquired_at": "2027-01-14T10:10:00+09:00",
            "inquiry_content": "閲覧専用店舗からの照会登録",
        },
    )
    assert ro_post_inquiry.status_code == 403, ro_post_inquiry.text


def test_prescription_audits_future_datetime_rejected_422_and_excluded_from_history(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-03 / INV-E3 / INV-D1: 未来日時は登録422拒否かつ実績履歴・件数から除外する。"""
    s = detail_scenario
    patient_id = "p-audit-03"
    patient_ref = "pat_830000000003"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="未来境界 確認",
        full_name_kana="ミライキョウカイ カクニン",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-fut-1",
        public_ref="cev_830000000021",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-14T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-fut-2",
        public_ref="cev_830000000022",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-15T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )

    # 1. 未来日時（now = 2027-01-15T03:00:00Z より後）の監査登録は 422 拒否かつ DB 非保存。
    r_future_audit = _register_prescription_audit(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "reception_ref": "cev_830000000021",
            "audited_at": "2027-01-15T12:00:01+09:00",  # 2027-01-15T03:00:01Z（now + 1s）
            "interaction_status": "no_issue",
            "duplication_status": "no_issue",
            "contraindication_status": "no_issue",
            "confirmation_summary": "未来日時の監査登録",
        },
    )
    assert r_future_audit.status_code == 422, r_future_audit.text

    # 2. 未来日時の同時疑義照会・空白のみ・制御文字・余剰フィールドも 422 拒否。
    for bad_payload in (
        {
            "reception_ref": "cev_830000000021",
            "audited_at": "2027-01-15T11:59:59+09:00",
            "interaction_status": "no_issue",
            "duplication_status": "no_issue",
            "contraindication_status": "no_issue",
            "confirmation_summary": "未来照会を含む監査",
            "inquiry": {
                "inquired_at": "2027-01-15T12:00:01+09:00",
                "inquiry_content": "未来日時の照会",
            },
        },
        {
            "reception_ref": "cev_830000000021",
            "audited_at": "2027-01-15T11:59:59+09:00",
            "interaction_status": "no_issue",
            "duplication_status": "no_issue",
            "contraindication_status": "no_issue",
            "confirmation_summary": "   ",
        },
        {
            "reception_ref": "cev_830000000021",
            "audited_at": "2027-01-15T11:59:59+09:00",
            "interaction_status": "no_issue",
            "duplication_status": "no_issue",
            "contraindication_status": "no_issue",
            "confirmation_summary": "制御文字\x00混入",
        },
        {
            "reception_ref": "cev_830000000021",
            "audited_at": "2027-01-15T11:59:59+09:00",
            "interaction_status": "no_issue",
            "duplication_status": "no_issue",
            "contraindication_status": "no_issue",
            "confirmation_summary": "余剰項目テスト",
            "unexpected_field": "forbid",
        },
    ):
        res = _register_prescription_audit(s.pharmacist, s.store_a, patient_ref, bad_payload)
        assert res.status_code == 422, res.text

    with _database(s.db_path) as conn:
        assert (
            conn.execute(
                select(care_prescription_audits_table).where(
                    care_prescription_audits_table.c.patient_id == patient_id
                )
            ).all()
            == []
        )

    # 3. 境界値（JST 12:00:00 == UTC 03:00:00 <= now）は 201 受理される。
    r_valid = _register_prescription_audit(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "reception_ref": "cev_830000000021",
            "audited_at": "2027-01-15T12:00:00+09:00",
            "interaction_status": "no_issue",
            "duplication_status": "no_issue",
            "contraindication_status": "no_issue",
            "confirmation_summary": "当日現在時刻境界の監査",
        },
    )
    assert r_valid.status_code == 201, r_valid.text
    valid_audit_id = r_valid.json()["id"]

    # 後続疑義照会の未来日時も 422 拒否。
    r_future_inq = _record_prescription_inquiry(
        s.pharmacist,
        s.store_a,
        patient_ref,
        valid_audit_id,
        {
            "inquired_at": "2027-01-15T12:00:05+09:00",
            "inquiry_content": "未来日時の後続照会",
        },
    )
    assert r_future_inq.status_code == 422, r_future_inq.text

    # 4. DB に直接存在する未来日時の監査行・照会行も実績履歴から除外される（二重防御）。
    _insert_audit_row(
        s.db_path,
        audit_id="audit-db-future",
        patient_id=patient_id,
        event_id="ev-fut-2",
        store_id=s.store_a,
        audited_at="2027-01-16T00:00:00+00:00",
        confirmation_summary="未来DB直挿監査",
        recorded_by=s.pharmacist_id,
    )
    _insert_inquiry_row(
        s.db_path,
        inquiry_id="inq-db-future",
        audit_id=valid_audit_id,
        patient_id=patient_id,
        store_id=s.store_a,
        inquired_at="2027-01-16T00:00:00+00:00",
        inquiry_content="未来DB直挿照会",
        recorded_by=s.pharmacist_id,
    )

    listed = _list_prescription_audits(s.pharmacist, s.store_a, patient_ref, page=1, page_size=1)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["total_count"] == 1
    assert body["has_next"] is False
    assert [item["id"] for item in body["items"]] == [valid_audit_id]
    assert body["items"][0]["inquiries"] == []


def test_count_prescription_audits_for_patient_excludes_future_audits(
    detail_scenario: PatientDetailScenario,
) -> None:
    """レビュー指摘3: 患者可視性判定に使う処方監査件数は未来監査日を除外する。

    件数取得へ actual_until 相当の上限を渡し、一覧（list_prescription_audits_page）と
    同基準で未来監査日を数えないことを固定する（API経由では監査の受付イベント件数に
    遮られるため、件数取得を直接検証する）。
    """
    s = detail_scenario
    patient_id = "p-audit-futcnt"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref="pat_830000000098",
        full_name="未来件数 確認",
        full_name_kana="ミライケンスウ カクニン",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-futcnt-1",
        public_ref="cev_830000000097",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-14T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-futcnt-2",
        public_ref="cev_830000000098",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-15T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_audit_row(
        s.db_path,
        audit_id="audit-futcnt-past",
        patient_id=patient_id,
        event_id="ev-futcnt-1",
        store_id=s.store_a,
        audited_at="2027-01-15T01:00:00+00:00",
        confirmation_summary="過去の監査",
        recorded_by=s.pharmacist_id,
    )
    _insert_audit_row(
        s.db_path,
        audit_id="audit-futcnt-future",
        patient_id=patient_id,
        event_id="ev-futcnt-2",
        store_id=s.store_a,
        audited_at="2027-01-16T00:00:00+00:00",
        confirmation_summary="未来の監査",
        recorded_by=s.pharmacist_id,
    )

    engine = create_app_engine(s.db_path)
    try:
        with engine.begin() as connection:
            repo = SqlAlchemyMedicationHistoryRepository(connection)
            tenant_id = TenantId("corp-a")
            care_patient_id = CarePatientId(patient_id)
            visible_stores = (StoreId(s.store_a),)
            # 基準時刻（2027-01-15T03:00:00Z）時点では過去監査のみ数える。
            now_bound = AwareDatetime.parse("2027-01-15T03:00:00+00:00")
            assert (
                repo.count_prescription_audits_for_patient(
                    tenant_id,
                    care_patient_id,
                    visible_stores,
                    actual_until=now_bound,
                )
                == 1
            )
            assert (
                repo.count_prescription_audits_for_patient(
                    tenant_id,
                    care_patient_id,
                    actual_until=now_bound,
                )
                == 1
            )
            # 上限を未来監査日より後へ移すと両件とも数える。
            later_bound = AwareDatetime.parse("2027-01-17T00:00:00+00:00")
            assert (
                repo.count_prescription_audits_for_patient(
                    tenant_id,
                    care_patient_id,
                    visible_stores,
                    actual_until=later_bound,
                )
                == 2
            )
    finally:
        engine.dispose()


def test_prescription_audits_concurrent_registration_for_same_reception_resolves_with_409(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / INV-S1 / INV-X1: 同一受付への並行監査登録は1件のみ201・他方409で整合する。"""
    s = detail_scenario
    patient_id = "p-audit-04"
    patient_ref = "pat_830000000004"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="並行 整合",
        full_name_kana="ヘイコウ セイゴウ",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-conc-1",
        public_ref="cev_830000000030",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-14T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )

    cookies = dict(s.pharmacist.cookies)
    app = s.pharmacist.app
    barrier = threading.Barrier(2)

    def worker(idx: int) -> int:
        with TestClient(app, headers=_HEADERS, cookies=cookies) as client:
            barrier.wait(timeout=5)
            res = _register_prescription_audit(
                client,
                s.store_a,
                patient_ref,
                {
                    "reception_ref": "cev_830000000030",
                    "audited_at": "2027-01-14T11:00:00+09:00",
                    "interaction_status": "no_issue",
                    "duplication_status": "no_issue",
                    "contraindication_status": "no_issue",
                    "confirmation_summary": f"並行監査登録-{idx}",
                },
            )
            return int(res.status_code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(worker, (1, 2)))

    assert statuses == [201, 409]
    with _database(s.db_path) as conn:
        rows = (
            conn.execute(
                select(care_prescription_audits_table).where(
                    care_prescription_audits_table.c.event_id == "ev-conc-1"
                )
            )
            .mappings()
            .all()
        )
    assert len(rows) == 1


def _audit_rows(
    db_path: str, patient_id: str
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    audits = care_prescription_audits_table
    inquiries = care_prescription_inquiries_table
    with _database(db_path) as connection:
        return (
            [
                dict(row)
                for row in connection.execute(
                    select(audits).where(audits.c.patient_id == patient_id).order_by(audits.c.id)
                ).mappings()
            ],
            [
                dict(row)
                for row in connection.execute(
                    select(inquiries)
                    .where(inquiries.c.patient_id == patient_id)
                    .order_by(inquiries.c.id)
                ).mappings()
            ],
        )


def _access_audit_payload(reception_ref: str) -> dict[str, object]:
    return {
        "reception_ref": reception_ref,
        "audited_at": "2027-01-14T10:00:00+09:00",
        "interaction_status": "no_issue",
        "duplication_status": "no_issue",
        "contraindication_status": "no_issue",
        "confirmation_summary": "登録内容",
    }


@pytest.mark.parametrize("case", ACCESS_CASES)
def test_prescription_audits_shared_access_contract(
    detail_scenario: PatientDetailScenario, case: AccessCase
) -> None:
    """#996 AC-01・02: 一覧・登録・拒否前後の保存行を共通ケースで確認する。"""
    s = detail_scenario
    patient_id = "p-audit-access"
    patient_ref = "pat_996000000001"
    reception_ref = "cev_996000000002"
    client = getattr(s, case.actor)
    store = getattr(s, case.operation_store) if case.operation_store else "store-missing"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="認可テスト患者",
        full_name_kana="ニンカテストカンジャ",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-audit-visible",
        public_ref="cev_996000000001",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-12T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_audit_row(
        s.db_path,
        audit_id="audit-access-visible",
        patient_id=patient_id,
        event_id="ev-audit-visible",
        store_id=s.store_a,
        recorded_by=s.pharmacist_id,
        confirmation_summary="保存済みの監査内容",
    )
    if case.reception_store:
        _insert_detail_event(
            s.db_path,
            tenant_id="corp-a",
            event_id="ev-audit-target",
            public_ref=reception_ref,
            patient_id=patient_id,
            store_id=getattr(s, case.reception_store),
            occurred_at="2027-01-13T01:00:00+00:00",
            created_by=s.pharmacist_id,
        )
    before = _audit_rows(s.db_path, patient_id)

    payload = {
        **_access_audit_payload(reception_ref),
        "inquiry": {
            "inquired_at": "2027-01-14T10:10:00+09:00",
            "inquiry_content": "登録時の照会",
        },
    }

    listed = _list_prescription_audits(client, store, patient_ref)
    registered = _register_prescription_audit(client, store, patient_ref, payload)

    assert listed.status_code == case.list_status, listed.text
    if case.list_status == 200:
        assert [item["id"] for item in listed.json()["items"]] == ["audit-access-visible"]
    else:
        if case.list_status == 404:
            assert_same_concealed_404(
                listed, _list_prescription_audits(client, "store-unknown", patient_ref)
            )
        else:
            assert listed.json()["detail"] == FORBIDDEN_DETAIL
        assert "audit-access-visible" not in listed.text
        assert "保存済みの監査内容" not in listed.text

    assert registered.status_code == case.register_status, registered.text
    if case.register_status == 201:
        after = _audit_rows(s.db_path, patient_id)
        created = registered.json()
        assert created["reception_ref"] == reception_ref
        assert len(after[0]) == len(before[0]) + 1
        assert before[0][0] in after[0]
        assert any(
            row["id"] == created["id"] and row["event_id"] == "ev-audit-target" for row in after[0]
        )
        assert [row["audit_id"] for row in after[1]] == [created["id"]]
    else:
        if case.register_status == 404:
            if case.list_status == 404:
                missing = _register_prescription_audit(
                    client, "store-unknown", patient_ref, payload
                )
            else:
                missing = _register_prescription_audit(
                    client, store, patient_ref, {**payload, "reception_ref": "cev_996999999999"}
                )
            assert_same_concealed_404(registered, missing)
        elif case.reception_store == "store_b":
            assert registered.json()["code"] == "PRESCRIPTION_AUDIT_STORE_MISMATCH"
        else:
            assert registered.json()["detail"] == FORBIDDEN_DETAIL
        for hidden in (patient_ref, reception_ref, "audit-access-visible", "保存済みの監査内容"):
            assert hidden not in registered.text
        assert _audit_rows(s.db_path, patient_id) == before


def test_prescription_audits_authorization_boundaries_and_concealed_404_vs_403(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-04 / INV-A1 / INV-X1: 権限外除外・他法人隠蔽404・自法人権限不足403・未認証401。"""
    s = detail_scenario
    patient_id = "p-audit-05"
    patient_ref = "pat_830000000005"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="認可 境界",
        full_name_kana="ニンカ キョウカイ",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-auth-a",
        public_ref="cev_830000000040",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-12T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-auth-c",
        public_ref="cev_830000000041",
        patient_id=patient_id,
        store_id=s.ungranted_store,
        occurred_at="2027-01-13T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-auth-future-sched",
        public_ref="cev_830000000042",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-20T01:00:00+00:00",
        scheduled_at="2027-01-20T01:00:00+00:00",
        is_scheduled_only=True,
        created_by=s.pharmacist_id,
    )
    _insert_audit_row(
        s.db_path,
        audit_id="audit-vis-a",
        patient_id=patient_id,
        event_id="ev-auth-a",
        store_id=s.store_a,
        audited_at="2027-01-12T02:00:00+00:00",
        confirmation_summary="閲覧可能店舗Aの監査",
        recorded_by=s.pharmacist_id,
    )
    _insert_audit_row(
        s.db_path,
        audit_id="audit-hidden-c",
        patient_id=patient_id,
        event_id="ev-auth-c",
        store_id=s.ungranted_store,
        audited_at="2027-01-13T02:00:00+00:00",
        confirmation_summary="権限外店舗Cの監査",
        recorded_by=s.pharmacist_id,
    )
    before = _audit_rows(s.db_path, patient_id)

    # 1. 権限外店舗（ungranted_store）の記録は一覧・total_count・has_next に含まれない。
    listed = _list_prescription_audits(s.pharmacist, s.store_a, patient_ref, page=1, page_size=1)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert body["total_count"] == 1
    assert body["has_next"] is False
    assert [item["id"] for item in body["items"]] == ["audit-vis-a"]

    # 2. 権限外店舗の受付・未来予定受付・権限外店舗の監査は不存在と同じ応答を返す。
    missing_reception = _register_prescription_audit(
        s.pharmacist, s.store_a, patient_ref, _access_audit_payload("cev_nonexistent")
    )
    for hidden_ref in ("cev_830000000041", "cev_830000000042"):
        assert_same_concealed_404(
            _register_prescription_audit(
                s.pharmacist, s.store_a, patient_ref, _access_audit_payload(hidden_ref)
            ),
            missing_reception,
        )

    inquiry = {"inquired_at": "2027-01-14T10:10:00+09:00", "inquiry_content": "登録時の照会"}
    assert_same_concealed_404(
        _record_prescription_inquiry(
            s.pharmacist, s.store_a, patient_ref, "audit-hidden-c", inquiry
        ),
        _record_prescription_inquiry(
            s.pharmacist, s.store_a, patient_ref, "audit-missing", inquiry
        ),
    )

    # 3. 他法人店舗・患者・未登録受付は、対応する不存在対象と同じ応答を返す。
    foreign_patient_id = "p-other-corp"
    foreign_patient_ref = "pat_830999999999"
    foreign_reception_ref = "cev_830000000043"
    missing_patient_ref = "pat_830999999998"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-b",
        patient_id=foreign_patient_id,
        public_ref=foreign_patient_ref,
        full_name="他法人 患者",
        full_name_kana="タホウジン カンジャ",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-b",
        event_id="ev-auth-foreign",
        public_ref=foreign_reception_ref,
        patient_id=foreign_patient_id,
        store_id=s.foreign_store,
        occurred_at="2027-01-13T01:00:00+00:00",
        created_by="admin-corp-b",
    )
    foreign_before = _audit_rows(s.db_path, foreign_patient_id)
    assert_same_concealed_404(
        _list_prescription_audits(s.pharmacist, s.store_a, foreign_patient_ref),
        _list_prescription_audits(s.pharmacist, s.store_a, missing_patient_ref),
    )
    assert_same_concealed_404(
        _list_prescription_audits(s.pharmacist, s.foreign_store, patient_ref),
        _list_prescription_audits(s.pharmacist, "store-unknown", patient_ref),
    )
    foreign_payload = {**_access_audit_payload(foreign_reception_ref), "inquiry": inquiry}
    assert_same_concealed_404(
        _register_prescription_audit(s.pharmacist, s.store_a, foreign_patient_ref, foreign_payload),
        _register_prescription_audit(s.pharmacist, s.store_a, missing_patient_ref, foreign_payload),
    )
    assert_same_concealed_404(
        _register_prescription_audit(s.pharmacist, s.store_a, patient_ref, foreign_payload),
        _register_prescription_audit(
            s.pharmacist,
            s.store_a,
            patient_ref,
            {**foreign_payload, "reception_ref": "cev_nonexistent"},
        ),
    )
    assert _audit_rows(s.db_path, foreign_patient_id) == foreign_before

    # 4. 自法人内の権限不足（法人管理者単独・店舗管理者単独・閲覧のみ職員の書込）は 403。
    assert _list_prescription_audits(s.admin, s.store_a, patient_ref).status_code == 403
    assert _list_prescription_audits(s.store_admin, s.store_a, patient_ref).status_code == 403
    assert _list_prescription_audits(s.read_only_staff, s.store_a, patient_ref).status_code == 200
    assert (
        _register_prescription_audit(
            s.read_only_staff,
            s.store_a,
            patient_ref,
            {
                "reception_ref": "cev_830000000040",
                "audited_at": "2027-01-14T10:00:00+09:00",
                "interaction_status": "no_issue",
                "duplication_status": "no_issue",
                "contraindication_status": "no_issue",
                "confirmation_summary": "閲覧のみ職員からの登録試み",
            },
        ).status_code
        == 403
    )

    # 5. 未認証は 401。
    anon = TestClient(s.pharmacist.app, headers=_HEADERS)
    assert _list_prescription_audits(anon, s.store_a, patient_ref).status_code == 401
    assert _audit_rows(s.db_path, patient_id) == before


def test_prescription_audits_patient_visibility_consistent_across_detail_list_and_search(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-04 / INV-A1: 権限外店舗のみ記録がある患者は詳細・監査・一覧・検索で一貫隠蔽する。"""
    s = detail_scenario
    hidden_pid = "p-audit-hidden-only"
    hidden_ref = "pat_830000000050"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=hidden_pid,
        public_ref=hidden_ref,
        full_name="隠蔽 監査専用",
        full_name_kana="インペイ カンサセンヨウ",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-hidden-only-c",
        public_ref="cev_830000000050",
        patient_id=hidden_pid,
        store_id=s.ungranted_store,
        occurred_at="2027-01-12T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_audit_row(
        s.db_path,
        audit_id="audit-hidden-only-c",
        patient_id=hidden_pid,
        event_id="ev-hidden-only-c",
        store_id=s.ungranted_store,
        recorded_by=s.pharmacist_id,
    )

    missing_ref = "pat_830999999998"
    detail_url = f"{_API}/stores/{s.store_a}/patients"
    assert_same_concealed_404(
        s.pharmacist.get(f"{detail_url}/{hidden_ref}"),
        s.pharmacist.get(f"{detail_url}/{missing_ref}"),
    )
    assert_same_concealed_404(
        _list_prescription_audits(s.pharmacist, s.store_a, hidden_ref),
        _list_prescription_audits(s.pharmacist, s.store_a, missing_ref),
    )
    search_res = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/patients/search",
        json={"query": "隠蔽"},
    )
    assert search_res.status_code == 200, search_res.text
    assert search_res.json()["items"] == []
    list_res = s.pharmacist.post(
        f"{_API}/patients/list",
        json={"patient_query": "隠蔽"},
    )
    assert list_res.status_code == 200, list_res.text
    assert list_res.json()["items"] == []


def test_prescription_audits_unlimited_pagination_returns_total_and_has_next_without_422(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-05 / INV-E5: 上限なしページング（50超過でも200・422なし・総件数・次ページ有無）。"""
    s = detail_scenario
    patient_id = "p-audit-06"
    patient_ref = "pat_830000000006"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="上限撤廃 ページ",
        full_name_kana="ジョウゲン テッパイ",
    )
    base_dt = datetime(2027, 1, 1, 0, 0, 0, tzinfo=UTC)
    for idx in range(55):
        ev_id = f"ev-page-{idx:03d}"
        dt_str = (base_dt + timedelta(hours=idx)).isoformat()
        _insert_detail_event(
            s.db_path,
            tenant_id="corp-a",
            event_id=ev_id,
            public_ref=f"cev_830000100{idx:03d}",
            patient_id=patient_id,
            store_id=s.store_a if idx % 2 == 0 else s.store_b,
            occurred_at=dt_str,
            created_by=s.pharmacist_id,
        )
        _insert_audit_row(
            s.db_path,
            audit_id=f"audit-page-{idx:03d}",
            patient_id=patient_id,
            event_id=ev_id,
            store_id=s.store_a if idx % 2 == 0 else s.store_b,
            audited_at=dt_str,
            confirmation_summary=f"監査記録-{idx:03d}",
            recorded_by=s.pharmacist_id,
        )
    # 権限外店舗に5件追加しても総件数55・次ページ判定に影響しない。
    for idx in range(5):
        ev_id = f"ev-page-hidden-{idx:03d}"
        dt_str = (base_dt + timedelta(hours=100 + idx)).isoformat()
        _insert_detail_event(
            s.db_path,
            tenant_id="corp-a",
            event_id=ev_id,
            public_ref=f"cev_830000200{idx:03d}",
            patient_id=patient_id,
            store_id=s.ungranted_store,
            occurred_at=dt_str,
            created_by=s.pharmacist_id,
        )
        _insert_audit_row(
            s.db_path,
            audit_id=f"audit-page-hidden-{idx:03d}",
            patient_id=patient_id,
            event_id=ev_id,
            store_id=s.ungranted_store,
            audited_at=dt_str,
            confirmation_summary=f"権限外監査-{idx:03d}",
            recorded_by=s.pharmacist_id,
        )

    # 1. 通常ページング（page_size=20）
    p1 = _list_prescription_audits(s.pharmacist, s.store_a, patient_ref, page=1, page_size=20)
    assert p1.status_code == 200, p1.text
    assert p1.json()["total_count"] == 55
    assert p1.json()["has_next"] is True
    assert len(p1.json()["items"]) == 20
    assert p1.json()["items"][0]["id"] == "audit-page-054"

    p3 = _list_prescription_audits(s.pharmacist, s.store_a, patient_ref, page=3, page_size=20)
    assert p3.status_code == 200, p3.text
    assert p3.json()["total_count"] == 55
    assert p3.json()["has_next"] is False
    assert len(p3.json()["items"]) == 15
    assert p3.json()["items"][-1]["id"] == "audit-page-000"

    # 2. AC-05 重要仕様: 50超過の page_size=51 / 100 でも 422 にならず 200 で要求サイズ通り返す。
    p51 = _list_prescription_audits(s.pharmacist, s.store_a, patient_ref, page=1, page_size=51)
    assert p51.status_code == 200, p51.text
    assert p51.json()["page_size"] == 51
    assert p51.json()["total_count"] == 55
    assert p51.json()["has_next"] is True
    assert len(p51.json()["items"]) == 51

    p100 = _list_prescription_audits(s.pharmacist, s.store_a, patient_ref, page=1, page_size=100)
    assert p100.status_code == 200, p100.text
    assert p100.json()["page_size"] == 100
    assert p100.json()["total_count"] == 55
    assert p100.json()["has_next"] is False
    assert len(p100.json()["items"]) == 55

    # 3. 範囲外ページ・巨大 page / page_size でも 500・422 にせず安全に返す。
    huge_page = _list_prescription_audits(
        s.pharmacist, s.store_a, patient_ref, page=10**18, page_size=100
    )
    assert huge_page.status_code == 200, huge_page.text
    assert huge_page.json()["items"] == []
    assert huge_page.json()["total_count"] == 55
    assert huge_page.json()["has_next"] is False

    huge_size = _list_prescription_audits(
        s.pharmacist, s.store_a, patient_ref, page=1, page_size=10**12
    )
    assert huge_size.status_code == 200, huge_size.text
    assert len(huge_size.json()["items"]) == 55
    assert huge_size.json()["total_count"] == 55
    assert huge_size.json()["has_next"] is False


def test_prescription_audits_hides_forbidden_identifiers_and_writes_safe_audit_logs(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-06 / INV-E6: 応答・ヘッダ・監査ログに禁止識別子・患者名・監査本文生値を露出しない。"""
    s = detail_scenario
    internal_patient_id = "p-secret-830-internal"
    patient_ref = "pat_830000000007"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=internal_patient_id,
        public_ref=patient_ref,
        full_name="監査 秘匿花子",
        full_name_kana="カンサ ヒトクハナコ",
        address="東京都秘匿区8-3-0",
        phone="03-8300-0000",
    )
    with _database(s.db_path) as conn:
        conn.execute(
            care_patient_external_ids_table.insert().values(
                tenant_id="corp-a",
                store_id=s.store_a,
                kind="rececon",
                ref_a="RECECON-SECRET-830",
                ref_b="HEAD-SECRET-830",
                patient_id=internal_patient_id,
                created_at="2027-01-10T00:00:00+00:00",
            )
        )
        conn.execute(
            care_patient_external_ids_table.insert().values(
                tenant_id="corp-a",
                store_id=s.store_a,
                kind="insurance",
                ref_a="INS-SYM-SECRET-830",
                ref_b="INS-NUM-SECRET-830",
                patient_id=internal_patient_id,
                created_at="2027-01-10T00:00:00+00:00",
            )
        )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-sec-830",
        public_ref="cev_830000000070",
        patient_id=internal_patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-14T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )

    secret_note = "臨床秘密メモ-830-AUDIT"
    secret_inq = "臨床秘密照会-830-INQ"
    secret_res = "臨床秘密回答-830-RES"
    reg = _register_prescription_audit(
        s.pharmacist,
        s.store_a,
        patient_ref,
        {
            "reception_ref": "cev_830000000070",
            "audited_at": "2027-01-14T10:30:00+09:00",
            "interaction_status": "needs_caution",
            "duplication_status": "no_issue",
            "contraindication_status": "no_issue",
            "confirmation_summary": secret_note,
        },
    )
    assert reg.status_code == 201, reg.text
    assert reg.headers.get("cache-control") == "private, no-store"
    audit_id = reg.json()["id"]

    inq = _record_prescription_inquiry(
        s.pharmacist,
        s.store_a,
        patient_ref,
        audit_id,
        {
            "inquired_at": "2027-01-14T10:40:00+09:00",
            "inquiry_content": secret_inq,
            "response_content": secret_res,
            "prescription_changed": False,
        },
    )
    assert inq.status_code == 201, inq.text
    assert inq.headers.get("cache-control") == "private, no-store"

    listed = _list_prescription_audits(s.pharmacist, s.store_a, patient_ref)
    assert listed.status_code == 200, listed.text
    assert listed.headers.get("cache-control") == "private, no-store"

    forbidden_keys = (
        "patient_id",
        "event_id",
        "rececon_patient_no",
        "head_number",
        "insurance_symbol",
        "insurance_number",
    )
    forbidden_secrets = (
        internal_patient_id,
        "RECECON-SECRET-830",
        "HEAD-SECRET-830",
        "INS-SYM-SECRET-830",
        "INS-NUM-SECRET-830",
        "東京都秘匿区8-3-0",
        "03-8300-0000",
    )
    for res in (reg, inq, listed):
        data = res.json()
        for key in forbidden_keys:
            assert key not in data
        if "items" in data:
            for item in data["items"]:
                for key in forbidden_keys:
                    assert key not in item
        for secret in forbidden_secrets:
            assert secret not in res.text

    # INV-E6: 監査ログの種別・対象・サマリ・禁止識別子および臨床生値の非露出を検証する。
    with _database(s.db_path) as conn:
        logs = tenant_audit_logs_table
        rows = (
            conn.execute(
                select(logs).where(
                    logs.c.resource_type.in_(
                        (
                            "patient_prescription_audit",
                            "patient_prescription_inquiry",
                            "patient_prescription_audits",
                        )
                    )
                )
            )
            .mappings()
            .all()
        )
    by_type = {row["resource_type"]: row for row in rows}
    assert set(by_type) == {
        "patient_prescription_audit",
        "patient_prescription_inquiry",
        "patient_prescription_audits",
    }
    assert by_type["patient_prescription_audit"]["operation_type"] == "create"
    assert by_type["patient_prescription_audit"]["resource_id"] == patient_ref
    assert by_type["patient_prescription_audit"]["patient_id"] is None
    assert by_type["patient_prescription_audit"]["outcome"] == "success"
    assert by_type["patient_prescription_audit"]["after_summary"]["audit_id"] == audit_id
    assert by_type["patient_prescription_audit"]["after_summary"]["reception_ref"] == (
        "cev_830000000070"
    )

    assert by_type["patient_prescription_inquiry"]["operation_type"] == "create"
    assert by_type["patient_prescription_inquiry"]["resource_id"] == patient_ref
    assert by_type["patient_prescription_inquiry"]["patient_id"] is None
    assert by_type["patient_prescription_inquiry"]["after_summary"]["audit_id"] == audit_id
    assert by_type["patient_prescription_inquiry"]["after_summary"]["prescription_changed"] is False

    assert by_type["patient_prescription_audits"]["operation_type"] == "read"
    assert by_type["patient_prescription_audits"]["resource_id"] == patient_ref
    assert by_type["patient_prescription_audits"]["patient_id"] is None
    assert by_type["patient_prescription_audits"]["after_summary"] == {
        "page": 1,
        "page_size": 50,
        "returned_count": 1,
        "total_count": 1,
        "has_next": False,
    }
    for row in rows:
        serialized = str(dict(row))
        for secret in (*forbidden_secrets, "監査 秘匿花子", secret_note, secret_inq, secret_res):
            assert secret not in serialized


def test_footer_settings_accepts_seven_items_including_prescription_audit_and_rejects_eight(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / INV-C1: 既定・法人・店舗・個人フッター設定7項目受理と8項目422拒否を検証する。"""
    s = detail_scenario
    default_display = s.pharmacist.get(f"{_API}/stores/{s.store_a}/display-settings")
    assert default_display.status_code == 200, default_display.text
    assert default_display.json()["footer_display"] == [
        {"key": "timeline", "visible": True},
        {"key": "summary", "visible": True},
        {"key": "inquiry", "visible": True},
        {"key": "prescription_matrix", "visible": True},
        {"key": "medication_usage_history", "visible": True},
        {"key": "lab_result", "visible": True},
        {"key": "prescription_audit", "visible": True},
        {"key": "remaining_medication", "visible": True},
    ]

    seven_items = [
        {"key": "timeline", "visible": True},
        {"key": "summary", "visible": True},
        {"key": "inquiry", "visible": True},
        {"key": "prescription_matrix", "visible": True},
        {"key": "medication_usage_history", "visible": True},
        {"key": "lab_result", "visible": True},
        {"key": "prescription_audit", "visible": False},
    ]
    eight_items = [*seven_items, {"key": "timeline", "visible": True}]

    corp_cur = s.admin.get(f"{_API}/settings/corporation")
    assert corp_cur.status_code == 200, corp_cur.text
    corp_saved = s.admin.put(
        f"{_API}/settings/corporation",
        json={
            "version": corp_cur.json()["local"]["version"],
            "checklists": corp_cur.json()["local"]["checklists"],
            "nsips_change_policy": corp_cur.json()["local"]["nsips_change_policy"],
            "footer_display": seven_items,
        },
    )
    assert corp_saved.status_code == 200, corp_saved.text
    assert corp_saved.json()["local"]["footer_display"] == seven_items
    assert (
        s.admin.put(
            f"{_API}/settings/corporation",
            json={
                "version": corp_saved.json()["local"]["version"],
                "checklists": corp_saved.json()["local"]["checklists"],
                "nsips_change_policy": corp_saved.json()["local"]["nsips_change_policy"],
                "footer_display": eight_items,
            },
        ).status_code
        == 422
    )

    assert (
        s.admin.put(
            f"/api/tenant/access/accounts/{s.pharmacist_id}/store-admins/{s.store_a}"
        ).status_code
        == 200
    )
    assert _grant(s.admin, s.pharmacist_id, "store_settings_manage", s.store_a).status_code == 200
    assert _grant(s.admin, s.pharmacist_id, "personal_settings_manage", None).status_code == 200

    store_url = f"{_API}/settings/stores/{s.store_a}/store-settings"
    store_cur = s.pharmacist.get(store_url)
    assert store_cur.status_code == 200, store_cur.text
    store_saved = s.pharmacist.put(
        store_url,
        json={
            "version": store_cur.json()["local"]["version"],
            "checklists": store_cur.json()["local"]["checklists"],
            "nsips_change_policy": store_cur.json()["local"]["nsips_change_policy"],
            "footer_display": seven_items,
        },
    )
    assert store_saved.status_code == 200, store_saved.text
    assert store_saved.json()["local"]["footer_display"] == seven_items
    assert (
        s.pharmacist.put(
            store_url,
            json={
                "version": store_saved.json()["local"]["version"],
                "checklists": store_saved.json()["local"]["checklists"],
                "nsips_change_policy": store_saved.json()["local"]["nsips_change_policy"],
                "footer_display": eight_items,
            },
        ).status_code
        == 422
    )

    personal_url = f"{_API}/settings/personal/footer"
    personal_saved = s.pharmacist.put(personal_url, json={"footer_display": seven_items})
    assert personal_saved.status_code == 200, personal_saved.text
    assert personal_saved.json()["footer_display"] == seven_items
    assert s.pharmacist.put(personal_url, json={"footer_display": eight_items}).status_code == 422


def test_prescription_audits_denies_direct_closed_store_and_conceals_its_records(
    detail_scenario: PatientDetailScenario,
) -> None:
    """#996 AC-02・04: 閉店店舗の直接指定と記録元データの隠蔽を区別する。"""
    s = detail_scenario
    patient_id = "p-audit-closed"
    patient_ref = "pat_996000000010"
    closed_store = _register_store(s.app, "閉店閲覧契約なし店", "corp-a")
    for permission in ("medication_history_read", "medication_history_write"):
        assert _grant(s.admin, s.pharmacist_id, permission, closed_store).status_code == 200
    s.app.state.store_commands.change_business_status(
        closed_store,
        ChangeStoreBusinessStatusInput("closed", effective_date=date(2027, 1, 15)),
    )
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="閉店認可 患者",
        full_name_kana="ヘイテンニンカ カンジャ",
    )
    for sequence, store, label, day in (
        (10, s.store_a, "visible", 12),
        (11, s.ungranted_store, "ungranted", 13),
        (12, closed_store, "closed", 14),
    ):
        event_id = f"ev-996-{label}"
        recorded_at = f"2027-01-{day}T02:00:00+00:00"
        _insert_detail_event(
            s.db_path,
            tenant_id="corp-a",
            event_id=event_id,
            public_ref=f"cev_9960000000{sequence}",
            patient_id=patient_id,
            store_id=store,
            occurred_at=f"2027-01-{day}T01:00:00+00:00",
            created_by=s.pharmacist_id,
        )
        _insert_audit_row(
            s.db_path,
            audit_id=f"audit-996-{label}",
            patient_id=patient_id,
            event_id=event_id,
            store_id=store,
            audited_at=recorded_at,
            recorded_by=s.pharmacist_id,
            confirmation_summary=f"監査内容-{label}",
        )
    _insert_inquiry_row(
        s.db_path,
        inquiry_id="inquiry-996-closed",
        audit_id="audit-996-closed",
        patient_id=patient_id,
        store_id=closed_store,
        inquired_at="2027-01-14T03:00:00+00:00",
        inquiry_content="閉店店舗の照会内容",
        recorded_by=s.pharmacist_id,
    )
    before = _audit_rows(s.db_path, patient_id)
    closed_reception = _access_audit_payload("cev_996000000012")
    inquiry = {"inquired_at": "2027-01-14T12:10:00+09:00", "inquiry_content": "照会の追記"}

    for denied in (
        _list_prescription_audits(s.pharmacist, closed_store, patient_ref),
        _register_prescription_audit(s.pharmacist, closed_store, patient_ref, closed_reception),
        _record_prescription_inquiry(
            s.pharmacist, closed_store, patient_ref, "audit-996-closed", inquiry
        ),
    ):
        assert denied.status_code == 403, denied.text
        assert denied.json()["detail"] == FORBIDDEN_DETAIL
        for secret in (patient_ref, "cev_996000000012", "audit-996-closed", "監査内容-closed"):
            assert secret not in denied.text

    missing_reception = _register_prescription_audit(
        s.pharmacist, s.store_a, patient_ref, _access_audit_payload("cev_996999999999")
    )
    missing_audit = _record_prescription_inquiry(
        s.pharmacist, s.store_a, patient_ref, "audit-996-missing", inquiry
    )
    for hidden, missing in (
        (
            _register_prescription_audit(s.pharmacist, s.store_a, patient_ref, closed_reception),
            missing_reception,
        ),
        (
            _record_prescription_inquiry(
                s.pharmacist, s.store_a, patient_ref, "audit-996-closed", inquiry
            ),
            missing_audit,
        ),
    ):
        assert_same_concealed_404(hidden, missing)
    assert _audit_rows(s.db_path, patient_id) == before

    listed = _list_prescription_audits(s.pharmacist, s.store_a, patient_ref, page=1, page_size=1)
    assert listed.status_code == 200, listed.text
    body = listed.json()
    assert [item["id"] for item in body["items"]] == ["audit-996-visible"]
    assert body["total_count"] == 1
    assert body["has_next"] is False
    for secret in (
        "cev_996000000011",
        "cev_996000000012",
        "audit-996-ungranted",
        "audit-996-closed",
        "監査内容-ungranted",
        "監査内容-closed",
        "inquiry-996-closed",
        "閉店店舗の照会内容",
    ):
        assert secret not in listed.text


def test_prescription_audits_business_validation_after_target_resolution(
    detail_scenario: PatientDetailScenario,
) -> None:
    """レビュー指摘#3: 業務項目不正でも、閲覧可能別店舗は403・隠蔽対象は404を先行させる。"""
    s = detail_scenario
    patient_id = "p-audit-review3"
    patient_ref = "pat_830000000830"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="検証順序 患者",
        full_name_kana="ケンショウジュンジョ カンジャ",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-review3-a",
        public_ref="cev_830000000810",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-12T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-review3-b",
        public_ref="cev_830000000811",
        patient_id=patient_id,
        store_id=s.store_b,
        occurred_at="2027-01-12T02:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_audit_row(
        s.db_path,
        audit_id="audit-review3-a",
        patient_id=patient_id,
        event_id="ev-review3-a",
        store_id=s.store_a,
        recorded_by=s.pharmacist_id,
    )
    assert (
        _grant(s.admin, s.pharmacist_id, "medication_history_write", s.store_b).status_code == 200
    )
    before = _audit_rows(s.db_path, patient_id)

    def audit_payload(**overrides: object) -> dict[str, object]:
        payload: dict[str, object] = {
            "reception_ref": "cev_830000000810",
            "audited_at": "2027-01-14T10:00:00+09:00",
            "interaction_status": "no_issue",
            "duplication_status": "no_issue",
            "contraindication_status": "no_issue",
            "confirmation_summary": "確認済み",
        }
        payload.update(overrides)
        return payload

    invalid_business_payloads = [
        audit_payload(confirmation_summary=""),
        audit_payload(interaction_status="invalid_status"),
        audit_payload(audited_at="2027-01-14T10:00:00"),
    ]
    for invalid_payload in invalid_business_payloads:
        # 閲覧可能店舗（store_a）の受付を別店舗（store_b）から登録すると業務不正より先に403。
        cross_store = _register_prescription_audit(
            s.pharmacist, s.store_b, patient_ref, invalid_payload
        )
        assert cross_store.status_code == 403, cross_store.text
        assert cross_store.json()["code"] == "PRESCRIPTION_AUDIT_STORE_MISMATCH"
        # 隠蔽対象（不存在受付）は業務不正より先に404。
        hidden = _register_prescription_audit(
            s.pharmacist,
            s.store_b,
            patient_ref,
            {**invalid_payload, "reception_ref": "cev_830999999999"},
        )
        assert hidden.status_code == 404, hidden.text
        assert hidden.json()["detail"] == CONCEALED_PATIENT_DETAIL
        # 同じ不正値を、書込可能かつ未登録の受付に送ると422になる。
        same_store_invalid = _register_prescription_audit(
            s.pharmacist,
            s.store_b,
            patient_ref,
            {**invalid_payload, "reception_ref": "cev_830000000811"},
        )
        assert same_store_invalid.status_code == 422, same_store_invalid.text

    # 疑義照会連動も同様に、対象解決・認可を業務項目検証より先に行う。
    invalid_inquiry = {"inquired_at": "2027-01-14T10:10:00+09:00", "inquiry_content": ""}
    cross_store_inquiry = _record_prescription_inquiry(
        s.pharmacist,
        s.store_b,
        patient_ref,
        "audit-review3-a",
        invalid_inquiry,
    )
    assert cross_store_inquiry.status_code == 403, cross_store_inquiry.text
    assert cross_store_inquiry.json()["code"] == "PRESCRIPTION_INQUIRY_STORE_MISMATCH"

    hidden_inquiry = _record_prescription_inquiry(
        s.pharmacist,
        s.store_b,
        patient_ref,
        "audit-unknown-830",
        invalid_inquiry,
    )
    assert hidden_inquiry.status_code == 404, hidden_inquiry.text
    assert hidden_inquiry.json()["detail"] == CONCEALED_PATIENT_DETAIL

    same_store_inquiry_invalid = _record_prescription_inquiry(
        s.pharmacist,
        s.store_a,
        patient_ref,
        "audit-review3-a",
        invalid_inquiry,
    )
    assert same_store_inquiry_invalid.status_code == 422, same_store_inquiry_invalid.text
    assert _audit_rows(s.db_path, patient_id) == before


def test_prescription_audit_inquiries_chunked_under_sqlite_bind_limit(
    detail_scenario: PatientDetailScenario,
) -> None:
    """INV-T1: 501件の照会一括取得が分割され、1 SELECT のバインド数上限502を超えない。

    分割（500件刻み）が除去されると単一SELECTのバインド数は503件
    （監査ID 501 + tenant + until）となり、期待値 [502, 3] と一致せず失敗する。
    """
    s = detail_scenario
    patient_id = "p-audit-chunk-830"
    patient_ref = "pat_830000000501"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="監査 太郎",
        full_name_kana="カンサ タロウ",
    )
    base = datetime(2027, 1, 15, tzinfo=UTC)
    created_at = "2027-01-14T00:00:00+00:00"
    event_rows: list[dict[str, object]] = []
    audit_rows: list[dict[str, object]] = []
    inquiry_rows: list[dict[str, object]] = []
    for idx in range(501):
        occurred = (base + timedelta(minutes=idx)).isoformat()
        event_rows.append(
            {
                "id": f"ev-chunk-{idx:03d}",
                "public_ref": f"cev_8305{idx:08d}",
                "tenant_id": "corp-a",
                "patient_id": patient_id,
                "store_id": s.store_a,
                "event_type_id": "prescription",
                "event_type_name": "処方箋受付",
                "occurred_at": occurred,
                "created_at": created_at,
                "created_by": s.pharmacist_id,
                "checklist": [],
                "nsips_change_policy": "reopen",
                "version": 1,
                "draft_entries": None,
                "author_id": None,
                "confirmed_by": None,
                "confirmed_at": None,
                "scheduled_at": None,
                "is_scheduled_only": False,
                "reference_at_utc": _canonical_utc(occurred),
                "created_at_utc": _canonical_utc(created_at),
            }
        )
        audit_rows.append(
            {
                "id": f"audit-chunk-{idx:03d}",
                "tenant_id": "corp-a",
                "patient_id": patient_id,
                "event_id": f"ev-chunk-{idx:03d}",
                "store_id": s.store_a,
                "audited_at": occurred,
                "audited_at_utc": _canonical_utc(occurred),
                "interaction_status": "no_issue",
                "duplication_status": "no_issue",
                "contraindication_status": "no_issue",
                "confirmation_summary": f"分割監査-{idx:03d}",
                "recorded_by": s.pharmacist_id,
                "recorded_at": occurred,
                "recorded_at_utc": _canonical_utc(occurred),
            }
        )
        inquiry_rows.append(
            {
                "id": f"inquiry-chunk-{idx:03d}",
                "audit_id": f"audit-chunk-{idx:03d}",
                "tenant_id": "corp-a",
                "patient_id": patient_id,
                "store_id": s.store_a,
                "inquired_at": occurred,
                "inquired_at_utc": _canonical_utc(occurred),
                "inquiry_content": f"分割照会-{idx:03d}",
                "response_content": "回答済み",
                "prescription_changed": False,
                "recorded_by": s.pharmacist_id,
                "recorded_at": occurred,
                "recorded_at_utc": _canonical_utc(occurred),
            }
        )
    with _database(s.db_path) as connection:
        connection.execute(care_events_table.insert(), event_rows)
        connection.execute(care_prescription_audits_table.insert(), audit_rows)
        connection.execute(care_prescription_inquiries_table.insert(), inquiry_rows)

    engine = create_app_engine(s.db_path)
    bind_counts: list[int] = []

    def _record_binds(
        _conn: object,
        _cursor: object,
        statement: str,
        parameters: object,
        _context: object,
        _many: bool,
    ) -> None:
        if "care_prescription_inquiries" in statement and statement.lstrip().upper().startswith(
            "SELECT"
        ):
            bind_counts.append(len(cast("tuple[object, ...]", parameters)))

    event.listen(engine, "before_cursor_execute", _record_binds)
    try:
        with engine.begin() as connection:
            repo = SqlAlchemyMedicationHistoryRepository(connection)
            result = repo.list_prescription_inquiries_for_audits(
                TenantId("corp-a"),
                tuple(PrescriptionAuditId(f"audit-chunk-{idx:03d}") for idx in range(501)),
                actual_until=AwareDatetime.parse("2027-02-01T00:00:00+00:00"),
            )
    finally:
        engine.dispose()

    # 500件分割: 1回目 500+tenant+until=502、2回目 1+tenant+until=3。
    assert bind_counts == [502, 3]
    assert len(result) == 501
    assert sum(len(items) for items in result.values()) == 501
    assert result[PrescriptionAuditId("audit-chunk-000")][0].inquiry_content.value == (
        "分割照会-000"
    )
    assert result[PrescriptionAuditId("audit-chunk-500")][0].inquiry_content.value == (
        "分割照会-500"
    )


def test_prescription_audits_page_size_huge_decimal_string_is_echoed_exactly(
    detail_scenario: PatientDetailScenario,
) -> None:
    """上限なし page_size の安全整数超えは十進文字列で正確に返し、4301桁でも422にしない。"""
    s = detail_scenario
    patient_id = "p-audit-huge-830"
    patient_ref = "pat_830000000502"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="監査 太郎",
        full_name_kana="カンサ タロウ",
    )
    _insert_detail_event(
        s.db_path,
        tenant_id="corp-a",
        event_id="ev-huge-830",
        public_ref="cev_830000000502",
        patient_id=patient_id,
        store_id=s.store_a,
        occurred_at="2027-01-14T01:00:00+00:00",
        created_by=s.pharmacist_id,
    )
    _insert_audit_row(
        s.db_path,
        audit_id="audit-huge-830",
        patient_id=patient_id,
        event_id="ev-huge-830",
        store_id=s.store_a,
        audited_at="2027-01-14T02:00:00+00:00",
        confirmation_summary="巨大ページサイズ監査",
        recorded_by=s.pharmacist_id,
    )

    def _get(page_size: str) -> Response:
        return cast(
            Response,
            s.pharmacist.get(
                f"{_API}/stores/{s.store_a}/patients/{patient_ref}/prescription-audits",
                params={"page": 1, "page_size": page_size},
            ),
        )

    # 安全整数（2^53-1）までは従来どおり数値で返す（既存契約の互換）。
    max_safe = _get("9007199254740991")
    assert max_safe.status_code == 200, max_safe.text
    assert max_safe.json()["page_size"] == 9007199254740991

    # 安全整数を超える値は JSON 数値の丸めで失われないよう十進文字列で正確に返す。
    beyond_safe = _get("9007199254740993")
    assert beyond_safe.status_code == 200, beyond_safe.text
    assert beyond_safe.json()["page_size"] == "9007199254740993"
    assert len(beyond_safe.json()["items"]) == 1
    assert beyond_safe.json()["has_next"] is False

    # Python の整数文字列変換上限（4300桁）を超える桁数でも拒否せず正確に返す。
    digits_4301 = "9" * 4301
    huge = _get(digits_4301)
    assert huge.status_code == 200, huge.text
    assert huge.json()["page_size"] == digits_4301
    assert len(huge.json()["items"]) == 1

    # 先行ゼロ付きは従来の整数解釈どおり数値へ正規化する。
    leading_zeros = _get("00051")
    assert leading_zeros.status_code == 200, leading_zeros.text
    assert leading_zeros.json()["page_size"] == 51

    # 正でない・十進整数でない値は422で拒否する。
    for invalid in ("0", "000", "abc", "-1"):
        rejected = _get(invalid)
        assert rejected.status_code == 422, (invalid, rejected.text)


def test_prescription_audits_pages_progress_and_reflect_visible_count_changes(
    detail_scenario: PatientDetailScenario,
) -> None:
    """#997 AC-01・02: ページを順に進み、要求間の可視件数の増減を反映する。"""
    s = detail_scenario
    patient_id = "p-audit-paging-997"
    patient_ref = "pat_997000000001"
    hidden_summary = "権限外店舗のページング監査"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="監査 ページング",
        full_name_kana="カンサ ページング",
    )

    def insert_reception(day: int, store_id: str) -> str:
        event_id = f"ev-audit-paging-{day}"
        _insert_detail_event(
            s.db_path,
            tenant_id="corp-a",
            event_id=event_id,
            public_ref=f"cev_997000000{day:03d}",
            patient_id=patient_id,
            store_id=store_id,
            occurred_at=f"2027-01-{day:02d}T01:00:00+00:00",
            created_by=s.pharmacist_id,
        )
        return event_id

    def insert_audit(day: int, store_id: str, *, summary: str = "ページング対象の監査") -> None:
        event_id = insert_reception(day, store_id)
        _insert_audit_row(
            s.db_path,
            audit_id=f"audit-paging-{day}",
            patient_id=patient_id,
            event_id=event_id,
            store_id=store_id,
            audited_at=f"2027-01-{day:02d}T02:00:00+00:00",
            confirmation_summary=summary,
            recorded_by=s.pharmacist_id,
        )

    def assert_page(page: int, *, days: list[int], total_count: int, has_next: bool) -> bool:
        response = _list_prescription_audits(
            s.pharmacist, s.store_a, patient_ref, page=page, page_size=2
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["page"] == page
        assert body["page_size"] == 2
        assert body["total_count"] == total_count
        assert [item["id"] for item in body["items"]] == [f"audit-paging-{day}" for day in days]
        assert body["has_next"] is has_next
        assert "audit-paging-11" not in response.text
        assert hidden_summary not in response.text
        return cast(bool, body["has_next"])

    # 閲覧可能な受付を残し、監査が空・1ページぴったり・1件超過の場合を確認する。
    insert_reception(7, s.store_a)
    insert_audit(11, s.ungranted_store, summary=hidden_summary)
    assert_page(1, days=[], total_count=0, has_next=False)

    insert_audit(13, s.store_a)
    insert_audit(14, s.store_a)
    assert_page(1, days=[14, 13], total_count=2, has_next=False)

    insert_audit(12, s.store_a)
    assert_page(1, days=[14, 13], total_count=3, has_next=True)
    assert_page(2, days=[12], total_count=3, has_next=False)

    # 応答の has_next に沿って進み、独立した期待順で全IDが一度ずつ現れる。
    insert_audit(9, s.store_b)
    insert_audit(10, s.store_a)
    page = 1
    for days, has_next in (([14, 13], True), ([12, 10], True), ([9], False)):
        if assert_page(page, days=days, total_count=5, has_next=has_next):
            page += 1

    # 最終ページを開いたまま可視件数が減ると空になり、追加後は次ページが復活する。
    revoked = _grant(s.admin, s.pharmacist_id, "medication_history_read", s.store_b, "revoke")
    assert revoked.status_code == 200, revoked.text
    assert_page(page, days=[], total_count=4, has_next=False)

    insert_audit(8, s.store_a)
    assert assert_page(2, days=[12, 10], total_count=5, has_next=True)
    assert_page(3, days=[8], total_count=5, has_next=False)
