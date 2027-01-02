"""NSIPS 取込台帳・操作種別（A_/U_/B_/D_）・再送冪等・再処理・認可の API 統合テスト。

対象: Issue #1069・#1071（新構造 JSON 契約・HTTP 201 + NsipsIngestResponse）。
"""

from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.infrastructure.persistence.database import (
    care_events_table,
    create_app_engine,
    nsips_import_files_table,
)
from tests.integration.test_medication_history_api import (
    _API,
    CareScenario,
    _grant,
    _login,
    _staff,
)
from tests.integration.test_medication_history_api import care as care
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db


def _structured_body(
    file_name: str,
    *,
    symbol: str = "1234",
    number: str = "567890",
    name: str = "山田 太郎",
    drug_name: str = "アムロジピン錠5mg",
    dispensing_date: str = "2026-02-01",
    include_patient: bool = True,
    include_prescription: bool = True,
) -> dict[str, object]:
    body: dict[str, object] = {"file_name": file_name}
    if include_patient:
        body["patient"] = {
            "insurance_symbol": symbol,
            "insurance_number": number,
            "name": name,
            "kana": "ヤマダ タロウ",
            "date_of_birth": "1980-04-01",
            "sex": "male",
            "address": "東京都千代田区千代田1-1",
            "local_patient_number": "P000123",
        }
    if include_prescription:
        body["prescription"] = {
            "institution_name": "サンプル内科クリニック",
            "department_name": "内科",
            "prescriber_name": "佐藤 花子",
            "prescription_date": dispensing_date,
            "dispensing_date": dispensing_date,
            "rp_groups": [
                {
                    "rp_number": 1,
                    "dosage_form_code": "1",
                    "usage_name": "1日3回 毎食後",
                    "dispensing_quantity": 14,
                    "drugs": [
                        {
                            "drug_code": "620000001",
                            "drug_name": drug_name,
                            "dosage": "1錠",
                            "days_supply": 14,
                        }
                    ],
                }
            ],
        }
    body["billing"] = {"points": []}
    return body


def test_ledger_persists_raw_payload_and_is_idempotent_per_store(
    care: CareScenario, store_access_db: Path
) -> None:
    """AC-01 / AC-03: 台帳生データ保存・同一店舗再送冪等・別店舗独立。"""
    body = _structured_body("A_ledger-001.json")
    first = care.writer.post(f"{_API}/stores/{care.store_a}/nsips-import", json=body)
    assert first.status_code == 201, first.text
    ledger_id = first.headers["X-Nsips-Import-File-Id"]
    assert first.json()["status"] == "applied"
    assert first.json()["already_applied"] is False

    resend = care.writer.post(f"{_API}/stores/{care.store_a}/nsips-import", json=body)
    assert resend.status_code == 201, resend.text
    assert resend.headers["X-Nsips-Import-File-Id"] == ledger_id
    assert resend.json()["already_applied"] is True
    assert resend.json()["reception_id"] == first.json()["reception_id"]

    other_store = care.writer.post(f"{_API}/stores/{care.store_b}/nsips-import", json=body)
    assert other_store.status_code == 201, other_store.text
    assert other_store.headers["X-Nsips-Import-File-Id"] != ledger_id
    assert other_store.json()["already_applied"] is False

    detail = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_id}")
    assert detail.status_code == 200, detail.text
    assert detail.headers.get("Cache-Control") == "private, no-store"
    assert json.loads(detail.json()["raw_payload"]) == body
    assert detail.json()["operation"] == "create"
    assert detail.json()["status"] == "applied"
    assert detail.json()["is_bulk"] is False


def test_bulk_prefix_switches_between_create_and_update(
    care: CareScenario, store_access_db: Path
) -> None:
    """B_ 初回は create+is_bulk=True、A_ 適用済み後の B_ は update+is_bulk=True。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"

    # A_ なしの初回 B_ → create + is_bulk=True
    bulk_first = care.writer.post(url, json=_structured_body("B_bulk-only.json"))
    assert bulk_first.status_code == 201, bulk_first.text
    assert bulk_first.json()["operation"] == "create"
    assert bulk_first.json()["status"] == "applied"
    bulk_ledger_id = bulk_first.headers["X-Nsips-Import-File-Id"]

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row = (
                conn.execute(
                    sa.select(nsips_import_files_table).where(
                        nsips_import_files_table.c.id == bulk_ledger_id
                    )
                )
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    assert row["is_bulk"] in (True, 1)

    # A_ 適用済み後の B_ → update + is_bulk=True
    reg = care.writer.post(url, json=_structured_body("A_bulk-after.json"))
    assert reg.status_code == 201, reg.text
    bulk_upd = care.writer.post(
        url,
        json=_structured_body("B_bulk-after.json", drug_name="ロサルタン錠50mg"),
    )
    assert bulk_upd.status_code == 201, bulk_upd.text
    assert bulk_upd.json()["operation"] == "update"
    assert bulk_upd.json()["status"] == "applied"
    assert bulk_upd.json()["reception_id"] == reg.json()["reception_id"]


@pytest.mark.parametrize(
    "invalid_name",
    [
        "Z_20260201.json",
        "A20260201.json",
        "A_20260201.pdf",
        "A__bad.json",
        "../A_20260201.json",
    ],
)
def test_invalid_filename_returns_400_without_creating_ledger(
    care: CareScenario, store_access_db: Path, invalid_name: str
) -> None:
    """ファイル名不正は NSIPS_INVALID_FILENAME / HTTP 400 で拒否し台帳を作らない。"""
    response = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-import",
        json=_structured_body(invalid_name),
    )
    assert response.status_code == 400, response.text
    assert response.json()["code"] == "NSIPS_INVALID_FILENAME"

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            count = conn.execute(
                sa.select(sa.func.count()).select_from(nsips_import_files_table)
            ).scalar_one()
    finally:
        engine.dispose()
    assert count == 0


def test_failed_update_can_be_reprocessed_after_create_arrives(
    care: CareScenario, store_access_db: Path
) -> None:
    """先着 update は failed+HTTP 201 で残り、create 到着後に reprocess で applied になる。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"
    early = care.writer.post(
        url,
        json=_structured_body("U_reproc-001.json", drug_name="ロサルタン錠50mg"),
    )
    assert early.status_code == 201, early.text
    assert early.json()["status"] == "failed"
    failed_ledger_id = early.headers["X-Nsips-Import-File-Id"]

    created = care.writer.post(url, json=_structured_body("A_reproc-001.json"))
    assert created.status_code == 201, created.text
    assert created.json()["status"] == "applied"

    reprocessed = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{failed_ledger_id}/reprocess"
    )
    assert reprocessed.status_code == 200, reprocessed.text
    assert reprocessed.json()["status"] == "applied"
    assert reprocessed.json()["target_event_id"] == created.json()["reception_id"]

    # 適用済み台帳の再処理は 409 で拒否
    again = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{failed_ledger_id}/reprocess"
    )
    assert again.status_code == 409, again.text


def test_ledger_detail_hides_other_tenant_and_denies_unauthorized_user(
    care: CareScenario,
) -> None:
    """台帳閲覧は他法人・別店舗を 404 で隠蔽し、権限なしユーザーを 403 で拒否する。"""
    created = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-import",
        json=_structured_body("A_rbac-001.json"),
    )
    assert created.status_code == 201, created.text
    ledger_id = created.headers["X-Nsips-Import-File-Id"]

    assert (
        care.writer.get(f"{_API}/stores/{care.foreign_store}/nsips-imports/{ledger_id}").status_code
        == 404
    )
    assert (
        care.writer.get(f"{_API}/stores/{care.store_b}/nsips-imports/{ledger_id}").status_code
        == 403
    )

    no_perm_id, _ = _staff(care.admin, "no-ledger-perm")
    with TestClient(care.app, headers={"Origin": "http://testserver"}) as no_perm:
        _login(no_perm, "corp-a", "no-ledger-perm")
        assert (
            no_perm.get(f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_id}").status_code
            == 403
        )
    assert (
        _grant(care.admin, no_perm_id, "medication_history_read", care.store_a).status_code == 200
    )


def test_delete_unlinks_without_physical_deletion(
    care: CareScenario, store_access_db: Path
) -> None:
    """D_ 取消は患者/処方なしで受け付け、CareEvent を物理削除せず論理取消する。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"
    created = care.writer.post(url, json=_structured_body("A_del-001.json"))
    assert created.status_code == 201, created.text
    event_id = created.json()["reception_id"]

    deleted = care.writer.post(url, json={"file_name": "D_del-001.json"})
    assert deleted.status_code == 201, deleted.text
    assert deleted.json()["operation"] == "delete"
    assert deleted.json()["status"] == "applied"

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            event_row = (
                conn.execute(sa.select(care_events_table).where(care_events_table.c.id == event_id))
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    assert event_row["source_receipt_id"] is None


def test_ledger_get_denied_responses_carry_no_store_header(care: CareScenario) -> None:
    """INV-A1 / INV-E1: 台帳閲覧の拒否応答（403 / 404）にも private, no-store を付与する。"""
    created = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-import",
        json=_structured_body("A_nostore-001.json"),
    )
    assert created.status_code == 201, created.text
    ledger_id = created.headers["X-Nsips-Import-File-Id"]

    denied_404 = care.writer.get(f"{_API}/stores/{care.foreign_store}/nsips-imports/{ledger_id}")
    assert denied_404.status_code == 404
    assert denied_404.headers.get("Cache-Control") == "private, no-store"

    denied_403 = care.writer.get(f"{_API}/stores/{care.store_b}/nsips-imports/{ledger_id}")
    assert denied_403.status_code == 403
    assert denied_403.headers.get("Cache-Control") == "private, no-store"


def test_reprocess_endpoint_requires_store_write_and_redacts_raw_without_read(
    care: CareScenario,
) -> None:
    """再処理は write 権限必須で、read 権限なしの場合は raw_payload を空文字で非露出にする。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"
    early = care.writer.post(url, json=_structured_body("U_redact-001.json"))
    assert early.status_code == 201 and early.json()["status"] == "failed"
    failed_id = early.headers["X-Nsips-Import-File-Id"]

    created = care.writer.post(url, json=_structured_body("A_redact-001.json"))
    assert created.status_code == 201 and created.json()["status"] == "applied"

    write_only_id, _ = _staff(care.admin, "reproc-write-only")
    assert (
        _grant(care.admin, write_only_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    with TestClient(care.app, headers={"Origin": "http://testserver"}) as write_only:
        _login(write_only, "corp-a", "reproc-write-only")
        reprocessed = write_only.post(
            f"{_API}/stores/{care.store_a}/nsips-imports/{failed_id}/reprocess"
        )
        assert reprocessed.status_code == 200, reprocessed.text
        assert reprocessed.json()["status"] == "applied"
        assert reprocessed.json()["raw_payload"] == ""


def test_import_authorization_and_concealed_404_across_tenants(care: CareScenario) -> None:
    """INV-A1: POST /nsips-import は他法人店舗・権限外店舗・閲覧のみを 403 で拒否する。"""
    body = _structured_body("A_auth-001.json")
    assert (
        care.writer.post(f"{_API}/stores/{care.foreign_store}/nsips-import", json=body).status_code
        == 403
    )

    store_a_only_id, _ = _staff(care.admin, "nsips-store-a-only")
    assert (
        _grant(care.admin, store_a_only_id, "medication_history_write", care.store_a).status_code
        == 200
    )
    with TestClient(care.app, headers={"Origin": "http://testserver"}) as store_a_only:
        _login(store_a_only, "corp-a", "nsips-store-a-only")
        assert (
            store_a_only.post(f"{_API}/stores/{care.store_b}/nsips-import", json=body).status_code
            == 403
        )

    read_only_id, _ = _staff(care.admin, "nsips-read-only")
    assert (
        _grant(care.admin, read_only_id, "medication_history_read", care.store_a).status_code == 200
    )
    with TestClient(care.app, headers={"Origin": "http://testserver"}) as read_only:
        _login(read_only, "corp-a", "nsips-read-only")
        assert (
            read_only.post(f"{_API}/stores/{care.store_a}/nsips-import", json=body).status_code
            == 403
        )


def test_concurrent_same_key_ingest_is_idempotent(
    care: CareScenario, store_access_db: Path
) -> None:
    """INV-S1: 同一キーの並行送信でも二重台帳・二重受付にならず冪等に完了する。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"
    body = _structured_body("A_concurrent-001.json")

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(care.writer.post, url, json=body) for _ in range(2)]
        first, second = (f.result() for f in futures)

    assert first.status_code == 201 and second.status_code == 201
    assert first.json()["reception_id"] == second.json()["reception_id"]
    assert first.headers["X-Nsips-Import-File-Id"] == second.headers["X-Nsips-Import-File-Id"]

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            ledger_count = conn.execute(
                sa.select(sa.func.count())
                .select_from(nsips_import_files_table)
                .where(nsips_import_files_table.c.file_id == "concurrent-001")
            ).scalar_one()
    finally:
        engine.dispose()
    assert ledger_count == 1


def test_concurrent_different_payload_same_key_returns_one_201_and_one_409(
    care: CareScenario,
) -> None:
    """INV-E1 / INV-S1: 同一キーへ異内容を並行送信すると片方 201・片方 409 になる。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"
    body_a = _structured_body("A_concurrent-diff.json", drug_name="薬剤A")
    body_b = _structured_body("A_concurrent-diff.json", drug_name="薬剤B")

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(care.writer.post, url, json=body_a),
            executor.submit(care.writer.post, url, json=body_b),
        ]
        results = [f.result() for f in futures]

    statuses = sorted(r.status_code for r in results)
    assert statuses == [201, 409], [(r.status_code, r.text) for r in results]


def test_reprocessing_older_failed_update_does_not_overwrite_newer_bulk_update(
    care: CareScenario, store_access_db: Path
) -> None:
    """INV-E4 / INV-S1: 古い failed U_ 再処理で最新 B_ 内容が巻き戻らない。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"

    # 1. U_ 先着失敗（対象なし）
    early_u = care.writer.post(url, json=_structured_body("U_order-001.json", drug_name="古いU薬"))
    assert early_u.status_code == 201 and early_u.json()["status"] == "failed"
    u_ledger_id = early_u.headers["X-Nsips-Import-File-Id"]

    # 2. A_ 登録
    created = care.writer.post(url, json=_structured_body("A_order-001.json", drug_name="初期A薬"))
    assert created.status_code == 201 and created.json()["status"] == "applied"
    event_id = created.json()["reception_id"]

    # 3. B_（一括更新）で最新内容を適用
    bulk_u = care.writer.post(url, json=_structured_body("B_order-001.json", drug_name="最新B薬"))
    assert bulk_u.status_code == 201 and bulk_u.json()["operation"] == "update"
    assert bulk_u.json()["status"] == "applied"

    # 4. 古い U_ 台帳を再処理しても最新 B_ の薬剤名は巻き戻らない
    reprocessed = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{u_ledger_id}/reprocess"
    )
    assert reprocessed.status_code == 200, reprocessed.text

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row = (
                conn.execute(sa.select(care_events_table).where(care_events_table.c.id == event_id))
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    meds = (
        json.loads(row["dispensed_medications"])
        if isinstance(row["dispensed_medications"], str)
        else row["dispensed_medications"]
    )
    assert meds[0]["brand_name"] == "最新B薬"


def test_reprocessing_older_failed_delete_does_not_unlink_newer_event(
    care: CareScenario, store_access_db: Path
) -> None:
    """#1078 AC-01: 先着失敗した古い D_ を後発適用済み A_/B_ の後に再処理しても論理取消されない。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"

    early_d = care.writer.post(url, json={"file_name": "D_guard-del-001.json"})
    assert early_d.status_code == 201 and early_d.json()["status"] == "failed"
    d_ledger_id = early_d.headers["X-Nsips-Import-File-Id"]

    created = care.writer.post(
        url, json=_structured_body("A_guard-del-001.json", drug_name="最新A薬")
    )
    assert created.status_code == 201 and created.json()["status"] == "applied"
    event_id = created.json()["reception_id"]

    reprocessed = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{d_ledger_id}/reprocess"
    )
    assert reprocessed.status_code == 200, reprocessed.text

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            source_receipt_id = conn.execute(
                sa.select(care_events_table.c.source_receipt_id).where(
                    care_events_table.c.id == event_id
                )
            ).scalar_one()
    finally:
        engine.dispose()
    assert source_receipt_id == "guard-del-001"


def test_reprocessing_older_failed_update_does_not_overwrite_dispensing_date_change(
    care: CareScenario, store_access_db: Path
) -> None:
    """#1078 AC-02: 調剤日訂正済みの B_ 後に古い調剤日の U_ を再処理しても巻き戻らない。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"

    early_u = care.writer.post(
        url,
        json=_structured_body(
            "U_guard-date-001.json",
            drug_name="古い7月20日薬",
            dispensing_date="2026-07-20",
        ),
    )
    assert early_u.status_code == 201 and early_u.json()["status"] == "failed"
    u_ledger_id = early_u.headers["X-Nsips-Import-File-Id"]

    created = care.writer.post(
        url,
        json=_structured_body(
            "A_guard-date-001.json",
            drug_name="初期A薬",
            dispensing_date="2026-07-20",
        ),
    )
    assert created.status_code == 201 and created.json()["status"] == "applied"
    event_id = created.json()["reception_id"]

    bulk_u = care.writer.post(
        url,
        json=_structured_body(
            "B_guard-date-001.json",
            drug_name="訂正7月21日B薬",
            dispensing_date="2026-07-21",
        ),
    )
    assert bulk_u.status_code == 201 and bulk_u.json()["status"] == "applied"

    reprocessed = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/{u_ledger_id}/reprocess"
    )
    assert reprocessed.status_code == 200, reprocessed.text

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row = (
                conn.execute(sa.select(care_events_table).where(care_events_table.c.id == event_id))
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    meds = (
        json.loads(row["dispensed_medications"])
        if isinstance(row["dispensed_medications"], str)
        else row["dispensed_medications"]
    )
    assert meds[0]["brand_name"] == "訂正7月21日B薬"


def test_failed_json_resend_preserves_original_payload_and_does_not_reprocess(
    care: CareScenario, store_access_db: Path
) -> None:
    """#1078 AC-03 / #1079 AC-03: 失敗済み JSON 台帳への再送は原本不変で再処理しない。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"

    first_body = _structured_body("U_failed-resend-001.json", drug_name="失敗原本薬")
    first = care.writer.post(url, json=first_body)
    assert first.status_code == 201 and first.json()["status"] == "failed"
    ledger_id = first.headers["X-Nsips-Import-File-Id"]

    created = care.writer.post(
        url, json=_structured_body("A_failed-resend-001.json", drug_name="初期A薬")
    )
    assert created.status_code == 201 and created.json()["status"] == "applied"
    event_id = created.json()["reception_id"]

    # 失敗済み U_ に別内容で再送しても原本は上書きされず再処理もされない
    resend_body = _structured_body("U_failed-resend-001.json", drug_name="再送修正薬")
    resend = care.writer.post(url, json=resend_body)
    assert resend.status_code == 201, resend.text
    assert resend.headers["X-Nsips-Import-File-Id"] == ledger_id
    assert resend.json()["status"] == "failed"

    detail = care.writer.get(f"{_API}/stores/{care.store_a}/nsips-imports/{ledger_id}")
    assert detail.status_code == 200
    assert detail.json()["status"] == "failed"
    assert json.loads(detail.json()["raw_payload"]) == first_body

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row = (
                conn.execute(sa.select(care_events_table).where(care_events_table.c.id == event_id))
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    meds = (
        json.loads(row["dispensed_medications"])
        if isinstance(row["dispensed_medications"], str)
        else row["dispensed_medications"]
    )
    assert meds[0]["brand_name"] == "初期A薬"


def test_reprocessing_older_failed_a_does_not_overwrite_newer_bulk_create(
    care: CareScenario, store_access_db: Path
) -> None:
    """#1078 AC-04: B_ 先着適用後に古い A_ が再処理されても B_ の内容が上書きされない。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"

    # B_ を適用済みにしてから、より古い received_at の A_ 台帳を reprocess する
    bulk_c = care.writer.post(
        url, json=_structured_body("B_guard-ba-001.json", drug_name="先着B薬")
    )
    assert bulk_c.status_code == 201 and bulk_c.json()["status"] == "applied"
    event_id = bulk_c.json()["reception_id"]

    # 古い A_ 失敗台帳を B_ より古い received_at で用意して reprocess する
    engine = create_app_engine(str(store_access_db))
    try:
        with engine.begin() as conn:
            b_row = (
                conn.execute(
                    sa.select(nsips_import_files_table).where(
                        nsips_import_files_table.c.file_id == "guard-ba-001"
                    )
                )
                .mappings()
                .one()
            )
            a_body = _structured_body("A_guard-ba-001.json", drug_name="古いA薬")
            conn.execute(
                nsips_import_files_table.insert().values(
                    id="older-a-ledger-001",
                    tenant_id=b_row["tenant_id"],
                    store_id=b_row["store_id"],
                    file_name="A_guard-ba-001.json",
                    file_id="guard-ba-001",
                    operation="create",
                    status="failed",
                    is_bulk=False,
                    received_at="2020-01-01T00:00:00+00:00",
                    received_at_utc="2020-01-01T00:00:00.000000Z",
                    raw_payload=json.dumps(a_body),
                    target_event_id=None,
                    target_event_ids=[],
                    processed_at="2020-01-01T00:00:01+00:00",
                    failure_reason="一時エラー",
                    recorded_by=b_row["recorded_by"],
                )
            )
    finally:
        engine.dispose()

    reprocessed = care.writer.post(
        f"{_API}/stores/{care.store_a}/nsips-imports/older-a-ledger-001/reprocess"
    )
    assert reprocessed.status_code == 200, reprocessed.text

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row = (
                conn.execute(sa.select(care_events_table).where(care_events_table.c.id == event_id))
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    meds = (
        json.loads(row["dispensed_medications"])
        if isinstance(row["dispensed_medications"], str)
        else row["dispensed_medications"]
    )
    assert meds[0]["brand_name"] == "先着B薬"


def test_update_nsips_import_file_rejects_already_applied_ledger(
    care: CareScenario, store_access_db: Path
) -> None:
    """#1079 AC-02: applied 済み台帳に対する update_nsips_import_file は競合エラーで拒否される。"""
    from app.application.foundation.errors import ApplicationConflictError
    from app.domain.auth.identifiers import TenantId
    from app.domain.nsips.identifiers import NsipsImportFileId
    from app.domain.store.identifiers import StoreId
    from app.infrastructure.persistence.medication_history_repository import (
        SqlAlchemyMedicationHistoryRepository,
    )

    body = _structured_body("A_lock-001.json")
    created = care.writer.post(f"{_API}/stores/{care.store_a}/nsips-import", json=body)
    assert created.status_code == 201 and created.json()["status"] == "applied"
    ledger_id = created.headers["X-Nsips-Import-File-Id"]

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.begin() as conn:
            row = (
                conn.execute(
                    sa.select(nsips_import_files_table).where(
                        nsips_import_files_table.c.id == ledger_id
                    )
                )
                .mappings()
                .one()
            )
            repo = SqlAlchemyMedicationHistoryRepository(conn)
            ledger = repo.get_nsips_import_file(
                TenantId(str(row["tenant_id"])),
                StoreId(str(row["store_id"])),
                NsipsImportFileId(ledger_id),
            )
            assert ledger is not None
            with pytest.raises(ApplicationConflictError):
                repo.update_nsips_import_file(ledger)
    finally:
        engine.dispose()


def test_concurrent_reprocess_allows_only_one_success_and_rejects_other_409(
    care: CareScenario,
) -> None:
    """#1079 AC-01: 同一 failed 台帳への並列 reprocess は片方 200・もう片方 409 となる。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"
    early_u = care.writer.post(url, json=_structured_body("U_race-001.json", drug_name="並列U薬"))
    assert early_u.status_code == 201 and early_u.json()["status"] == "failed"
    u_ledger_id = early_u.headers["X-Nsips-Import-File-Id"]

    created = care.writer.post(url, json=_structured_body("A_race-001.json", drug_name="初期A薬"))
    assert created.status_code == 201 and created.json()["status"] == "applied"

    reprocess_url = f"{_API}/stores/{care.store_a}/nsips-imports/{u_ledger_id}/reprocess"
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(care.writer.post, reprocess_url) for _ in range(2)]
        results = [f.result() for f in futures]

    statuses = sorted(r.status_code for r in results)
    assert statuses == [200, 409], [(r.status_code, r.text) for r in results]


def test_newly_arriving_a_does_not_overwrite_prior_applied_bulk_create(
    care: CareScenario, store_access_db: Path
) -> None:
    """#1078 AC-04: B_ 先着適用後に通常 POST で到着した A_ は B_ の内容を上書きしない。"""
    url = f"{_API}/stores/{care.store_a}/nsips-import"

    bulk_c = care.writer.post(
        url, json=_structured_body("B_arrive-ba-001.json", drug_name="先着B薬")
    )
    assert bulk_c.status_code == 201 and bulk_c.json()["status"] == "applied"
    event_id = bulk_c.json()["reception_id"]

    # B_ より新しい received_at で通常到着する A_（薬剤名が異なる）
    arrived_a = care.writer.post(
        url, json=_structured_body("A_arrive-ba-001.json", drug_name="後着A薬")
    )
    assert arrived_a.status_code == 201, arrived_a.text
    assert arrived_a.json()["status"] == "applied"
    assert arrived_a.json()["reception_id"] == event_id

    engine = create_app_engine(str(store_access_db))
    try:
        with engine.connect() as conn:
            row = (
                conn.execute(sa.select(care_events_table).where(care_events_table.c.id == event_id))
                .mappings()
                .one()
            )
    finally:
        engine.dispose()
    meds = (
        json.loads(row["dispensed_medications"])
        if isinstance(row["dispensed_medications"], str)
        else row["dispensed_medications"]
    )
    assert meds[0]["brand_name"] == "先着B薬"
