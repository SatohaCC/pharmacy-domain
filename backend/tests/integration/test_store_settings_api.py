"""#824 店舗設定画面（マスタ・表示設定・管理薬剤師任命）の公開 API 統合テスト。"""

from datetime import datetime
from pathlib import Path

from sqlalchemy import select

from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.persistence.database import (
    create_app_engine,
    tenant_audit_logs_table,
)
from tests.integration.test_medication_history_api import CareScenario, _grant, _staff
from tests.integration.test_medication_history_api import care as care
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_SETTINGS = "/api/tenant/medication-history/settings/stores/{store}/store-settings"
_DISPLAY = "/api/tenant/medication-history/stores/{store}/display-settings"
_PERSONAL_FOOTER = "/api/tenant/medication-history/settings/personal/footer"
_APPOINT = "/api/tenant/stores/{store}/managing-pharmacist"

_MASTERS = {
    "lab_items": [{"name": "HbA1c", "unit": "%", "low": "4.6", "high": "6.2"}],
    "questionnaire_items": ["アレルギーの有無"],
    "current_entry_fields": ["服薬状況"],
}
_FOOTER = [
    {"key": "inquiry", "visible": True},
    {"key": "timeline", "visible": True},
    {"key": "summary", "visible": False},
]


def _authorize_store_admin(care: CareScenario) -> None:
    assert (
        care.admin.put(
            f"/api/tenant/access/accounts/{care.writer_id}/store-admins/{care.store_a}"
        ).status_code
        == 200
    )
    assert (
        _grant(care.admin, care.writer_id, "store_settings_manage", care.store_a).status_code == 200
    )


def test_store_settings_require_store_admin_not_corporation_admin_alone(
    care: CareScenario,
) -> None:
    """AC-01/06: 法人管理者単独・権限なし職員は拒否、他法人店舗は隠蔽404。"""
    url = _SETTINGS.format(store=care.store_a)
    assert care.admin.get(url).status_code == 403
    assert care.writer.get(url).status_code == 403
    assert (
        care.admin.put(
            url, json={"version": None, "checklists": {}, "nsips_change_policy": None}
        ).status_code
        == 403
    )

    _authorize_store_admin(care)
    assert care.writer.get(url).status_code == 200
    # 店舗管理者でも他法人店舗は存在を隠す。
    assert care.writer.get(_SETTINGS.format(store=care.foreign_store)).status_code == 404
    assert care.writer.get(_SETTINGS.format(store=care.store_b)).status_code == 403


def test_store_masters_footer_and_personal_priority(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-02/03/06: マスタ・店舗既定フッター保存、個人設定優先、監査ログ。"""
    _authorize_store_admin(care)
    url = _SETTINGS.format(store=care.store_a)
    current = care.writer.get(url).json()
    saved = care.writer.put(
        url,
        json={
            "version": current["local"]["version"],
            "checklists": current["local"]["checklists"],
            "nsips_change_policy": current["local"]["nsips_change_policy"],
            "masters": _MASTERS,
            "footer_display": _FOOTER,
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["local"]["masters"] == _MASTERS
    assert saved.json()["local"]["footer_display"] == _FOOTER

    display = care.writer.get(_DISPLAY.format(store=care.store_a))
    assert display.status_code == 200, display.text
    assert display.json()["footer_display"] == _FOOTER
    assert display.json()["footer_source"] == "store"
    assert display.json()["masters"] == _MASTERS

    assert _grant(care.admin, care.writer_id, "personal_settings_manage", None).status_code == 200
    personal = [{"key": "summary", "visible": True}, {"key": "timeline", "visible": True}]
    assert care.writer.put(_PERSONAL_FOOTER, json={"footer_display": personal}).status_code == 200
    display = care.writer.get(_DISPLAY.format(store=care.store_a)).json()
    assert display["footer_display"] == personal
    assert display["footer_source"] == "personal"

    assert care.writer.put(_PERSONAL_FOOTER, json={"footer_display": None}).status_code == 200
    display = care.writer.get(_DISPLAY.format(store=care.store_a)).json()
    assert display["footer_display"] == _FOOTER
    assert display["footer_source"] == "store"

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as connection:
            logs = tenant_audit_logs_table
            audits = connection.execute(
                select(logs).where(logs.c.resource_type == "store_settings")
            ).all()
    finally:
        engine.dispose()
    assert audits
    assert all(audit.patient_id is None for audit in audits)
    assert all(audit.store_id == care.store_a for audit in audits)


def test_managing_pharmacist_appointment_from_store_settings(care: CareScenario) -> None:
    """AC-04: 店舗所属薬剤師のみ候補・任命可、履歴表示、法人管理者単独は拒否。"""
    today = datetime.now(JAPAN_TIME).date()
    candidate_id, candidate_staff = _staff(care.admin, "candidate")
    outsider_id, outsider_staff = _staff(care.admin, "outsider")
    for staff_id, store in ((candidate_staff, care.store_a), (outsider_staff, care.store_b)):
        assert (
            care.admin.post(
                f"/api/tenant/staff/{staff_id}/relations",
                json={
                    "kind": "assignment",
                    "category": "regular",
                    "store_id": store,
                    "valid_from": today.isoformat(),
                },
            ).status_code
            == 201
        )
        assert (
            care.admin.post(
                f"/api/tenant/staff/{staff_id}/qualifications",
                json={
                    "kind": "薬剤師",
                    "identifier": f"PH-{staff_id}",
                    "experience_years": "6",
                    "valid_from": "2020-01-01",
                },
            ).status_code
            == 201
        )
    del candidate_id, outsider_id

    url = _APPOINT.format(store=care.store_a)
    assert care.admin.get(url).status_code == 403
    _authorize_store_admin(care)
    view = care.writer.get(url)
    assert view.status_code == 200, view.text
    assert [item["staff_id"] for item in view.json()["candidates"]] == [candidate_staff]
    assert view.json()["history"] == []

    rejected = care.writer.post(
        url,
        json={
            "staff_id": outsider_staff,
            "valid_from": today.isoformat(),
            "tenure_from": today.isoformat(),
            "weekly_hours": "40",
        },
    )
    assert rejected.status_code in (403, 422), rejected.text

    created = care.writer.post(
        url,
        json={
            "staff_id": candidate_staff,
            "valid_from": today.isoformat(),
            "tenure_from": today.isoformat(),
            "weekly_hours": "40",
        },
    )
    assert created.status_code == 201, created.text
    history = care.writer.get(url).json()["history"]
    assert len(history) == 1
    assert history[0]["staff_id"] == candidate_staff
    assert history[0]["valid_from"] == today.isoformat()
    assert history[0]["valid_to"] is None
    assert care.writer.get(_APPOINT.format(store=care.foreign_store)).status_code == 404
