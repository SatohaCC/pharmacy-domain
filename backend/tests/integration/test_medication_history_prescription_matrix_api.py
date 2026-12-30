"""#827 患者詳細フッター「過去処方マトリクス」集約 API の HTTP 統合テスト。"""

from datetime import date
from typing import cast

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select

from app.application.store.contracts import ChangeStoreBusinessStatusInput
from app.infrastructure.persistence.database import (
    care_events_table,
    care_patient_external_ids_table,
    tenant_audit_logs_table,
)
from tests.integration.test_medication_history_patient_detail_api import (
    _API,
    _FIXED_NOW,
    PatientDetailScenario,
    _canonical_utc,
    _database,
    _insert_detail_profile,
    _register_store,
)
from tests.integration.test_medication_history_patient_detail_api import (
    detail_scenario as detail_scenario,
)
from tests.integration.test_tenant_store_access_api import store_access_db as store_access_db

_CSV_HEADER = (
    "rececon_patient_id,patient_name,patient_name_kana,birth_date,sex,"
    "insurance_symbol,insurance_number,address,receipt_id,received_at,"
    "institution_name,department_name,prescriber_name,prescription_date,"
    "drug_code,drug_name,dosage,dose_per_time,frequency_per_day,days,"
    "dispensed_quantity,dispensed_at"
)


def _get_matrix(client: TestClient, store_id: str, patient_ref: str) -> Response:
    return cast(
        Response,
        client.get(f"{_API}/stores/{store_id}/patients/{patient_ref}/prescription-matrix"),
    )


def _med(
    *,
    brand_name: str = "",
    generic_name: str = "",
    ingredient_name: str = "",
    dosage: str = "",
    dose_per_time: str = "",
    frequency_per_day: str = "",
    days: str = "",
    drug_code: str = "",
    dispensed_quantity: str = "",
) -> dict[str, str]:
    """調剤薬エントリのテストデータ辞書を組み立てる。"""
    return {
        "brand_name": brand_name,
        "generic_name": generic_name,
        "ingredient_name": ingredient_name,
        "drug_code": drug_code,
        "dosage": dosage,
        "dose_per_time": dose_per_time,
        "frequency_per_day": frequency_per_day,
        "days": days,
        "dispensed_quantity": dispensed_quantity,
    }


def _insert_matrix_event(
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
    reopen_pending: bool = False,
    dispensed_medications: list[dict[str, str]] | None = None,
    source_receipt_id: str | None = None,
    nsips_receipt_version: int | None = None,
    version: int | None = None,
) -> None:
    """過去処方マトリクス検証用の受付イベント行を投入する。"""
    reference_iso = scheduled_at if is_scheduled_only and scheduled_at is not None else occurred_at
    resolved_draft = (
        draft_entries
        if draft_entries is not None
        else ({"SOAP": "確定済み記載"} if confirmed_at is not None else None)
    )
    resolved_version = (
        version
        if version is not None
        else (3 if confirmed_at is not None else (2 if resolved_draft is not None else 1))
    )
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
                version=resolved_version,
                draft_entries=resolved_draft,
                author_id=created_by if resolved_draft is not None else None,
                confirmed_by=(
                    confirmed_by
                    if confirmed_by is not None
                    else (created_by if confirmed_at is not None else None)
                ),
                confirmed_at=confirmed_at,
                scheduled_at=scheduled_at,
                is_scheduled_only=is_scheduled_only,
                reopen_pending=reopen_pending,
                dispensed_medications=dispensed_medications or [],
                source_receipt_id=source_receipt_id,
                nsips_receipt_version=nsips_receipt_version,
                reference_at_utc=_canonical_utc(reference_iso),
                created_at_utc=_canonical_utc(created_at),
            )
        )


def test_prescription_matrix_cross_store_ordering_same_day_split_and_cell_comparison(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / AC-02 / INV-T1: 横断集約・列順・同日分離・行寄せ・セル比較を検証する。"""
    s = detail_scenario
    patient_ref = "pat_827000000001"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-matrix-01",
        public_ref=patient_ref,
        full_name="マトリクス 太郎",
        full_name_kana="マトリクス タロウ",
    )

    # 列1（最新）: 2027-01-15 11:00 さくら支店（閲覧権限あり）
    _insert_matrix_event(
        s.db_path,
        event_id="ev-m-01",
        public_ref="cev_827000000001",
        tenant_id="corp-a",
        patient_id="p-matrix-01",
        store_id=s.store_b,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T11:00:00+09:00",
        confirmed_at="2027-01-15T11:10:00+09:00",
        dispensed_medications=[
            _med(
                brand_name="アムロジピン錠5mg",
                generic_name="アムロジピンベシル酸塩",
                dosage="朝食後",
                dose_per_time="1錠",
                frequency_per_day="1回",
                days="30日",
            ),
            _med(
                generic_name="ロスバスタチン",
                dosage="夕食後",
                dose_per_time="1錠",
                frequency_per_day="1回",
                days="14日",
            ),
        ],
    )
    # 列2（同日・別店舗・早い時刻）: 2027-01-15 09:00 さくら本店（全角・空白揺れで同一行へ寄せる）
    _insert_matrix_event(
        s.db_path,
        event_id="ev-m-02",
        public_ref="cev_827000000002",
        tenant_id="corp-a",
        patient_id="p-matrix-01",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T09:00:00+09:00",
        confirmed_at="2027-01-15T09:15:00+09:00",
        dispensed_medications=[
            _med(
                brand_name="  アムロジピン錠５ｍｇ ",
                dosage="朝食後",
                dose_per_time="0.5錠",
                frequency_per_day="1回",
                days="7日",
            ),
        ],
    )
    # 列3（過去日・休止閲覧専用店舗）: 成分名フォールバックが列1の一般名と同名行に寄る
    _insert_matrix_event(
        s.db_path,
        event_id="ev-m-03",
        public_ref="cev_827000000003",
        tenant_id="corp-a",
        patient_id="p-matrix-01",
        store_id=s.suspended_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-10T10:00:00+09:00",
        confirmed_at="2027-01-10T10:30:00+09:00",
        dispensed_medications=[
            _med(
                ingredient_name="ロスバスタチン",
                dosage="就寝前",
                dose_per_time="2錠",
                frequency_per_day="1回",
                days="28日",
            ),
        ],
    )
    # 列4（列3と同日・同店舗・早い時刻）: 同日複数受付でも列分離する
    _insert_matrix_event(
        s.db_path,
        event_id="ev-m-04",
        public_ref="cev_827000000004",
        tenant_id="corp-a",
        patient_id="p-matrix-01",
        store_id=s.suspended_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-10T08:30:00+09:00",
        confirmed_at="2027-01-10T08:45:00+09:00",
        dispensed_medications=[
            _med(
                brand_name="カロナール錠200",
                dosage="頓服",
                dose_per_time="2錠",
                frequency_per_day="必要時",
                days="5回分",
            ),
        ],
    )

    res = _get_matrix(s.pharmacist, s.store_a, patient_ref)
    assert res.status_code == 200, res.text
    assert res.headers["cache-control"] == "private, no-store"
    body = res.json()
    assert body["patient_ref"] == patient_ref
    assert body["total_confirmed_count"] == 4
    assert body["has_more"] is False

    # 左端最新・同日複数受付/複数店舗の列分離
    columns = body["columns"]
    assert [col["event_ref"] for col in columns] == [
        "cev_827000000001",
        "cev_827000000002",
        "cev_827000000003",
        "cev_827000000004",
    ]
    assert [col["prescription_date"] for col in columns] == [
        "2027-01-15",
        "2027-01-15",
        "2027-01-10",
        "2027-01-10",
    ]
    assert [col["store_name"] for col in columns] == [
        "さくら支店",
        "さくら本店",
        "休止閲覧店",
        "休止閲覧店",
    ]

    # 薬剤名昇順・表示名フォールバックと正規化による行寄せ・用量日数比較・未処方セルは None
    rows = body["rows"]
    assert [row["medication_name"] for row in rows] == [
        "アムロジピン錠5mg",
        "カロナール錠200",
        "ロスバスタチン",
    ]
    assert rows[0]["cells"] == [
        {"dosage": "朝食後", "dose_per_time": "1錠", "frequency_per_day": "1回", "days": "30日"},
        {"dosage": "朝食後", "dose_per_time": "0.5錠", "frequency_per_day": "1回", "days": "7日"},
        None,
        None,
    ]
    assert rows[1]["cells"] == [
        None,
        None,
        None,
        {
            "dosage": "頓服",
            "dose_per_time": "2錠",
            "frequency_per_day": "必要時",
            "days": "5回分",
        },
    ]
    assert rows[2]["cells"] == [
        {"dosage": "夕食後", "dose_per_time": "1錠", "frequency_per_day": "1回", "days": "14日"},
        None,
        {"dosage": "就寝前", "dose_per_time": "2錠", "frequency_per_day": "1回", "days": "28日"},
        None,
    ]

    # 反証（INV-T1）: 別の閲覧可能店舗を入口にしても横断集約の結果が一致する。
    via_store_b = _get_matrix(s.pharmacist, s.store_b, patient_ref)
    assert via_store_b.status_code == 200, via_store_b.text
    assert via_store_b.json() == body


def test_prescription_matrix_limits_to_latest_50_confirmed_receptions_and_omits_older_only_drugs(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / INV-E5: 直近50受付分までの上限と、51件目以前にのみ登場する薬剤の行除外を検証する。"""
    s = detail_scenario
    patient_ref = "pat_827000000002"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-matrix-55",
        public_ref=patient_ref,
        full_name="上限 検証子",
        full_name_kana="ジョウゲン ケンショウコ",
    )

    # 古い5件は旧薬のみ、新しい50件は現行薬のみを処方する。
    for idx in range(55):
        day = 1 + (idx // 10)
        hour = idx % 10
        drug_name = "旧世代薬Z" if idx < 5 else "現行薬A"
        _insert_matrix_event(
            s.db_path,
            event_id=f"ev-m55-{idx:03}",
            public_ref=f"cev_8275{idx:08x}",
            tenant_id="corp-a",
            patient_id="p-matrix-55",
            store_id=s.store_a,
            created_by=s.pharmacist_id,
            occurred_at=f"2027-01-{day:02}T{hour:02}:00:00+09:00",
            confirmed_at=f"2027-01-{day:02}T{hour:02}:10:00+09:00",
            dispensed_medications=[
                _med(
                    brand_name=drug_name,
                    dosage="朝食後",
                    dose_per_time="1錠",
                    frequency_per_day="1回",
                    days="7日",
                )
            ],
        )

    res = _get_matrix(s.pharmacist, s.store_a, patient_ref)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total_confirmed_count"] == 55
    assert body["has_more"] is True
    assert len(body["columns"]) == 50
    assert body["columns"][0]["event_ref"] == f"cev_8275{54:08x}"
    assert body["columns"][-1]["event_ref"] == f"cev_8275{5:08x}"
    assert [row["medication_name"] for row in body["rows"]] == ["現行薬A"]
    assert len(body["rows"][0]["cells"]) == 50
    assert "旧世代薬Z" not in res.text


def test_prescription_matrix_authorization_excludes_ungranted_store_and_conceals_foreign_tenant(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-03 / INV-A1 / INV-X1 / INV-T1: 権限外除外・隠蔽404・権限不足403を検証する。"""
    s = detail_scenario
    shared_ref = "pat_827000000003"
    unreadable_only_ref = "pat_827000000004"
    foreign_ref = "pat_827000000005"

    # 閲覧オプション無効の閉店店舗を追加し、閉鎖店舗の記録も除外されることを検証する。
    closed_denied_store = _register_store(s.app, "閉店非公開店", "corp-a")
    s.app.state.store_commands.change_business_status(
        closed_denied_store,
        ChangeStoreBusinessStatusInput("closed", effective_date=date(2027, 1, 15)),
    )

    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-mat-shared",
        public_ref=shared_ref,
        full_name="共有 患者",
        full_name_kana="キョウユウ カンジャ",
    )
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-mat-unreadable-only",
        public_ref=unreadable_only_ref,
        full_name="権限外 専用",
        full_name_kana="ケンゲンガイ センヨウ",
    )
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-b",
        patient_id="p-mat-foreign",
        public_ref=foreign_ref,
        full_name="他法人 患者",
        full_name_kana="タホウジン カンジャ",
    )

    # 共有患者に許可店舗(A/B)・権限外店舗・閲覧不可閉店店舗の確定イベントを投入
    _insert_matrix_event(
        s.db_path,
        event_id="ev-auth-a",
        public_ref="cev_827a00000001",
        tenant_id="corp-a",
        patient_id="p-mat-shared",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        confirmed_at="2027-01-15T10:10:00+09:00",
        dispensed_medications=[_med(brand_name="許可A店薬", days="14日")],
    )
    _insert_matrix_event(
        s.db_path,
        event_id="ev-auth-b",
        public_ref="cev_827a00000002",
        tenant_id="corp-a",
        patient_id="p-mat-shared",
        store_id=s.store_b,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-14T10:00:00+09:00",
        confirmed_at="2027-01-14T10:10:00+09:00",
        dispensed_medications=[_med(brand_name="許可B店薬", days="7日")],
    )
    _insert_matrix_event(
        s.db_path,
        event_id="ev-auth-ungranted",
        public_ref="cev_827a00000003",
        tenant_id="corp-a",
        patient_id="p-mat-shared",
        store_id=s.ungranted_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T11:00:00+09:00",
        confirmed_at="2027-01-15T11:10:00+09:00",
        dispensed_medications=[_med(brand_name="権限外店舗薬X", days="30日")],
    )
    _insert_matrix_event(
        s.db_path,
        event_id="ev-auth-closed",
        public_ref="cev_827a00000004",
        tenant_id="corp-a",
        patient_id="p-mat-shared",
        store_id=closed_denied_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T11:30:00+09:00",
        confirmed_at="2027-01-15T11:35:00+09:00",
        dispensed_medications=[_med(brand_name="閉店非公開薬C", days="10日")],
    )
    # 権限外店舗専有患者
    _insert_matrix_event(
        s.db_path,
        event_id="ev-auth-only-hidden",
        public_ref="cev_827a00000005",
        tenant_id="corp-a",
        patient_id="p-mat-unreadable-only",
        store_id=s.ungranted_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T09:00:00+09:00",
        confirmed_at="2027-01-15T09:10:00+09:00",
        dispensed_medications=[_med(brand_name="秘匿専用薬Y", days="14日")],
    )
    # 他法人患者
    _insert_matrix_event(
        s.db_path,
        event_id="ev-auth-foreign",
        public_ref="cev_827a00000006",
        tenant_id="corp-b",
        patient_id="p-mat-foreign",
        store_id=s.foreign_store,
        created_by="admin-corp-b",
        occurred_at="2027-01-15T10:00:00+09:00",
        confirmed_at="2027-01-15T10:10:00+09:00",
        dispensed_medications=[_med(brand_name="他法人薬F", days="14日")],
    )

    # 横断集約: 薬剤師は store_a + store_b のみ見え、権限外・閉店非公開は列/行/件数に含まれない。
    pharm_res = _get_matrix(s.pharmacist, s.store_a, shared_ref)
    assert pharm_res.status_code == 200, pharm_res.text
    pharm_body = pharm_res.json()
    assert pharm_body["total_confirmed_count"] == 2
    assert [col["event_ref"] for col in pharm_body["columns"]] == [
        "cev_827a00000001",
        "cev_827a00000002",
    ]
    assert [row["medication_name"] for row in pharm_body["rows"]] == ["許可A店薬", "許可B店薬"]
    assert "権限外店舗薬X" not in pharm_res.text
    assert "閉店非公開薬C" not in pharm_res.text

    # 単一店舗閲覧権限の職員（store_a のみ許可）は store_b のイベントを除外する。
    single_store_res = _get_matrix(s.read_only_staff, s.store_a, shared_ref)
    assert single_store_res.status_code == 200, single_store_res.text
    single_body = single_store_res.json()
    assert single_body["total_confirmed_count"] == 1
    assert [col["event_ref"] for col in single_body["columns"]] == ["cev_827a00000001"]
    assert [row["medication_name"] for row in single_body["rows"]] == ["許可A店薬"]
    assert "許可B店薬" not in single_store_res.text

    # 権限外店舗専有患者・他法人患者・他法人店舗・不存在店舗はすべて隠蔽 404。
    hidden_only = _get_matrix(s.pharmacist, s.store_a, unreadable_only_ref)
    assert hidden_only.status_code == 404, hidden_only.text
    assert "秘匿専用薬Y" not in hidden_only.text

    foreign_patient = _get_matrix(s.pharmacist, s.store_a, foreign_ref)
    assert foreign_patient.status_code == 404, foreign_patient.text
    assert "他法人薬F" not in foreign_patient.text

    assert _get_matrix(s.pharmacist, s.foreign_store, shared_ref).status_code == 404
    assert _get_matrix(s.pharmacist, "absent-store-id", shared_ref).status_code == 404

    # 自法人の権限不足（法人管理者単独・店舗管理者単独・未付与店舗・閉店非公開店舗）は 403。
    assert _get_matrix(s.admin, s.store_a, shared_ref).status_code == 403
    assert _get_matrix(s.store_admin, s.store_a, shared_ref).status_code == 403
    assert _get_matrix(s.pharmacist, s.ungranted_store, shared_ref).status_code == 403
    assert _get_matrix(s.pharmacist, closed_denied_store, shared_ref).status_code == 403


def test_prescription_matrix_excludes_draft_scheduled_future_and_fixes_jst_date(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-04 / INV-E3 / INV-D1 / INV-T1: 未確定・予定・未来日・訂正前除外と JST 暦日を検証する。"""
    s = detail_scenario
    patient_ref = "pat_827000000006"
    patient_id = "p-mat-excl"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="除外 境界子",
        full_name_kana="ジョガイ キョウカイコ",
        birth_date="1980-01-01",
        sex="female",
    )
    with _database(s.db_path) as connection:
        connection.execute(
            care_patient_external_ids_table.insert().values(
                [
                    {
                        "tenant_id": "corp-a",
                        "store_id": s.store_a,
                        "kind": "insurance",
                        "ref_a": "123456",
                        "ref_b": "82700001",
                        "patient_id": patient_id,
                        "created_at": _FIXED_NOW.isoformat(),
                    },
                    {
                        "tenant_id": "corp-a",
                        "store_id": s.store_a,
                        "kind": "rececon",
                        "ref_a": "R-MAT-EXCL",
                        "ref_b": "",
                        "patient_id": patient_id,
                        "created_at": _FIXED_NOW.isoformat(),
                    },
                ]
            )
        )

    # 1. JST 暦日境界（UTC 15:05 = JST 翌日 00:05 → 2027-01-15）
    _insert_matrix_event(
        s.db_path,
        event_id="ev-jst-after",
        public_ref="cev_827b00000001",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-14T15:05:00+00:00",
        confirmed_at="2027-01-14T15:10:00+00:00",
        dispensed_medications=[_med(brand_name="境界翌日薬A", days="14日")],
    )
    # 2. JST 暦日境界（UTC 14:55 = JST 当日 23:55 → 2027-01-14）
    _insert_matrix_event(
        s.db_path,
        event_id="ev-jst-before",
        public_ref="cev_827b00000002",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-14T14:55:00+00:00",
        confirmed_at="2027-01-14T14:58:00+00:00",
        dispensed_medications=[_med(brand_name="境界前日薬B", days="7日")],
    )
    # 3. 下書きのみ（未確定）→ 除外
    _insert_matrix_event(
        s.db_path,
        event_id="ev-draft-only",
        public_ref="cev_827b00000003",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        draft_entries={"SOAP": "下書き中"},
        confirmed_at=None,
        dispensed_medications=[_med(brand_name="下書き薬C", days="14日")],
    )
    # 4. 未記載（下書きなし・未確定）→ 除外
    _insert_matrix_event(
        s.db_path,
        event_id="ev-unstarted",
        public_ref="cev_827b00000004",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:30:00+09:00",
        draft_entries=None,
        confirmed_at=None,
        dispensed_medications=[_med(brand_name="未記載薬D", days="14日")],
    )
    # 5. 予定のみ → 除外
    _insert_matrix_event(
        s.db_path,
        event_id="ev-scheduled",
        public_ref="cev_827b00000005",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        event_type_id="follow_up",
        event_type_name="フォローアップ",
        occurred_at="2027-01-15T11:30:00+09:00",
        scheduled_at="2027-01-15T11:30:00+09:00",
        is_scheduled_only=True,
        dispensed_medications=[_med(brand_name="予定薬E", days="14日")],
    )
    # 6. 未来日時（基準時刻 JST 12:00:00 より1秒未来、確定済みでも除外）
    _insert_matrix_event(
        s.db_path,
        event_id="ev-future",
        public_ref="cev_827b00000006",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T12:00:01+09:00",
        confirmed_at="2027-01-15T12:00:01+09:00",
        dispensed_medications=[_med(brand_name="未来薬F", days="14日")],
    )
    # 7. 確定済み＋訂正履歴（MedicationRevision）あり → 1列のみ出力し訂正前履歴を含めない
    _insert_matrix_event(
        s.db_path,
        event_id="ev-revised",
        public_ref="cev_827b00000007",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-13T10:00:00+09:00",
        draft_entries={"SOAP": "訂正前旧記載トークン"},
        confirmed_at="2027-01-13T10:30:00+09:00",
        dispensed_medications=[_med(brand_name="訂正済薬G", days="21日")],
    )
    rev_created = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/events/ev-revised/revisions",
        json={
            "kind": "correction",
            "entries": {"SOAP": "訂正後の最新記載"},
            "reason": "用法記載の訂正",
            "base_version": 3,
        },
    )
    assert rev_created.status_code == 201, rev_created.text
    rev_id = rev_created.json()["id"]
    rev_confirmed = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/events/ev-revised/revisions/{rev_id}/confirm",
    )
    assert rev_confirmed.status_code == 200, rev_confirmed.text

    # 8. 確定済みイベントを NSIPS CSV で処方上書き（旧薬→新薬、reopen_pending=True になる）
    _insert_matrix_event(
        s.db_path,
        event_id="ev-overwrite",
        public_ref="cev_827b00000008",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-12T10:00:00+09:00",
        confirmed_at="2027-01-12T10:30:00+09:00",
        source_receipt_id="RCPT-MAT-H",
        nsips_receipt_version=1,
        dispensed_medications=[_med(brand_name="訂正前旧薬H", days="30日")],
    )
    csv_row = (
        "R-MAT-EXCL,除外 境界子,ジョガイ キョウカイコ,1980-01-01,女,"
        "123456,82700001,東京都,RCPT-MAT-H,2027-01-12T10:00:00+09:00,"
        "テスト病院,内科,医師 太郎,2027-01-12,"
        "9999999,訂正後上書き薬H,朝食後,1錠,1回,14日,14,2027-01-12"
    )
    csv_res = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/nsips-csv-import",
        json={"payload": f"{_CSV_HEADER}\n{csv_row}\n"},
    )
    assert csv_res.status_code == 200, csv_res.text
    assert csv_res.json()["results"][0]["applied"] == "overwrote"

    # 再完了前（reopen_pending=True）は ev-overwrite も除外される。
    before_recomplete = _get_matrix(s.pharmacist, s.store_a, patient_ref)
    assert before_recomplete.status_code == 200, before_recomplete.text
    before_body = before_recomplete.json()
    assert before_body["total_confirmed_count"] == 3
    assert [col["event_ref"] for col in before_body["columns"]] == [
        "cev_827b00000001",
        "cev_827b00000002",
        "cev_827b00000007",
    ]
    assert [col["prescription_date"] for col in before_body["columns"]] == [
        "2027-01-15",
        "2027-01-14",
        "2027-01-13",
    ]
    for excluded_token in (
        "下書き薬C",
        "未記載薬D",
        "予定薬E",
        "未来薬F",
        "訂正前旧記載トークン",
        "訂正前旧薬H",
        "訂正後上書き薬H",
    ):
        assert excluded_token not in before_recomplete.text

    # 再完了後は上書き後の現在値（訂正後上書き薬H）のみが1列として現れ、旧薬は現れない。
    recomplete_res = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/events/ev-overwrite/nsips-recomplete",
        json={"receipt_version": 2, "base_version": 4},
    )
    assert recomplete_res.status_code == 200, recomplete_res.text

    after_recomplete = _get_matrix(s.pharmacist, s.store_a, patient_ref)
    assert after_recomplete.status_code == 200, after_recomplete.text
    after_body = after_recomplete.json()
    assert after_body["total_confirmed_count"] == 4
    assert [col["event_ref"] for col in after_body["columns"]] == [
        "cev_827b00000001",
        "cev_827b00000002",
        "cev_827b00000007",
        "cev_827b00000008",
    ]
    assert "訂正後上書き薬H" in [row["medication_name"] for row in after_body["rows"]]
    assert "訂正前旧薬H" not in after_recomplete.text


def test_prescription_matrix_hides_forbidden_identifiers_and_records_safe_audit_log(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-05 / INV-E6: 禁止識別子の非露出と監査ログ（種別・対象・結果・機密除外）を検証する。"""
    s = detail_scenario
    internal_patient_id = "internal-secret-matrix-01"
    patient_ref = "pat_827000000007"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=internal_patient_id,
        public_ref=patient_ref,
        full_name="監査 秘匿太郎",
        full_name_kana="カンサ ヒトクタロウ",
        address="東京都秘匿区9-9-9",
        phone="03-9999-0000",
    )
    with _database(s.db_path) as connection:
        connection.execute(
            care_patient_external_ids_table.insert().values(
                [
                    {
                        "tenant_id": "corp-a",
                        "store_id": s.store_a,
                        "kind": "insurance",
                        "ref_a": "INS-SYM-SECRET",
                        "ref_b": "INS-NUM-SECRET",
                        "patient_id": internal_patient_id,
                        "created_at": _FIXED_NOW.isoformat(),
                    },
                    {
                        "tenant_id": "corp-a",
                        "store_id": s.store_a,
                        "kind": "rececon",
                        "ref_a": "RECECON-SECRET-827",
                        "ref_b": "",
                        "patient_id": internal_patient_id,
                        "created_at": _FIXED_NOW.isoformat(),
                    },
                ]
            )
        )
    _insert_matrix_event(
        s.db_path,
        event_id="ev-audit-1",
        public_ref="cev_827c00000001",
        tenant_id="corp-a",
        patient_id=internal_patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        confirmed_at="2027-01-15T10:05:00+09:00",
        dispensed_medications=[
            _med(
                brand_name="監査検証薬",
                dosage="毎食後",
                dose_per_time="1錠",
                frequency_per_day="3回",
                days="7日",
            )
        ],
    )

    res = _get_matrix(s.pharmacist, s.store_a, patient_ref)
    assert res.status_code == 200, res.text
    body = res.json()
    for forbidden_key in (
        "patient_id",
        "rececon_patient_id",
        "clinical_profile_number",
        "insurance_number",
        "external_patient_number",
    ):
        assert forbidden_key not in body
    for secret in (
        internal_patient_id,
        "INS-SYM-SECRET",
        "INS-NUM-SECRET",
        "RECECON-SECRET-827",
        "東京都秘匿区9-9-9",
        "03-9999-0000",
    ):
        assert secret not in res.text

    # 監査ログに種別・対象(public_ref)・結果・件数のみ記録され、機密値を含まない。
    with _database(s.db_path) as connection:
        logs = tenant_audit_logs_table
        rows = connection.execute(
            select(logs).where(logs.c.resource_type == "patient_prescription_matrix")
        ).all()
    assert len(rows) == 1
    audit_row = rows[0]
    assert audit_row.operation_type == "read"
    assert audit_row.resource_id == patient_ref
    assert audit_row.store_id == s.store_a
    assert audit_row.patient_id is None
    assert audit_row.outcome == "success"
    assert audit_row.after_summary == {
        "column_count": 1,
        "row_count": 1,
        "total_confirmed_count": 1,
        "has_more": False,
    }
    for audit_secret in (
        internal_patient_id,
        "監査 秘匿太郎",
        "INS-SYM-SECRET",
        "INS-NUM-SECRET",
        "RECECON-SECRET-827",
        "東京都秘匿区9-9-9",
        "03-9999-0000",
        "監査検証薬",
    ):
        assert audit_secret not in str(audit_row)


def test_prescription_matrix_joins_duplicate_drugs_within_same_reception_in_appearance_order(
    detail_scenario: PatientDetailScenario,
) -> None:
    """設計メモ (c) / INV-T1: 同一受付内の同一行キー薬剤を「 / 」で結合し空値を除く。"""
    s = detail_scenario
    patient_ref = "pat_827000000008"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-mat-dupcell",
        public_ref=patient_ref,
        full_name="重複 明細子",
        full_name_kana="チョウフク メイサイコ",
    )

    # 同一受付に、正規化で同一行キーになる表記差異の薬剤を出現順に3件投入する。
    # 2件目は全角英数字と前後空白、3件目はひらがな表記で、いずれも1件目と同一キーに寄る。
    _insert_matrix_event(
        s.db_path,
        event_id="ev-dup-01",
        public_ref="cev_827d00000001",
        tenant_id="corp-a",
        patient_id="p-mat-dupcell",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        confirmed_at="2027-01-15T10:05:00+09:00",
        dispensed_medications=[
            _med(
                brand_name="アムロジピン錠5mg",
                dosage="朝食後",
                dose_per_time="1錠",
                frequency_per_day="1回",
                days="30日",
            ),
            _med(
                brand_name="  アムロジピン錠５ｍｇ ",
                dosage="夕食後",
                dose_per_time="0.5錠",
                frequency_per_day="",
                days="14日",
            ),
            _med(
                brand_name="あむろじぴん錠５ｍｇ",
                dosage="",
                dose_per_time="2錠",
                frequency_per_day="2回",
                days="",
            ),
        ],
    )

    res = _get_matrix(s.pharmacist, s.store_a, patient_ref)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["patient_ref"] == patient_ref
    assert body["total_confirmed_count"] == 1
    assert [col["event_ref"] for col in body["columns"]] == ["cev_827d00000001"]

    # 代表名は最初に現れた1件目の表示名となり、セルは出現順に結合され空フィールドは除かれる。
    assert [row["medication_name"] for row in body["rows"]] == ["アムロジピン錠5mg"]
    assert body["rows"][0]["cells"] == [
        {
            "dosage": "朝食後 / 夕食後",
            "dose_per_time": "1錠 / 0.5錠 / 2錠",
            "frequency_per_day": "1回 / 2回",
            "days": "30日 / 14日",
        }
    ]
