"""NSIPS 取込仮構造（台帳・ファイル名判定・冪等・更新/削除・パーサ隔離・認可）の API 統合テスト。

対象: Issue #975（AC-01〜AC-07、INV-E1 / INV-T1 / INV-A1 / INV-S1 / INV-X1）。
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path

import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.domain.store.value_objects import JAPAN_TIME
from app.infrastructure.persistence.database import care_events_table, create_app_engine
from tests.integration.test_medication_history_api import (
    _API,
    _PATIENT,
    CareScenario,
    _grant,
    _login,
    _staff,
)
from tests.integration.test_medication_history_api import (
    care as care,
)
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_CSV_HEADER = (
    "rececon_patient_id,patient_name,patient_name_kana,birth_date,sex,"
    "insurance_symbol,insurance_number,address,receipt_id,received_at,"
    "institution_name,department_name,prescriber_name,prescription_date,"
    "drug_code,drug_name,dosage,dose_per_time,frequency_per_day,days,"
    "dispensed_quantity,dispensed_at"
)

_ROW_1 = (
    "R101,山田 花子,ヤマダ ハナコ,1980-01-01,女,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-LEDGER-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,30日,30,2026-02-01"
)

_ROW_1_UPDATED = (
    "R101,山田 花子,ヤマダ ハナコ,1980-01-01,女,"
    "123456,78901234,東京都新宿区1-2-3,RCPT-LEDGER-001,2026-02-01T10:00:00+09:00,"
    "さくら総合病院,内科,田中 一郎,2026-02-01,"
    "1234567,アムロジピン錠5mg,朝食後,1錠,1回,14日,14,2026-02-01"
)


def _csv(*rows: str) -> str:
    return "\n".join([_CSV_HEADER, *rows]) + "\n"


def _post_csv(client: TestClient, store_id: str, payload: str, *, file_name: str | None = None):
    body: dict[str, object] = {"payload": payload}
    if file_name is not None:
        body["file_name"] = file_name
    return client.post(f"{_API}/stores/{store_id}/nsips-csv-import", json=body)


def _post_json(
    client: TestClient,
    store_id: str,
    *,
    patient_id: str = _PATIENT,
    receipt_id: str = "demo-ledger-001",
    received_at: str = "2026-02-01T10:00:00+09:00",
    file_name: str | None = None,
):
    payload = json.dumps(
        {
            "format": "pharmacy-demo-nsips/v1",
            "receiptId": receipt_id,
            "patientId": patient_id,
            "receivedAt": received_at,
        }
    )
    body: dict[str, object] = {"patient_id": patient_id, "payload": payload}
    if file_name is not None:
        body["file_name"] = file_name
    return client.post(f"{_API}/stores/{store_id}/nsips-import", json=body)


def _confirm_event(care: CareScenario, event_id: str, *, draft_text: str) -> str:
    """下書き記録と保険薬剤師による確定を完了させ、確定日時文字列を返す。"""
    draft = care.writer.put(
        f"{_API}/stores/{care.store_a}/events/{event_id}/draft",
        json={"version": 1, "entries": {"SOAP": draft_text}},
    )
    assert draft.status_code == 200, draft.text
    confirmer_id, staff_id = _staff(care.admin, f"confirmer-{event_id[:8]}")
    today = datetime.now(JAPAN_TIME).date()
    qual = care.admin.post(
        f"/api/tenant/staff/{staff_id}/qualifications",
        json={
            "kind": "保険薬剤師",
            "identifier": f"QUAL-{event_id[:8]}",
            "experience_years": "2",
            "valid_from": (today - timedelta(days=2)).isoformat(),
            "valid_to": None,
        },
    )
    assert qual.status_code == 201, qual.text
    assert (
        _grant(care.admin, confirmer_id, "medication_history_confirm", care.store_a).status_code
        == 200
    )
    confirmer = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(confirmer, "corp-a", f"confirmer-{event_id[:8]}")
    confirmed = confirmer.post(
        f"{_API}/stores/{care.store_a}/events/{event_id}/confirm",
        json={"version": 2, "acknowledge_missing": True},
    )
    assert confirmed.status_code == 200, confirmed.text
    return str(confirmed.json()["id"])


def test_ac01_import_persists_ledger_with_raw_payload_and_target_event(
    care: CareScenario,
) -> None:
    """AC-01 / INV-E1: 取込台帳に全必須項目と生データ・対象受付が永続化される。"""
    payload = _csv(_ROW_1)
    response = _post_csv(care.writer, care.store_a, payload, file_name="A20260201001.csv")
    assert response.status_code == 200, response.text

    import_file_id = response.headers.get("X-Nsips-Import-File-Id")
    assert import_file_id, "応答ヘッダ X-Nsips-Import-File-Id が返却されること"
    event_id = response.json()["results"][0]["event_id"]

    ledger_res = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert ledger_res.status_code == 200, ledger_res.text
    assert ledger_res.headers.get("Cache-Control") == "private, no-store"
    ledger = ledger_res.json()
    assert ledger["id"] == import_file_id
    assert ledger["store_id"] == care.store_a
    assert ledger["file_name"] == "A20260201001.csv"
    assert ledger["file_id"] == "20260201001"
    assert ledger["operation"] == "register"
    assert ledger["status"] == "applied"
    assert ledger["received_at"] is not None
    assert ledger["raw_payload"] == payload
    assert ledger["target_event_id"] == event_id
    assert ledger["target_event_ids"] == [event_id]
    assert ledger["processed_at"] is not None
    assert ledger["failure_reason"] is None
    assert ledger["retention_until"] is None


def test_ac02_unknown_filename_is_rejected_without_registering_event_or_ledger(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-02 / INV-T1 / INV-X1: 未知操作文字のファイル名は 422 で拒否され、登録誤認しない。"""
    csv_res = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="X20260201001.csv")
    assert csv_res.status_code == 422, csv_res.text
    assert csv_res.json()["code"] == "NSIPS_INVALID_FILENAME"

    json_res = _post_json(care.writer, care.store_a, file_name="X20260201001.json")
    assert json_res.status_code == 422, json_res.text
    assert json_res.json()["code"] == "NSIPS_INVALID_FILENAME"

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            event_count = conn.execute(
                sa.select(sa.func.count()).select_from(care_events_table)
            ).scalar_one()
            assert event_count == 0
    finally:
        engine.dispose()


def test_ac03_same_store_file_id_operation_resend_is_idempotent_and_other_store_is_independent(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-03 / INV-T1: 同一 (店舗, file_id, 操作) の再送は既存台帳結果を返し二重登録しない。"""
    first = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A20260201003.csv")
    assert first.status_code == 200, first.text
    first_import_id = first.headers.get("X-Nsips-Import-File-Id")
    assert first_import_id
    first_event_id = first.json()["results"][0]["event_id"]

    # 反証テスト: 内容が少し変わっていても同一 (店舗, file_id, 操作) の再送は冪等に既存結果を返す
    second = _post_csv(
        care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="A20260201003.csv"
    )
    assert second.status_code == 200, second.text
    assert second.headers.get("X-Nsips-Import-File-Id") == first_import_id
    assert second.json()["results"][0]["event_id"] == first_event_id
    assert second.json()["results"][0]["applied"] == "skipped"
    assert second.json()["results"][0]["version"] == 1

    # 別店舗では同じ file_id・操作でも独立して登録できる
    other_store = _post_csv(care.writer, care.store_b, _csv(_ROW_1), file_name="A20260201003.csv")
    assert other_store.status_code == 200, other_store.text
    assert other_store.headers.get("X-Nsips-Import-File-Id") != first_import_id
    assert other_store.json()["results"][0]["event_id"] != first_event_id

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            store_a_events = conn.execute(
                sa.select(sa.func.count())
                .select_from(care_events_table)
                .where(care_events_table.c.store_id == care.store_a)
            ).scalar_one()
            assert store_a_events == 1
    finally:
        engine.dispose()


def test_ac03_parallel_resend_same_key_creates_single_ledger_and_event(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-03 / INV-S1: 同一 (店舗, file_id, 操作) の並行再送でも一意制約で二重登録されない。"""
    payload = _csv(_ROW_1)
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(
                _post_csv, care.writer, care.store_a, payload, file_name="A20260201004.csv"
            )
            for _ in range(2)
        ]
        res1, res2 = (future.result() for future in futures)

    assert res1.status_code == 200, res1.text
    assert res2.status_code == 200, res2.text
    assert res1.headers.get("X-Nsips-Import-File-Id")
    assert res1.headers.get("X-Nsips-Import-File-Id") == res2.headers.get("X-Nsips-Import-File-Id")
    assert res1.json()["results"][0]["event_id"] == res2.json()["results"][0]["event_id"]

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            ledger_count = conn.execute(
                sa.text(
                    "SELECT COUNT(*) FROM nsips_import_files "
                    "WHERE store_id = :store_id AND file_id = '20260201004' "
                    "AND operation = 'register'"
                ),
                {"store_id": care.store_a},
            ).scalar_one()
            event_count = conn.execute(
                sa.select(sa.func.count())
                .select_from(care_events_table)
                .where(care_events_table.c.store_id == care.store_a)
            ).scalar_one()
            assert ledger_count == 1
            assert event_count == 1
    finally:
        engine.dispose()


def test_ac04_update_and_delete_reflect_on_applied_registration_without_rewriting_history(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-04: U/D は適用済み登録の対象受付へ反映し、確定済み薬歴本体は書き換えない。"""
    # 準備: A で登録し、下書き・確定を行う
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A20260201010.csv")
    assert reg.status_code == 200, reg.text
    result = reg.json()["results"][0]
    event_id = result["event_id"]
    patient_id = result["patient_id"]
    _confirm_event(care, event_id, draft_text="確定済みの薬剤師記載")

    before_history = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history", json={"patient_id": patient_id}
    )
    assert before_history.status_code == 200, before_history.text
    confirmed_at_before = before_history.json()["events"][0]["confirmed_at"]
    assert confirmed_at_before is not None

    # 操作 1: U で同一 file_id を更新する
    upd = _post_csv(care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="U20260201010.csv")
    assert upd.status_code == 200, upd.text
    upd_import_id = upd.headers.get("X-Nsips-Import-File-Id")
    assert upd_import_id
    assert upd.json()["results"][0]["event_id"] == event_id

    upd_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{upd_import_id}"
    ).json()
    assert upd_ledger["operation"] == "update"
    assert upd_ledger["status"] == "applied"
    assert upd_ledger["target_event_id"] == event_id

    after_upd = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history", json={"patient_id": patient_id}
    ).json()["events"][0]
    # 薬歴本体（下書き・確定日時）は書き換わらず、NSIPS 更新状態のみ反映される
    assert after_upd["draft"] == {"SOAP": "確定済みの薬剤師記載"}
    assert after_upd["confirmed_at"] == confirmed_at_before
    assert after_upd["reopen_pending"] is True

    # 操作 2: D で同一 file_id を削除（受付紐付け解除）する
    deleted = _post_csv(
        care.writer, care.store_a, _csv(_ROW_1_UPDATED), file_name="D20260201010.csv"
    )
    assert deleted.status_code == 200, deleted.text
    del_import_id = deleted.headers.get("X-Nsips-Import-File-Id")
    assert del_import_id

    del_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{del_import_id}"
    ).json()
    assert del_ledger["operation"] == "delete"
    assert del_ledger["status"] == "applied"
    assert del_ledger["target_event_id"] == event_id

    # 検証: source_receipt_id の紐付けのみ解除され、薬歴本体は残る
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row = conn.execute(
                sa.select(care_events_table).where(care_events_table.c.id == event_id)
            ).one()
            assert row.source_receipt_id is None
    finally:
        engine.dispose()

    after_del = care.writer.post(
        f"{_API}/stores/{care.store_a}/patient-history", json={"patient_id": patient_id}
    ).json()["events"]
    assert len(after_del) == 1
    assert after_del[0]["draft"] == {"SOAP": "確定済みの薬剤師記載"}
    assert after_del[0]["confirmed_at"] == confirmed_at_before


def test_ac04_bulk_registers_first_and_updates_when_registration_already_applied(
    care: CareScenario,
) -> None:
    """AC-04: B（一括）は初回なら登録、適用済み登録がある場合は更新として扱う。"""
    # 初回 B -> 登録
    bulk_first = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="B20260201020.csv")
    assert bulk_first.status_code == 200, bulk_first.text
    bulk_first_id = bulk_first.headers.get("X-Nsips-Import-File-Id")
    assert bulk_first_id
    bulk_event_id = bulk_first.json()["results"][0]["event_id"]
    bulk_ledger = care.writer.get(
        f"{_API}/stores/{care.store_a}/nsips-imports/{bulk_first_id}"
    ).json()
    assert bulk_ledger["operation"] == "bulk"
    assert bulk_ledger["status"] == "applied"
    assert bulk_ledger["target_event_id"] == bulk_event_id

    # A 登録済みに対して同一 file_id で B -> 更新
    row_other = _ROW_1.replace("RCPT-LEDGER-001", "RCPT-LEDGER-021")
    row_other_upd = _ROW_1_UPDATED.replace("RCPT-LEDGER-001", "RCPT-LEDGER-021")
    reg = _post_csv(care.writer, care.store_a, _csv(row_other), file_name="A20260201021.csv")
    assert reg.status_code == 200, reg.text
    reg_event_id = reg.json()["results"][0]["event_id"]

    bulk_update = _post_csv(
        care.writer, care.store_a, _csv(row_other_upd), file_name="B20260201021.csv"
    )
    assert bulk_update.status_code == 200, bulk_update.text
    bulk_upd_id = bulk_update.headers.get("X-Nsips-Import-File-Id")
    assert bulk_upd_id
    assert bulk_update.json()["results"][0]["event_id"] == reg_event_id
    assert bulk_update.json()["results"][0]["applied"] == "overwrote"


def test_ac04_missing_target_for_update_or_delete_records_failed_ledger_and_supports_reprocess(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-04 / INV-E1 / T1 / X1: 対象未特定の U/D は失敗台帳を残し生データ再処理できる。"""
    # 反証テスト: 未登録 file_id への U は 404 で拒否され、失敗台帳が生データ付きで永続化される
    upd_payload = _csv(_ROW_1_UPDATED)
    missing_u = _post_csv(care.writer, care.store_a, upd_payload, file_name="U20260201099.csv")
    assert missing_u.status_code == 404, missing_u.text
    assert missing_u.json()["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failed_u_id = missing_u.json()["details"]["import_file_id"]
    assert isinstance(failed_u_id, str) and failed_u_id

    failed_u_ledger = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{failed_u_id}")
    assert failed_u_ledger.status_code == 200, failed_u_ledger.text
    u_body = failed_u_ledger.json()
    assert u_body["operation"] == "update"
    assert u_body["status"] == "failed"
    assert u_body["raw_payload"] == upd_payload
    assert u_body["target_event_id"] is None
    assert u_body["failure_reason"]
    assert "山田 花子" not in u_body["failure_reason"]

    # 反証テスト: 未登録 file_id への D も 404＋失敗台帳永続化
    missing_d = _post_csv(care.writer, care.store_a, upd_payload, file_name="D20260201098.csv")
    assert missing_d.status_code == 404, missing_d.text
    assert missing_d.json()["code"] == "NSIPS_TARGET_RECEPTION_NOT_FOUND"
    failed_d_id = missing_d.json()["details"]["import_file_id"]
    d_body = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{failed_d_id}").json()
    assert d_body["operation"] == "delete"
    assert d_body["status"] == "failed"

    # 受付は一切作成されていない
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            assert (
                conn.execute(sa.select(sa.func.count()).select_from(care_events_table)).scalar_one()
                == 0
            )
    finally:
        engine.dispose()

    # 追って A が届いたあと、生データを再送せずに失敗台帳から再処理できる
    reg = _post_csv(care.writer, care.store_a, _csv(_ROW_1), file_name="A20260201099.csv")
    assert reg.status_code == 200, reg.text
    reg_event_id = reg.json()["results"][0]["event_id"]

    reprocessed = care.app.state.medication_history_service.reprocess_nsips_import_file(
        care.writer_id, "corp-a", care.store_a, failed_u_id
    )
    assert reprocessed.status == "applied"
    assert reprocessed.target_event_id == reg_event_id
    assert reprocessed.failure_reason is None
    assert reprocessed.processed_at is not None


def test_ac05_unregistered_csv_column_count_fails_with_422_and_persists_failed_ledger(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-05 / INV-E1 / X1: 未登録の CSV 列数は 422 形式エラー＋失敗台帳記録・生データ非露出。"""
    bad_csv = "c1,c2,c3,c4,c5\nSENSITIVE-PATIENT-NAME-秘密,v2,v3,v4,v5\n"
    response = _post_csv(care.writer, care.store_a, bad_csv, file_name="A20260201050.csv")

    assert response.status_code == 422, response.text
    assert response.json()["code"] == "NSIPS_CSV_UNSUPPORTED_COLUMNS"
    assert "SENSITIVE-PATIENT-NAME-秘密" not in response.text
    import_file_id = response.json()["details"]["import_file_id"]

    ledger_res = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert ledger_res.status_code == 200, ledger_res.text
    ledger = ledger_res.json()
    assert ledger["status"] == "failed"
    assert ledger["raw_payload"] == bad_csv
    assert ledger["failure_reason"]
    assert "SENSITIVE-PATIENT-NAME-秘密" not in ledger["failure_reason"]
    assert ledger["target_event_id"] is None

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            assert (
                conn.execute(sa.select(sa.func.count()).select_from(care_events_table)).scalar_one()
                == 0
            )
    finally:
        engine.dispose()


def test_ac06_legacy_file_name_omitted_imports_also_record_ledger_entries(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-06: file_name 省略の既存 demo JSON/CSV 経路も台帳経路へ一本化される。"""
    json_res = _post_json(care.writer, care.store_a, receipt_id="legacy-json-001")
    assert json_res.status_code == 200, json_res.text
    assert json_res.headers.get("X-Nsips-Import-File-Id")
    # 既存 EventVersion の JSON 契約を崩さない
    assert set(json_res.json().keys()) == {"id", "version"}

    csv_res = _post_csv(care.writer, care.store_a, _csv(_ROW_1))
    assert csv_res.status_code == 200, csv_res.text
    assert csv_res.headers.get("X-Nsips-Import-File-Id")

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            count = conn.execute(
                sa.text("SELECT COUNT(*) FROM nsips_import_files WHERE store_id = :store_id"),
                {"store_id": care.store_a},
            ).scalar_one()
            assert count == 2
    finally:
        engine.dispose()


def test_ac07_authorization_and_concealed_404_for_import_and_ledger_read(
    care: CareScenario,
) -> None:
    """AC-07 / INV-A1 / X1: 取込と台帳閲覧の認可境界・隠蔽 404/403・生データ非露出を検証する。"""
    # 準備: store_a に機密マーカー入り生データを含む台帳を作成する
    payload = _csv(_ROW_1.replace("山田 花子", "秘密患者 花子"))
    created = _post_csv(care.writer, care.store_a, payload, file_name="A20260201070.csv")
    assert created.status_code == 200, created.text
    import_file_id = created.headers.get("X-Nsips-Import-File-Id")
    assert import_file_id

    # 1. 未認証 -> 401
    anonymous = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    anon_get = anonymous.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert anon_get.status_code == 401
    assert "秘密患者 花子" not in anon_get.text

    # 2. 自法人・閲覧権限なし（記載権限のみ）-> 403、生データ非露出
    write_only_id, _ = _staff(care.admin, "nsips-write-only")
    assert (
        _grant(care.admin, write_only_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    write_only = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(write_only, "corp-a", "nsips-write-only")
    wo_res = write_only.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert wo_res.status_code == 403, wo_res.text
    assert "秘密患者 花子" not in wo_res.text

    # 3. 自法人・店舗管理者単独（閲覧権限なし）-> 403
    store_admin_id, _ = _staff(care.admin, "nsips-store-admin")
    assert (
        care.admin.put(
            f"/api/tenant/access/accounts/{store_admin_id}/store-admins/{care.store_a}"
        ).status_code
        == 200
    )
    store_admin = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(store_admin, "corp-a", "nsips-store-admin")
    sa_res = store_admin.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert sa_res.status_code == 403, sa_res.text
    assert "秘密患者 花子" not in sa_res.text

    # 4. 自法人・閲覧権限のみの職員は台帳閲覧可（200）だが、取込は拒否（403）
    read_only_id, _ = _staff(care.admin, "nsips-read-only")
    assert (
        _grant(care.admin, read_only_id, "medication_history_read", care.store_a).status_code == 200
    )
    assert (
        _grant(care.admin, read_only_id, "medication_history_read", care.store_b).status_code == 200
    )
    read_only = TestClient(care.app, headers={"X-Requested-With": "XMLHttpRequest"})
    _login(read_only, "corp-a", "nsips-read-only")
    ro_get = read_only.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert ro_get.status_code == 200, ro_get.text
    assert ro_get.json()["raw_payload"] == payload
    ro_post = _post_csv(read_only, care.store_a, payload, file_name="A20260201071.csv")
    assert ro_post.status_code == 403, ro_post.text

    # 5. 自法人・別店舗 URL 経由での他店舗台帳参照 -> 隠蔽 404、生データ非露出
    cross_store = read_only.get(f"{_API}/stores/{care.store_b}/nsips-imports/{import_file_id}")
    assert cross_store.status_code == 404, cross_store.text
    assert "秘密患者 花子" not in cross_store.text

    # 6. 他法人からの台帳閲覧 -> 隠蔽 404、生データ非露出（取込は既存契約どおり 403）
    foreign_get = care.tenant_b.get(f"{_API}/stores/{care.store_a}/nsips-imports/{import_file_id}")
    assert foreign_get.status_code == 404, foreign_get.text
    assert "秘密患者 花子" not in foreign_get.text
    foreign_post = _post_csv(care.tenant_b, care.store_a, payload, file_name="A20260201072.csv")
    assert foreign_post.status_code == 403, foreign_post.text

    # 7. 存在しない台帳 ID -> 404
    not_found = read_only.get(f"{_API}/stores/{care.store_a}/nsips-imports/non-existent-id")
    assert not_found.status_code == 404, not_found.text
