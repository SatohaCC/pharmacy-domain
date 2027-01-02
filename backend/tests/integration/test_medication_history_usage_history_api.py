"""#828 患者詳細フッター「使用薬剤履歴」集約 API の HTTP 統合テスト。"""

from datetime import UTC, date, datetime, timedelta
from typing import cast

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select, update

from app.application.store.contracts import ChangeStoreBusinessStatusInput
from app.infrastructure.persistence.database import (
    care_events_table,
    care_patient_external_ids_table,
    care_patient_profiles_table,
    tenant_audit_logs_table,
)
from tests.integration.test_medication_history_api import _grant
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


def _get_usage_history(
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
            f"{_API}/stores/{store_id}/patients/{patient_ref}/medication-usage-history",
            params=params,
        ),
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
    """構造化薬剤エントリのテストデータ辞書を組み立てる。"""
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


def _snapshot(
    concomitant_medications: list[dict[str, str]],
    *,
    captured_at: str = "2027-01-15T11:10:00+09:00",
) -> dict[str, object]:
    """確定時頭書きスナップショットの永続化 JSON を組み立てる。"""
    return {
        "allergies": [],
        "adverse_reactions": [],
        "concomitant_medications": concomitant_medications,
        "has_ongoing_precaution": False,
        "captured_at": captured_at,
    }


def _insert_usage_event(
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
    clinical_profile_snapshot: dict[str, object] | None = None,
    source_receipt_id: str | None = None,
    nsips_receipt_version: int | None = None,
    version: int | None = None,
) -> None:
    """使用薬剤履歴検証用の受付イベント行を投入する。"""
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
                clinical_profile_snapshot=clinical_profile_snapshot,
                source_receipt_id=source_receipt_id,
                nsips_receipt_version=nsips_receipt_version,
                reference_at_utc=_canonical_utc(reference_iso),
                created_at_utc=_canonical_utc(created_at),
            )
        )


def test_usage_history_aggregates_three_sources_categories_ordering_and_excludes_current_profile(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / AC-02 / INV-D1: 3ソース展開・区分・全文保持・並び順・現在頭書き除外を検証する。"""
    s = detail_scenario
    patient_id = "p-usage-01"
    patient_ref = "pat_828000000001"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="使用薬剤 太郎",
        full_name_kana="シヨウヤクザイ タロウ",
    )
    # 現在の頭書き併用薬を設定（履歴の対象外であり応答に含めない）。
    with _database(s.db_path) as connection:
        connection.execute(
            update(care_patient_profiles_table)
            .where(
                care_patient_profiles_table.c.tenant_id == "corp-a",
                care_patient_profiles_table.c.patient_id == patient_id,
            )
            .values(
                concomitant_medications=[
                    _med(brand_name="現在頭書きのみの併用薬Z", dosage="就寝前", days="継続")
                ]
            )
        )

    # 1. 最新イベント（さくら支店）: 調剤薬2件 + スナップショット2件 + 薬歴併用薬/市販薬/OTC欄4件
    #    別ソース間で同名薬剤（アムロジピン錠5mg）があっても重複排除しない。
    _insert_usage_event(
        s.db_path,
        event_id="ev-u-newest",
        public_ref="cev_828000000010",
        tenant_id="corp-a",
        patient_id=patient_id,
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
        clinical_profile_snapshot=_snapshot(
            [
                _med(
                    brand_name="アムロジピン錠5mg",
                    dosage="朝食後",
                    dose_per_time="1錠",
                    frequency_per_day="1回",
                    days="継続",
                ),
                _med(ingredient_name="メトホルミン"),
            ],
            captured_at="2027-01-15T11:10:00+09:00",
        ),
        draft_entries={
            "SOAP": "通常の服薬指導メモ（非対象キー）",
            "残薬": "5日分残薬あり（非対象キー）",
            "併用薬メモ": "   ",
            "併用薬": "アムロジピン錠5mg、ロキソニン（他院処方）\n備考: 朝食後に併用",
            "市販薬": "バファリンA・胃腸薬を頓服使用",
            "ＯＴＣ相談": "漢方薬と目薬を併用中",
            "併用薬・OTC確認": "市販の風邪薬を昨日から服用",
        },
    )

    # 2 & 3. 同一受付日時（2027-01-15 09:00）の2イベント:
    #    created_at を逆転させても event_ref 昇順（cev_...0001 -> cev_...0002）で安定して並ぶ。
    _insert_usage_event(
        s.db_path,
        event_id="ev-u-tie-b",
        public_ref="cev_828000000002",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.suspended_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T09:00:00+09:00",
        created_at="2027-01-14T01:00:00+00:00",
        confirmed_at="2027-01-15T09:05:00+09:00",
        clinical_profile_snapshot=_snapshot(
            [_med(brand_name="休止店スナップショット併用薬")],
            captured_at="2027-01-15T09:05:00+09:00",
        ),
    )
    _insert_usage_event(
        s.db_path,
        event_id="ev-u-tie-a",
        public_ref="cev_828000000001",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T09:00:00+09:00",
        created_at="2027-01-14T02:00:00+00:00",
        confirmed_at="2027-01-15T09:10:00+09:00",
        dispensed_medications=[
            _med(
                brand_name="カロナール錠200",
                dosage="頓服",
                dose_per_time="2錠",
                frequency_per_day="必要時",
                days="5回分",
            )
        ],
    )

    # 4. 過去日イベント（スナップショット未保存の旧来確定イベント）
    _insert_usage_event(
        s.db_path,
        event_id="ev-u-older",
        public_ref="cev_828000000000",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-10T10:00:00+09:00",
        confirmed_at="2027-01-10T10:15:00+09:00",
        dispensed_medications=[_med(brand_name="旧来確定薬A")],
        clinical_profile_snapshot=None,
    )

    res = _get_usage_history(s.pharmacist, s.store_a, patient_ref)
    assert res.status_code == 200, res.text
    assert res.headers["cache-control"] == "private, no-store"
    body = res.json()
    assert body["patient_ref"] == patient_ref
    assert body["page"] == 1
    assert body["page_size"] == 50
    assert body["has_next"] is False
    assert body["total_count"] == 11

    items = body["items"]
    assert len(items) == 11
    # 現在の頭書き値・非対象薬歴欄は含まれない。
    for excluded_token in (
        "現在頭書きのみの併用薬Z",
        "通常の服薬指導メモ",
        "5日分残薬あり",
    ):
        assert excluded_token not in res.text

    # 最新受付（8項目: 調剤薬2 -> スナップショット2 -> 薬歴欄キー名昇順4）
    newest_items = items[:8]
    assert all(item["event_ref"] == "cev_828000000010" for item in newest_items)
    assert all(item["recorded_date"] == "2027-01-15" for item in newest_items)
    assert all(item["store_name"] == "さくら支店" for item in newest_items)

    # 調剤薬（構造化薬剤: 用量・用法・服用期間あり）
    assert newest_items[0] == {
        "event_ref": "cev_828000000010",
        "recorded_date": "2027-01-15",
        "occurred_at": newest_items[0]["occurred_at"],
        "store_id": s.store_b,
        "store_name": "さくら支店",
        "event_type_name": "処方箋受付",
        "category": "dispensed",
        "source": "dispensed",
        "medication_name": "アムロジピン錠5mg",
        "note_field_name": "",
        "dosage": "朝食後",
        "dose_per_time": "1錠",
        "frequency_per_day": "1回",
        "days": "30日",
    }
    assert newest_items[1]["category"] == "dispensed"
    assert newest_items[1]["medication_name"] == "ロスバスタチン"
    assert newest_items[1]["days"] == "14日"

    # 確定時頭書きスナップショット（薬剤ごとに1行、区分は併用薬、同名調剤薬と重複排除しない）
    assert newest_items[2]["category"] == "concomitant"
    assert newest_items[2]["source"] == "profile_snapshot"
    assert newest_items[2]["medication_name"] == "アムロジピン錠5mg"
    assert newest_items[2]["dosage"] == "朝食後"
    assert newest_items[2]["days"] == "継続"
    assert newest_items[3]["category"] == "concomitant"
    assert newest_items[3]["source"] == "profile_snapshot"
    assert newest_items[3]["medication_name"] == "メトホルミン"
    assert newest_items[3]["dosage"] == ""

    # 確定済み薬歴の併用薬/市販薬/OTC欄（欄ごとに全文1行・分割なし・OTC/併用薬区分）
    note_by_field = {item["note_field_name"]: item for item in newest_items[4:]}
    assert set(note_by_field) == {"併用薬", "市販薬", "ＯＴＣ相談", "併用薬・OTC確認"}
    assert note_by_field["併用薬"]["category"] == "concomitant"
    assert note_by_field["併用薬"]["source"] == "note"
    assert (
        note_by_field["併用薬"]["medication_name"]
        == "アムロジピン錠5mg、ロキソニン（他院処方）\n備考: 朝食後に併用"
    )
    assert note_by_field["市販薬"]["category"] == "otc"
    assert note_by_field["市販薬"]["medication_name"] == "バファリンA・胃腸薬を頓服使用"
    assert note_by_field["ＯＴＣ相談"]["category"] == "otc"
    assert note_by_field["ＯＴＣ相談"]["medication_name"] == "漢方薬と目薬を併用中"
    assert note_by_field["併用薬・OTC確認"]["category"] == "otc"
    assert note_by_field["併用薬・OTC確認"]["medication_name"] == "市販の風邪薬を昨日から服用"

    # 同一受付日時は event_ref 昇順（cev_...0001 -> cev_...0002）、最後に過去日（cev_...0000）
    assert [item["event_ref"] for item in items[8:]] == [
        "cev_828000000001",
        "cev_828000000002",
        "cev_828000000000",
    ]
    assert [item["store_name"] for item in items[8:]] == [
        "さくら本店",
        "休止閲覧店",
        "さくら本店",
    ]
    assert [item["recorded_date"] for item in items[8:]] == [
        "2027-01-15",
        "2027-01-15",
        "2027-01-10",
    ]
    assert items[8]["medication_name"] == "カロナール錠200"
    assert items[9]["medication_name"] == "休止店スナップショット併用薬"
    assert items[9]["category"] == "concomitant"
    assert items[10]["medication_name"] == "旧来確定薬A"


def test_usage_history_excludes_draft_scheduled_future_reopen_pending_and_uses_effective_revisions(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-03 / INV-E3 / INV-E4: 未確定・予定・未来・再確認待ち除外と訂正後有効値を検証する。"""
    s = detail_scenario
    patient_id = "p-usage-excl"
    patient_ref = "pat_828000000002"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="除外 確認子",
        full_name_kana="ジョガイ カクニンコ",
        birth_date="1985-05-05",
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
                        "ref_b": "82800002",
                        "patient_id": patient_id,
                        "created_at": _FIXED_NOW.isoformat(),
                    },
                    {
                        "tenant_id": "corp-a",
                        "store_id": s.store_a,
                        "kind": "rececon",
                        "ref_a": "R-USAGE-EXCL",
                        "ref_b": "",
                        "patient_id": patient_id,
                        "created_at": _FIXED_NOW.isoformat(),
                    },
                ]
            )
        )

    # 1. JST 暦日境界（UTC 15:05 = JST 2027-01-15 00:05）
    _insert_usage_event(
        s.db_path,
        event_id="ev-u-jst-next",
        public_ref="cev_828b00000001",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-14T15:05:00+00:00",
        confirmed_at="2027-01-14T15:10:00+00:00",
        dispensed_medications=[_med(brand_name="境界翌日薬A", days="14日")],
    )
    # 2. JST 暦日境界（UTC 14:55 = JST 2027-01-14 23:55）
    _insert_usage_event(
        s.db_path,
        event_id="ev-u-jst-prev",
        public_ref="cev_828b00000002",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-14T14:55:00+00:00",
        confirmed_at="2027-01-14T14:58:00+00:00",
        dispensed_medications=[_med(brand_name="境界前日薬B", days="7日")],
    )
    # 3. 下書きのみ（未確定）-> 除外
    _insert_usage_event(
        s.db_path,
        event_id="ev-u-draft",
        public_ref="cev_828b00000003",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        draft_entries={"SOAP": "下書き中", "併用薬": "下書き併用薬トークン"},
        confirmed_at=None,
        dispensed_medications=[_med(brand_name="下書き調剤薬C")],
    )
    # 4. 未記載（未確定）-> 除外
    _insert_usage_event(
        s.db_path,
        event_id="ev-u-unstarted",
        public_ref="cev_828b00000004",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:15:00+09:00",
        draft_entries=None,
        confirmed_at=None,
        dispensed_medications=[_med(brand_name="未記載調剤薬D")],
    )
    # 5. 未実施予定のみ -> 除外
    _insert_usage_event(
        s.db_path,
        event_id="ev-u-scheduled",
        public_ref="cev_828b00000005",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        event_type_id="follow_up",
        event_type_name="フォローアップ",
        occurred_at="2027-01-15T11:30:00+09:00",
        scheduled_at="2027-01-15T11:30:00+09:00",
        is_scheduled_only=True,
        dispensed_medications=[_med(brand_name="予定調剤薬E")],
    )
    # 6. 未来日時（基準時刻 JST 12:00:00 より1秒未来、確定済みでも除外）
    _insert_usage_event(
        s.db_path,
        event_id="ev-u-future",
        public_ref="cev_828b00000006",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T12:00:01+09:00",
        confirmed_at="2027-01-15T12:00:01+09:00",
        dispensed_medications=[_med(brand_name="未来調剤薬F")],
        draft_entries={"市販薬": "未来市販薬F"},
    )
    # 7. 確定済み + 確定訂正 + 確定追記 + 未確定訂正（訂正後の有効値のみ表示）
    _insert_usage_event(
        s.db_path,
        event_id="ev-u-revised",
        public_ref="cev_828b00000007",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-13T10:00:00+09:00",
        draft_entries={
            "市販薬": "訂正前旧市販薬トークン",
            "併用薬": "元の併用薬A",
            "併用薬メモ": "訂正で削除される併用薬メモ",
        },
        confirmed_at="2027-01-13T10:30:00+09:00",
    )
    corr_res = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/events/ev-u-revised/revisions",
        json={
            "kind": "correction",
            "entries": {"市販薬": "訂正後最新市販薬", "併用薬メモ": ""},
            "reason": "市販薬記載の訂正",
            "base_version": 3,
        },
    )
    assert corr_res.status_code == 201, corr_res.text
    assert (
        s.pharmacist.post(
            f"{_API}/stores/{s.store_a}/events/ev-u-revised/revisions/{corr_res.json()['id']}/confirm"
        ).status_code
        == 200
    )
    add_res = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/events/ev-u-revised/revisions",
        json={
            "kind": "addendum",
            "entries": {"併用薬": "追記された併用薬B"},
            "reason": "聴取内容の追記",
            "base_version": 3,
        },
    )
    assert add_res.status_code == 201, add_res.text
    assert (
        s.pharmacist.post(
            f"{_API}/stores/{s.store_a}/events/ev-u-revised/revisions/{add_res.json()['id']}/confirm"
        ).status_code
        == 200
    )
    # 未確定の訂正は有効値に含めない。
    unconfirmed_corr = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/events/ev-u-revised/revisions",
        json={
            "kind": "correction",
            "entries": {"市販薬": "未確定訂正市販薬トークン"},
            "reason": "確認前の下書き訂正",
            "base_version": 3,
        },
    )
    assert unconfirmed_corr.status_code == 201, unconfirmed_corr.text

    # 8. NSIPS CSV 上書きによる再確認待ち（reopen_pending=True）-> 再完了前は除外、再完了後は反映
    _insert_usage_event(
        s.db_path,
        event_id="ev-u-reopen",
        public_ref="cev_828b00000008",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-12T10:00:00+09:00",
        confirmed_at="2027-01-12T10:30:00+09:00",
        source_receipt_id="RCPT-USAGE-H",
        nsips_receipt_version=1,
        dispensed_medications=[_med(brand_name="上書き前旧調剤薬H", days="30日")],
    )
    upd_res = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/nsips-import",
        json={
            "file_name": "U_RCPT-USAGE-H.json",
            "patient": {
                "insurance_symbol": "123456",
                "insurance_number": "82800002",
                "name": "除外 確認子",
                "kana": "ジョガイ カクニンコ",
                "date_of_birth": "1985-05-05",
                "sex": "female",
                "address": "東京都",
            },
            "prescription": {
                "institution_name": "テスト病院",
                "department_name": "内科",
                "prescriber_name": "医師 太郎",
                "prescription_date": "2027-01-12",
                "dispensing_date": "2027-01-12",
                "rp_groups": [
                    {
                        "rp_number": 1,
                        "dosage_form_code": "1",
                        "usage_name": "朝食後",
                        "daily_frequency": 1,
                        "dispensing_quantity": 14,
                        "drugs": [
                            {
                                "drug_code": "9999999",
                                "drug_name": "上書き後新調剤薬H",
                                "dosage": "1錠",
                                "dosage_quantity": 14.0,
                                "single_dose_amount": 1.0,
                                "days_supply": 14,
                            }
                        ],
                    }
                ],
            },
            "billing": {"points": []},
        },
    )
    assert upd_res.status_code == 201, upd_res.text
    assert upd_res.json()["status"] == "applied"

    before = _get_usage_history(s.pharmacist, s.store_a, patient_ref)
    assert before.status_code == 200, before.text
    before_body = before.json()
    assert before_body["total_count"] == 4
    assert [(item["event_ref"], item["recorded_date"]) for item in before_body["items"]] == [
        ("cev_828b00000001", "2027-01-15"),
        ("cev_828b00000002", "2027-01-14"),
        ("cev_828b00000007", "2027-01-13"),
        ("cev_828b00000007", "2027-01-13"),
    ]
    revised_notes = {
        item["note_field_name"]: item for item in before_body["items"] if item["source"] == "note"
    }
    assert revised_notes["市販薬"]["medication_name"] == "訂正後最新市販薬"
    assert revised_notes["市販薬"]["category"] == "otc"
    assert revised_notes["併用薬"]["medication_name"] == "元の併用薬A\n追記された併用薬B"
    assert revised_notes["併用薬"]["category"] == "concomitant"
    for excluded_token in (
        "下書き併用薬トークン",
        "下書き調剤薬C",
        "未記載調剤薬D",
        "予定調剤薬E",
        "未来調剤薬F",
        "未来市販薬F",
        "訂正前旧市販薬トークン",
        "訂正で削除される併用薬メモ",
        "未確定訂正市販薬トークン",
        "上書き前旧調剤薬H",
        "上書き後新調剤薬H",
    ):
        assert excluded_token not in before.text

    # 再完了後は上書き後新調剤薬Hのみが反映される。
    recomplete_res = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/events/ev-u-reopen/nsips-recomplete",
        json={"receipt_version": 2, "base_version": 4},
    )
    assert recomplete_res.status_code == 200, recomplete_res.text

    after = _get_usage_history(s.pharmacist, s.store_a, patient_ref)
    assert after.status_code == 200, after.text
    after_body = after.json()
    assert after_body["total_count"] == 5
    assert after_body["items"][-1]["event_ref"] == "cev_828b00000008"
    assert after_body["items"][-1]["medication_name"] == "上書き後新調剤薬H"
    assert "上書き前旧調剤薬H" not in after.text


def test_usage_history_authorization_excludes_ungranted_store_and_conceals_foreign_tenant(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-04 / INV-A1 / INV-X1 / INV-T1: 閲覧権限外店舗の除外と隠蔽404・権限不足403を検証する。"""
    s = detail_scenario
    closed_denied_store = _register_store(s.app, "閉店非公開店", "corp-a")
    assert (
        _grant(s.admin, s.pharmacist_id, "medication_history_read", closed_denied_store).status_code
        == 200
    )
    s.app.state.store_commands.change_business_status(
        closed_denied_store,
        ChangeStoreBusinessStatusInput("closed", effective_date=date(2027, 1, 15)),
    )

    shared_ref = "pat_828000000011"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-u-auth-shared",
        public_ref=shared_ref,
        full_name="横断 認可太郎",
        full_name_kana="オウダン ニンカタロウ",
    )
    # 許可店舗A・Bに計2項目、未付与店舗と閉店非公開店舗にも各1項目（除外対象）
    _insert_usage_event(
        s.db_path,
        event_id="ev-ua-1",
        public_ref="cev_828a00000001",
        tenant_id="corp-a",
        patient_id="p-u-auth-shared",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        confirmed_at="2027-01-15T10:05:00+09:00",
        dispensed_medications=[_med(brand_name="許可A店薬")],
    )
    _insert_usage_event(
        s.db_path,
        event_id="ev-ua-2",
        public_ref="cev_828a00000002",
        tenant_id="corp-a",
        patient_id="p-u-auth-shared",
        store_id=s.store_b,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-14T10:00:00+09:00",
        confirmed_at="2027-01-14T10:05:00+09:00",
        draft_entries={"市販薬": "許可B店市販薬"},
    )
    _insert_usage_event(
        s.db_path,
        event_id="ev-ua-3",
        public_ref="cev_828a00000003",
        tenant_id="corp-a",
        patient_id="p-u-auth-shared",
        store_id=s.ungranted_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T11:00:00+09:00",
        confirmed_at="2027-01-15T11:05:00+09:00",
        dispensed_medications=[_med(brand_name="権限外店舗薬X")],
    )
    _insert_usage_event(
        s.db_path,
        event_id="ev-ua-4",
        public_ref="cev_828a00000004",
        tenant_id="corp-a",
        patient_id="p-u-auth-shared",
        store_id=closed_denied_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T11:30:00+09:00",
        confirmed_at="2027-01-15T11:35:00+09:00",
        dispensed_medications=[_med(brand_name="閉店非公開薬C")],
    )

    # 権限外店舗にのみ記録がある患者 -> 隠蔽 404
    unreadable_only_ref = "pat_828000000012"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-u-unreadable-only",
        public_ref=unreadable_only_ref,
        full_name="秘匿 専有子",
        full_name_kana="ヒトク センユウコ",
    )
    _insert_usage_event(
        s.db_path,
        event_id="ev-ua-hidden",
        public_ref="cev_828a00000005",
        tenant_id="corp-a",
        patient_id="p-u-unreadable-only",
        store_id=s.ungranted_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        confirmed_at="2027-01-15T10:05:00+09:00",
        dispensed_medications=[_med(brand_name="秘匿専用薬Y")],
    )

    # 他法人患者 -> 隠蔽 404
    foreign_ref = "pat_828000000013"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-b",
        patient_id="p-u-foreign",
        public_ref=foreign_ref,
        full_name="他法人 太郎",
        full_name_kana="タホウジン タロウ",
    )
    _insert_usage_event(
        s.db_path,
        event_id="ev-ua-foreign",
        public_ref="cev_828a00000006",
        tenant_id="corp-b",
        patient_id="p-u-foreign",
        store_id=s.foreign_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        confirmed_at="2027-01-15T10:05:00+09:00",
        dispensed_medications=[_med(brand_name="他法人薬F")],
    )

    # 閲覧権限外店舗の記録は結果・総件数・has_next のいずれにも含めない（page_size=2 で境界確認）。
    pharm_res = _get_usage_history(s.pharmacist, s.store_a, shared_ref, page=1, page_size=2)
    assert pharm_res.status_code == 200, pharm_res.text
    pharm_body = pharm_res.json()
    assert pharm_body["total_count"] == 2
    assert pharm_body["has_next"] is False
    assert [item["medication_name"] for item in pharm_body["items"]] == [
        "許可A店薬",
        "許可B店市販薬",
    ]
    assert "権限外店舗薬X" not in pharm_res.text
    assert "閉店非公開薬C" not in pharm_res.text

    # 単一店舗閲覧権限の職員（store_a のみ許可）は store_b の記録を除外する。
    single_res = _get_usage_history(s.read_only_staff, s.store_a, shared_ref, page=1, page_size=1)
    assert single_res.status_code == 200, single_res.text
    single_body = single_res.json()
    assert single_body["total_count"] == 1
    assert single_body["has_next"] is False
    assert [item["medication_name"] for item in single_body["items"]] == ["許可A店薬"]
    assert "許可B店市販薬" not in single_res.text

    # 権限外専有患者・他法人患者・他法人店舗・不存在店舗・不存在患者は隠蔽 404。
    hidden_only = _get_usage_history(s.pharmacist, s.store_a, unreadable_only_ref)
    assert hidden_only.status_code == 404, hidden_only.text
    assert "秘匿専用薬Y" not in hidden_only.text

    foreign_patient = _get_usage_history(s.pharmacist, s.store_a, foreign_ref)
    assert foreign_patient.status_code == 404, foreign_patient.text
    assert "他法人薬F" not in foreign_patient.text

    assert _get_usage_history(s.pharmacist, s.foreign_store, shared_ref).status_code == 404
    assert _get_usage_history(s.pharmacist, "absent-store-id", shared_ref).status_code == 404
    assert _get_usage_history(s.pharmacist, s.store_a, "pat_828fffffffff").status_code == 404

    # 自法人内の権限不足（法人管理者単独・店舗管理者単独・未付与店舗・閉店非公開店舗）は 403。
    assert _get_usage_history(s.admin, s.store_a, shared_ref).status_code == 403
    assert _get_usage_history(s.store_admin, s.store_a, shared_ref).status_code == 403
    assert _get_usage_history(s.pharmacist, s.ungranted_store, shared_ref).status_code == 403
    assert _get_usage_history(s.pharmacist, closed_denied_store, shared_ref).status_code == 403


def test_usage_history_paginates_by_item_up_to_50_and_rejects_over_limit(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-05 / INV-E5 / INV-X1: 項目単位50件ページング・総件数・次ページ判定・422拒否を検証する。"""
    s = detail_scenario
    patient_id = "p-usage-page"
    patient_ref = "pat_828000000020"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="ページ 検証太郎",
        full_name_kana="ページ ケンショウタロウ",
    )

    # 52件の確定済み受付を作成（新しい50受付は各1項目、最古の2受付は各2項目 -> 全54項目）。
    # イベント単位50件打切りでは最古2受付の4項目が欠落するため、項目単位集約の回帰検出を兼ねる。
    base_time = datetime(2027, 1, 15, 2, 0, 0, tzinfo=UTC)
    for index in range(52):
        occurred = base_time - timedelta(hours=index)
        meds = [_med(brand_name=f"履歴薬-{index:02d}-1")]
        if index >= 50:
            meds.append(_med(brand_name=f"履歴薬-{index:02d}-2"))
        _insert_usage_event(
            s.db_path,
            event_id=f"ev-up-{index:02d}",
            public_ref=f"cev_828e{index:08x}",
            tenant_id="corp-a",
            patient_id=patient_id,
            store_id=s.store_a,
            created_by=s.pharmacist_id,
            occurred_at=occurred.isoformat(),
            confirmed_at=(occurred + timedelta(minutes=5)).isoformat(),
            dispensed_medications=meds,
        )

    page1 = _get_usage_history(s.pharmacist, s.store_a, patient_ref)
    assert page1.status_code == 200, page1.text
    body1 = page1.json()
    assert body1["total_count"] == 54
    assert body1["page"] == 1
    assert body1["page_size"] == 50
    assert body1["has_next"] is True
    assert len(body1["items"]) == 50
    assert body1["items"][0]["medication_name"] == "履歴薬-00-1"
    assert body1["items"][-1]["medication_name"] == "履歴薬-49-1"

    page2 = _get_usage_history(s.pharmacist, s.store_a, patient_ref, page=2, page_size=50)
    assert page2.status_code == 200, page2.text
    body2 = page2.json()
    assert body2["total_count"] == 54
    assert body2["page"] == 2
    assert body2["page_size"] == 50
    assert body2["has_next"] is False
    assert [item["medication_name"] for item in body2["items"]] == [
        "履歴薬-50-1",
        "履歴薬-50-2",
        "履歴薬-51-1",
        "履歴薬-51-2",
    ]

    page3 = _get_usage_history(s.pharmacist, s.store_a, patient_ref, page=3, page_size=50)
    assert page3.status_code == 200, page3.text
    body3 = page3.json()
    assert body3["total_count"] == 54
    assert body3["has_next"] is False
    assert body3["items"] == []

    # ページサイズ50超過および範囲外パラメータは422で拒否する。
    assert _get_usage_history(s.pharmacist, s.store_a, patient_ref, page_size=51).status_code == 422
    assert _get_usage_history(s.pharmacist, s.store_a, patient_ref, page_size=0).status_code == 422
    assert _get_usage_history(s.pharmacist, s.store_a, patient_ref, page=0).status_code == 422


def test_usage_history_hides_forbidden_identifiers_and_records_safe_audit_log(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-06 / INV-E6 / INV-T1: 禁止識別子の非露出と監査ログ（機密除外）を検証する。"""
    s = detail_scenario
    internal_patient_id = "internal-secret-usage-828"
    patient_ref = "pat_828000000030"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=internal_patient_id,
        public_ref=patient_ref,
        full_name="監査 秘匿花子",
        full_name_kana="カンサ ヒトクハナコ",
        address="東京都秘匿区8-2-8",
        phone="03-8280-0000",
    )
    with _database(s.db_path) as connection:
        connection.execute(
            care_patient_external_ids_table.insert().values(
                [
                    {
                        "tenant_id": "corp-a",
                        "store_id": s.store_a,
                        "kind": "insurance",
                        "ref_a": "INS-SYM-SECRET-828",
                        "ref_b": "INS-NUM-SECRET-828",
                        "patient_id": internal_patient_id,
                        "created_at": _FIXED_NOW.isoformat(),
                    },
                    {
                        "tenant_id": "corp-a",
                        "store_id": s.store_a,
                        "kind": "rececon",
                        "ref_a": "RECECON-SECRET-828",
                        "ref_b": "",
                        "patient_id": internal_patient_id,
                        "created_at": _FIXED_NOW.isoformat(),
                    },
                ]
            )
        )
    _insert_usage_event(
        s.db_path,
        event_id="ev-secret-internal-id-828",
        public_ref="cev_828c00000001",
        tenant_id="corp-a",
        patient_id=internal_patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        confirmed_at="2027-01-15T10:05:00+09:00",
        dispensed_medications=[_med(brand_name="監査検証調剤薬")],
        clinical_profile_snapshot=_snapshot(
            [_med(brand_name="監査検証スナップショット併用薬")],
            captured_at="2027-01-15T10:05:00+09:00",
        ),
        draft_entries={"市販薬": "監査検証市販薬メモ"},
    )

    res = _get_usage_history(s.pharmacist, s.store_a, patient_ref)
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
    for item in body["items"]:
        assert "event_id" not in item
        assert "patient_id" not in item
    for secret in (
        internal_patient_id,
        "ev-secret-internal-id-828",
        "INS-SYM-SECRET-828",
        "INS-NUM-SECRET-828",
        "RECECON-SECRET-828",
        "東京都秘匿区8-2-8",
        "03-8280-0000",
    ):
        assert secret not in res.text

    with _database(s.db_path) as connection:
        logs = tenant_audit_logs_table
        rows = connection.execute(
            select(logs).where(logs.c.resource_type == "patient_medication_usage_history")
        ).all()
    assert len(rows) == 1
    audit_row = rows[0]
    assert audit_row.operation_type == "read"
    assert audit_row.resource_id == patient_ref
    assert audit_row.store_id == s.store_a
    assert audit_row.patient_id is None
    assert audit_row.outcome == "success"
    assert audit_row.after_summary == {
        "page": 1,
        "page_size": 50,
        "returned_count": 3,
        "total_count": 3,
        "has_next": False,
    }
    for audit_secret in (
        internal_patient_id,
        "ev-secret-internal-id-828",
        "監査 秘匿花子",
        "INS-SYM-SECRET-828",
        "INS-NUM-SECRET-828",
        "RECECON-SECRET-828",
        "東京都秘匿区8-2-8",
        "03-8280-0000",
        "監査検証調剤薬",
        "監査検証スナップショット併用薬",
        "監査検証市販薬メモ",
    ):
        assert audit_secret not in str(audit_row)


def test_footer_settings_accepts_five_items_including_medication_usage_history(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / INV-C1: 既定・法人・店舗・個人フッター設定5項目受理と6項目422拒否を検証する。"""
    s = detail_scenario
    # 既定表示設定に全フッター項目が表示ONで含まれる（remaining_medication 含む）。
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

    five_items = [
        {"key": "timeline", "visible": True},
        {"key": "summary", "visible": True},
        {"key": "inquiry", "visible": True},
        {"key": "prescription_matrix", "visible": True},
        {"key": "medication_usage_history", "visible": False},
    ]
    six_items = [*five_items, {"key": "timeline", "visible": True}]

    # 法人設定: 5項目を受理し6項目は422で拒否する。
    corp_cur = s.admin.get(f"{_API}/settings/corporation")
    assert corp_cur.status_code == 200, corp_cur.text
    corp_saved = s.admin.put(
        f"{_API}/settings/corporation",
        json={
            "version": corp_cur.json()["local"]["version"],
            "checklists": corp_cur.json()["local"]["checklists"],
            "nsips_change_policy": corp_cur.json()["local"]["nsips_change_policy"],
            "footer_display": five_items,
        },
    )
    assert corp_saved.status_code == 200, corp_saved.text
    assert corp_saved.json()["local"]["footer_display"] == five_items
    assert (
        s.admin.put(
            f"{_API}/settings/corporation",
            json={
                "version": corp_saved.json()["local"]["version"],
                "checklists": corp_saved.json()["local"]["checklists"],
                "nsips_change_policy": corp_saved.json()["local"]["nsips_change_policy"],
                "footer_display": six_items,
            },
        ).status_code
        == 422
    )

    # 店舗設定・個人設定: 5項目を受理し6項目は422で拒否する。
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
            "footer_display": five_items,
        },
    )
    assert store_saved.status_code == 200, store_saved.text
    assert store_saved.json()["local"]["footer_display"] == five_items
    assert (
        s.pharmacist.put(
            store_url,
            json={
                "version": store_saved.json()["local"]["version"],
                "checklists": store_saved.json()["local"]["checklists"],
                "nsips_change_policy": store_saved.json()["local"]["nsips_change_policy"],
                "footer_display": six_items,
            },
        ).status_code
        == 422
    )

    personal_url = f"{_API}/settings/personal/footer"
    personal_saved = s.pharmacist.put(personal_url, json={"footer_display": five_items})
    assert personal_saved.status_code == 200, personal_saved.text
    assert personal_saved.json()["footer_display"] == five_items
    assert s.pharmacist.put(personal_url, json={"footer_display": six_items}).status_code == 422


def test_usage_history_returns_medication_summaries_with_count_and_first_last_dates(
    detail_scenario: PatientDetailScenario,
) -> None:
    """薬品・区分ごとの処方回数（受付単位）・初回処方日・最終処方日を返す。"""
    s = detail_scenario
    patient_id = "p-usage-summary"
    patient_ref = "pat_828000000099"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="サマリー 太郎",
        full_name_kana="サマリー タロウ",
    )
    _insert_usage_event(
        s.db_path,
        event_id="ev-sum-01",
        public_ref="cev_828sum000001",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2026-12-05T10:00:00+09:00",
        confirmed_at="2026-12-05T10:10:00+09:00",
        dispensed_medications=[_med(brand_name="アムロジピン錠5mg", days="14日")],
    )
    _insert_usage_event(
        s.db_path,
        event_id="ev-sum-02",
        public_ref="cev_828sum000002",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2026-12-20T10:00:00+09:00",
        confirmed_at="2026-12-20T10:10:00+09:00",
        dispensed_medications=[
            _med(brand_name="アムロジピン錠5mg", days="30日"),
            _med(brand_name="  アムロジピン錠５ｍｇ ", days="7日"),
            _med(brand_name="単回薬B", days="5日"),
        ],
    )

    res = _get_usage_history(s.pharmacist, s.store_a, patient_ref)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["summaries"] == [
        {
            "medication_name": "アムロジピン錠5mg",
            "category": "dispensed",
            "prescription_count": 2,
            "first_prescribed_date": "2026-12-05",
            "last_prescribed_date": "2026-12-20",
        },
        {
            "medication_name": "単回薬B",
            "category": "dispensed",
            "prescription_count": 1,
            "first_prescribed_date": "2026-12-20",
            "last_prescribed_date": "2026-12-20",
        },
    ]
