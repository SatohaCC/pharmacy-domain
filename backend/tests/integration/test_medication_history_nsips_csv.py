"""#819 の CSV 登録 API 統合テスト（TDD の Red）。

v1 カラム（22項目・固定順・ヘッダー行あり・UTF-8・カンマ区切り）:
rececon_patient_id,patient_name,patient_name_kana,birth_date,sex,
insurance_symbol,insurance_number,address,receipt_id,received_at,
institution_name,department_name,prescriber_name,prescription_date,
drug_code,drug_name,dosage,dose_per_time,frequency_per_day,days,
dispensed_quantity,dispensed_at
"""

from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.domain.store.value_objects import JAPAN_TIME
from tests.integration.test_medication_history_api import (
    _API,
    _grant,
    _login,
    _save,
    _staff,
)
from tests.integration.test_medication_history_api import (
    care as care,
)
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_CSV_API = "/stores/{store}/nsips-csv-import"

_HEADER = (
    "rececon_patient_id,patient_name,patient_name_kana,birth_date,sex,"
    "insurance_symbol,insurance_number,address,receipt_id,received_at,"
    "institution_name,department_name,prescriber_name,prescription_date,"
    "drug_code,drug_name,dosage,dose_per_time,frequency_per_day,days,"
    "dispensed_quantity,dispensed_at"
)

_ROW_A = (
    "R001,山田 花子,ヤマダ ハナコ,1980-01-01,女,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,30日,30,2026-02-01"
)

_ROW_B = (
    "R001,山田 花子,ヤマダ ハナコ,1980-01-01,女,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "2233445,ロスバスタチン錠2.5mg,朝食後,1錠,1回,30日,30,2026-02-01"
)

_ROW_A_CHANGED = (
    "R001,山田 花子,ヤマダ ハナコ,1980-01-01,女,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,14日,14,2026-02-01"
)

_ROW_C_NEW_INSURANCE = (
    "R001,山田 花子,ヤマダ ハナコ,1980-01-01,女,"
    "999999,11111111,東京都新宿区1-2-3,RCPT-002,2026-03-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-03-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,30日,30,2026-03-01"
)

_ROW_D_OTHER_PATIENT = (
    "R002,佐藤 太郎,サトウ タロウ,1970-05-05,男,"
    "777777,22222222,東京都新宿区4-5-6,RCPT-010,2026-03-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-03-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,30日,30,2026-03-01"
)

_ROW_E_CONFLICT = (
    "R002,山田 花子,ヤマダ ハナコ,1980-01-01,女,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-011,2026-03-02T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-03-02,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,30日,30,2026-03-02"
)


def _csv(*rows: str) -> str:
    return "\n".join([_HEADER, *rows]) + "\n"


def _import_csv(client: TestClient, store: str, payload: str):
    return client.post(
        f"{_API}{_CSV_API.format(store=store)}",
        json={"payload": payload},
    )


def test_csv_import_creates_patient_event_and_public_ref(care) -> None:
    response = _import_csv(care.writer, care.store_a, _csv(_ROW_A, _ROW_B))
    assert response.status_code == 200, response.text
    body = response.json()
    assert len(body["results"]) == 1
    result = body["results"][0]
    assert result["receipt_id"] == "RCPT-001"
    assert result["applied"] == "created"
    assert result["created_patient"] is True
    assert result["version"] == 1
    assert isinstance(result["public_ref"], str) and len(result["public_ref"]) >= 8
    assert isinstance(result["event_id"], str) and result["event_id"]
    assert isinstance(result["patient_id"], str) and result["patient_id"]

    history = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history",
        json={"patient_id": result["patient_id"]},
    )
    assert history.status_code == 200, history.text
    events = history.json()["events"]
    assert len(events) == 1
    assert events[0]["id"] == result["event_id"]
    assert history.json()["patient"]["full_name"] == "山田 花子"
    dispensed = events[0]["dispensed_medications"]
    assert {item["brand_name"] for item in dispensed} == {
        "アムロジピン錠5mg",
        "ロスバスタチン錠2.5mg",
    }


def test_csv_import_same_content_skips(care) -> None:
    first = _import_csv(care.writer, care.store_a, _csv(_ROW_A))
    assert first.status_code == 200, first.text
    second = _import_csv(care.writer, care.store_a, _csv(_ROW_A))
    assert second.status_code == 200, second.text
    assert second.json()["results"][0]["applied"] == "skipped"
    assert second.json()["results"][0]["event_id"] == first.json()["results"][0]["event_id"]
    assert second.json()["results"][0]["version"] == 1


def test_csv_import_changed_content_overwrites(care) -> None:
    first = _import_csv(care.writer, care.store_a, _csv(_ROW_A))
    assert first.status_code == 200, first.text
    event_id = first.json()["results"][0]["event_id"]
    second = _import_csv(care.writer, care.store_a, _csv(_ROW_A_CHANGED))
    assert second.status_code == 200, second.text
    result = second.json()["results"][0]
    assert result["applied"] == "overwrote"
    assert result["event_id"] == event_id
    assert result["version"] == 2

    history = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history",
        json={"patient_id": result["patient_id"]},
    )
    assert history.status_code == 200, history.text
    dispensed = history.json()["events"][0]["dispensed_medications"]
    assert [item["brand_name"] for item in dispensed] == ["アムロジピン錠5mg"]


def test_csv_import_name_conflict_updates_profile(care) -> None:
    first = _import_csv(care.writer, care.store_a, _csv(_ROW_A))
    assert first.status_code == 200, first.text
    renamed = _ROW_A.replace("山田 花子,ヤマダ ハナコ", "山田 華子,ヤマダ ハナコ")
    second = _import_csv(care.writer, care.store_a, _csv(renamed))
    assert second.status_code == 200, second.text
    result = second.json()["results"][0]
    assert result["patient_id"] == first.json()["results"][0]["patient_id"]

    history = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history",
        json={"patient_id": result["patient_id"]},
    )
    assert history.status_code == 200, history.text
    assert history.json()["patient"]["full_name"] == "山田 華子"


def test_csv_import_row_errors_return_list_and_register_nothing(care) -> None:
    bad_row = _ROW_A.replace("1980-01-01", "not-a-date")
    response = _import_csv(care.writer, care.store_a, _csv(bad_row))
    assert response.status_code == 422, response.text
    errors = response.json()["errors"]
    assert len(errors) >= 1
    assert any(2 in err["loc"] for err in errors)

    history = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history",
        json={"patient_id": "synthetic-patient"},
    )
    assert history.status_code == 200, history.text
    assert history.json()["events"] == []


def test_csv_import_row_limit_rejected(care) -> None:
    rows = [_ROW_A.replace("RCPT-001", f"RCPT-{index:04d}") for index in range(1001)]
    response = _import_csv(care.writer, care.store_a, _csv(*rows))
    assert response.status_code == 422, response.text


def test_csv_import_forbidden_without_write_grant(care) -> None:
    reader_id, _ = _staff(care.admin, "csv-reader")
    assert _grant(care.admin, reader_id, "medication_history_read", care.store_a).status_code == 200

    reader = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(reader, "corp-a", "csv-reader")
    response = _import_csv(reader, care.store_a, _csv(_ROW_A))
    assert response.status_code == 403, response.text

    foreign = _import_csv(care.tenant_b, care.store_a, _csv(_ROW_A))
    assert foreign.status_code == 403, foreign.text


def test_csv_import_overwrite_confirmed_reopens(care) -> None:
    first = _import_csv(care.writer, care.store_a, _csv(_ROW_A))
    assert first.status_code == 200, first.text
    result = first.json()["results"][0]
    event_id = result["event_id"]
    patient_id = result["patient_id"]

    draft = care.writer.put(
        f"{_API}/stores/{care.store_a}/events/{event_id}/draft",
        json={"version": 1, "entries": {"SOAP": "CSV取込の記載"}},
    )
    assert draft.status_code == 200, draft.text
    confirmer_id, confirmer_staff_id = _staff(care.admin, "csv-confirmer")
    assert (
        care.admin.put(
            f"/api/tenant/access/accounts/{confirmer_id}/store-admins/{care.store_a}"
        ).status_code
        == 200
    )
    today = datetime.now(JAPAN_TIME).date()
    qualification = {
        "kind": "保険薬剤師",
        "identifier": "CSV検証用資格番号",
        "experience_years": "1",
        "valid_from": (today - timedelta(days=2)).isoformat(),
        "valid_to": None,
    }
    saved = care.admin.post(
        f"/api/tenant/staff/{confirmer_staff_id}/qualifications", json=qualification
    )
    assert saved.status_code == 201, saved.text
    assert (
        _grant(care.admin, confirmer_id, "medication_history_confirm", care.store_a).status_code
        == 200
    )
    confirmer = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(confirmer, "corp-a", "csv-confirmer")
    confirmed = confirmer.post(
        f"{_API}/stores/{care.store_a}/events/{event_id}/confirm",
        json={"version": 2, "acknowledge_missing": True},
    )
    assert confirmed.status_code == 200, confirmed.text

    second = _import_csv(care.writer, care.store_a, _csv(_ROW_A_CHANGED))
    assert second.status_code == 200, second.text
    assert second.json()["results"][0]["applied"] == "overwrote"

    history = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history",
        json={"patient_id": patient_id},
    )
    assert history.status_code == 200, history.text
    event = history.json()["events"][0]
    assert event["reopen_pending"] is True
    assert event["confirmed_at"] is not None


def test_csv_import_recompleted_after_overwrite(care) -> None:
    first = _import_csv(care.writer, care.store_a, _csv(_ROW_A))
    assert first.status_code == 200, first.text
    event_id = first.json()["results"][0]["event_id"]

    confirmer_id, confirmer_staff_id = _staff(care.admin, "csv-recompleter")
    assert (
        care.admin.put(
            f"/api/tenant/access/accounts/{confirmer_id}/store-admins/{care.store_a}"
        ).status_code
        == 200
    )
    today = datetime.now(JAPAN_TIME).date()
    saved = care.admin.post(
        f"/api/tenant/staff/{confirmer_staff_id}/qualifications",
        json={
            "kind": "保険薬剤師",
            "identifier": "CSV再完了用資格番号",
            "experience_years": "1",
            "valid_from": (today - timedelta(days=2)).isoformat(),
            "valid_to": None,
        },
    )
    assert saved.status_code == 201, saved.text
    assert (
        _grant(care.admin, confirmer_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    confirmer = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(confirmer, "corp-a", "csv-recompleter")
    draft = care.writer.put(
        f"{_API}/stores/{care.store_a}/events/{event_id}/draft",
        json={"version": 1, "entries": {"SOAP": "CSV取込の記載"}},
    )
    assert draft.status_code == 200, draft.text
    assert (
        _grant(care.admin, confirmer_id, "medication_history_confirm", care.store_a).status_code
        == 200
    )
    confirmed = confirmer.post(
        f"{_API}/stores/{care.store_a}/events/{event_id}/confirm",
        json={"version": 2, "acknowledge_missing": True},
    )
    assert confirmed.status_code == 200, confirmed.text

    second = _import_csv(care.writer, care.store_a, _csv(_ROW_A_CHANGED))
    assert second.status_code == 200, second.text
    assert second.json()["results"][0]["applied"] == "overwrote"
    base_version = second.json()["results"][0]["version"]

    recompleted = confirmer.post(
        f"{_API}/stores/{care.store_a}/events/{event_id}/nsips-recomplete",
        json={"receipt_version": 2, "base_version": base_version},
    )
    assert recompleted.status_code == 200, recompleted.text
    assert recompleted.json()["reopen_pending"] is False


def test_csv_import_overwrite_confirmed_keep_completed_stays_completed(care) -> None:
    """Issue #1058 TC06: KEEP_COMPLETED 方針では CSV 上書き後も完了を維持し変更表示のみ立てる。"""
    settings = _save(care.admin, "corporation", None, {}, "keep_completed")
    assert settings.status_code == 200, settings.text

    first = _import_csv(care.writer, care.store_a, _csv(_ROW_A))
    assert first.status_code == 200, first.text
    result = first.json()["results"][0]
    event_id = result["event_id"]
    patient_id = result["patient_id"]

    draft = care.writer.put(
        f"{_API}/stores/{care.store_a}/events/{event_id}/draft",
        json={"version": 1, "entries": {"SOAP": "確定維持のCSV記載"}},
    )
    assert draft.status_code == 200, draft.text
    confirmer_id, confirmer_staff_id = _staff(care.admin, "csv-keep-confirmer")
    today = datetime.now(JAPAN_TIME).date()
    saved = care.admin.post(
        f"/api/tenant/staff/{confirmer_staff_id}/qualifications",
        json={
            "kind": "保険薬剤師",
            "identifier": "CSV維持用資格番号",
            "experience_years": "1",
            "valid_from": (today - timedelta(days=2)).isoformat(),
            "valid_to": None,
        },
    )
    assert saved.status_code == 201, saved.text
    assert (
        _grant(care.admin, confirmer_id, "medication_history_confirm", care.store_a).status_code
        == 200
    )
    confirmer = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(confirmer, "corp-a", "csv-keep-confirmer")
    confirmed = confirmer.post(
        f"{_API}/stores/{care.store_a}/events/{event_id}/confirm",
        json={"version": 2, "acknowledge_missing": True},
    )
    assert confirmed.status_code == 200, confirmed.text

    before_history = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history",
        json={"patient_id": patient_id},
    )
    assert before_history.status_code == 200, before_history.text
    confirmed_at_before = before_history.json()["events"][0]["confirmed_at"]
    assert confirmed_at_before is not None

    second = _import_csv(care.writer, care.store_a, _csv(_ROW_A_CHANGED))
    assert second.status_code == 200, second.text
    assert second.json()["results"][0]["applied"] == "overwrote"

    history = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history",
        json={"patient_id": patient_id},
    )
    assert history.status_code == 200, history.text
    event = history.json()["events"][0]
    assert event["confirmed_at"] == confirmed_at_before
    assert event["draft"] == {"SOAP": "確定維持のCSV記載"}
    assert event["reopen_pending"] is False
    assert event["nsips_change_visible"] is True


def test_csv_import_insurance_change_keeps_patient(care) -> None:
    first = _import_csv(care.writer, care.store_a, _csv(_ROW_A))
    assert first.status_code == 200, first.text
    patient_id = first.json()["results"][0]["patient_id"]

    second = _import_csv(care.writer, care.store_a, _csv(_ROW_C_NEW_INSURANCE))
    assert second.status_code == 200, second.text
    result = second.json()["results"][0]
    assert result["applied"] == "created"
    assert result["patient_id"] == patient_id
    assert result["created_patient"] is False


def test_csv_import_conflicting_rececon_identity_rejected(care) -> None:
    first = _import_csv(care.writer, care.store_a, _csv(_ROW_A))
    assert first.status_code == 200, first.text
    other = _import_csv(care.writer, care.store_a, _csv(_ROW_D_OTHER_PATIENT))
    assert other.status_code == 200, other.text

    conflicted = _import_csv(care.writer, care.store_a, _csv(_ROW_E_CONFLICT))
    assert conflicted.status_code == 409, conflicted.text
