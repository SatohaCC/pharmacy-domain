"""#827 / #974 患者詳細フッター「過去処方マトリクス」集約 API の HTTP 統合テスト。"""

from datetime import date
from typing import Any, cast

from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import select

from app.application.store.contracts import ChangeStoreBusinessStatusInput
from app.infrastructure.persistence.database import (
    care_events_table,
    care_patient_external_ids_table,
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


def _get_matrix(
    client: TestClient,
    store_id: str,
    patient_ref: str,
    *,
    offset: int | None = None,
) -> Response:
    params = {} if offset is None else {"offset": offset}
    return cast(
        Response,
        client.get(
            f"{_API}/stores/{store_id}/patients/{patient_ref}/prescription-matrix",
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


def test_prescription_matrix_cross_store_ordering_usage_grouping_offset_and_previous_comparison(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01/02/05/08 / INV-T1: 横断集約・右端最新3列・用法グループ・遡行・直前回比較を検証する。"""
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

    # E0（最新）: 2027-01-15 11:00 さくら支店（閲覧権限あり）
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
                dosage="5mg",
                dose_per_time="1錠",
                frequency_per_day="朝食後",
                days="30日",
            ),
            _med(
                generic_name="ロスバスタチン",
                dosage="2.5mg",
                dose_per_time="1錠",
                frequency_per_day="夕食後",
                days="14日",
            ),
        ],
    )
    # E1（同日・別店舗・早い時刻）: 2027-01-15 09:00 さくら本店（全角・空白揺れで同一行へ寄せる）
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
                dosage="5mg",
                dose_per_time="0.5錠",
                frequency_per_day="朝食後",
                days="7日",
            ),
        ],
    )
    # E2（過去日・休止閲覧専用店舗）: 用法が変わった薬剤（就寝前）は別グループ・別行になる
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
                dosage="2.5mg",
                dose_per_time="2錠",
                frequency_per_day="就寝前",
                days="28日",
            ),
        ],
    )
    # E3（最古・E2と同日早い時刻）: 頓服＋就寝前の直前回比較元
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
                ingredient_name="ロスバスタチン",
                dosage="2.5mg",
                dose_per_time="1錠",
                frequency_per_day="就寝前",
                days="14日",
            ),
            _med(
                brand_name="カロナール錠200",
                dosage="200mg",
                dose_per_time="2錠",
                frequency_per_day="頓服",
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
    assert body["offset"] == 0
    assert body["has_older"] is True
    assert body["has_newer"] is False

    # 左から古い順・右端が最新（is_latest=True）、最大3列
    columns = body["columns"]
    assert [col["event_ref"] for col in columns] == [
        "cev_827000000003",
        "cev_827000000002",
        "cev_827000000001",
    ]
    assert [col["prescription_date"] for col in columns] == [
        "2027-01-10",
        "2027-01-15",
        "2027-01-15",
    ]
    assert [col["store_name"] for col in columns] == [
        "休止閲覧店",
        "さくら本店",
        "さくら支店",
    ]
    assert [col["is_latest"] for col in columns] == [False, False, True]

    # 用法・日数グループは朝→夕→就寝前の順、表示窓外の頓服は行に含まれない
    groups = body["groups"]
    assert [group["usage_label"] for group in groups] == [
        "朝食後 30日",
        "朝食後 7日",
        "夕食後 14日",
        "就寝前 28日",
    ]
    assert groups[2] == {
        "usage_label": "夕食後 14日",
        "rows": [
            {
                "medication_name": "ロスバスタチン",
                "cells": [
                    None,
                    None,
                    {
                        "dosage": "2.5mg",
                        "dose_per_time": "1錠",
                        "frequency_per_day": "夕食後",
                        "days": "14日",
                        "previous": None,
                    },
                ],
            }
        ],
    }
    # 日数もグループキーに含めるため、前回と日数が異なる就寝前 28日 は別グループになる
    assert groups[3] == {
        "usage_label": "就寝前 28日",
        "rows": [
            {
                "medication_name": "ロスバスタチン",
                "cells": [
                    {
                        "dosage": "2.5mg",
                        "dose_per_time": "2錠",
                        "frequency_per_day": "就寝前",
                        "days": "28日",
                        "previous": None,
                    },
                    None,
                    None,
                ],
            }
        ],
    }
    assert groups[0] == {
        "usage_label": "朝食後 30日",
        "rows": [
            {
                "medication_name": "アムロジピン錠5mg",
                "cells": [
                    None,
                    None,
                    {
                        "dosage": "5mg",
                        "dose_per_time": "1錠",
                        "frequency_per_day": "朝食後",
                        "days": "30日",
                        "previous": None,
                    },
                ],
            }
        ],
    }
    assert groups[1] == {
        "usage_label": "朝食後 7日",
        "rows": [
            {
                "medication_name": "アムロジピン錠５ｍｇ",
                "cells": [
                    None,
                    {
                        "dosage": "5mg",
                        "dose_per_time": "0.5錠",
                        "frequency_per_day": "朝食後",
                        "days": "7日",
                        "previous": None,
                    },
                    None,
                ],
            }
        ],
    }

    # offset=1: 右端の最新列 E0 を固定し、左2列が1回分過去へ遡る（E3, E2, E0）
    older_res = _get_matrix(s.pharmacist, s.store_a, patient_ref, offset=1)
    assert older_res.status_code == 200, older_res.text
    older_body = older_res.json()
    assert older_body["offset"] == 1
    assert older_body["has_older"] is False
    assert older_body["has_newer"] is True
    assert [col["event_ref"] for col in older_body["columns"]] == [
        "cev_827000000004",
        "cev_827000000003",
        "cev_827000000001",
    ]
    assert [col["is_latest"] for col in older_body["columns"]] == [False, False, True]

    # 日数もグループキーに含めるため、各用法・日数は独立したグループになる
    older_groups = {group["usage_label"]: group["rows"] for group in older_body["groups"]}
    assert set(older_groups) == {
        "朝食後 30日",
        "夕食後 14日",
        "就寝前 14日",
        "就寝前 28日",
        "頓服 5回分",
    }
    assert older_groups["朝食後 30日"][0]["cells"][2]["previous"] is None
    assert older_groups["就寝前 14日"][0]["cells"][0]["previous"] is None
    assert older_groups["就寝前 28日"][0]["cells"][1]["previous"] is None
    assert older_groups["頓服 5回分"][0]["cells"][0]["previous"] is None

    # 反証（INV-T1）: 別の閲覧可能店舗を入口にしても横断集約の結果が一致する。
    via_store_b = _get_matrix(s.pharmacist, s.store_b, patient_ref)
    assert via_store_b.status_code == 200, via_store_b.text
    assert via_store_b.json() == body


def test_prescription_matrix_limits_to_3_columns_with_offset_bounds_and_omits_out_of_window_drugs(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / INV-E5: 最大3列制限・offset 境界クランプ・負値拒否・表示窓外薬剤の除外を検証する。"""
    s = detail_scenario
    patient_ref = "pat_827000000002"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-matrix-5",
        public_ref=patient_ref,
        full_name="上限 検証子",
        full_name_kana="ジョウゲン ケンショウコ",
    )

    # 古い2件は旧薬のみ、新しい3件は現行薬のみを処方する（計5件）。
    for idx in range(5):
        day = 10 + idx
        drug_name = "旧世代薬Z" if idx < 2 else "現行薬A"
        _insert_matrix_event(
            s.db_path,
            event_id=f"ev-m5-{idx:02}",
            public_ref=f"cev_8275{idx:08x}",
            tenant_id="corp-a",
            patient_id="p-matrix-5",
            store_id=s.store_a,
            created_by=s.pharmacist_id,
            occurred_at=f"2027-01-{day:02}T10:00:00+09:00",
            confirmed_at=f"2027-01-{day:02}T10:10:00+09:00",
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
    assert body["total_confirmed_count"] == 5
    assert body["offset"] == 0
    assert body["has_older"] is True
    assert body["has_newer"] is False
    assert len(body["columns"]) == 3
    assert [col["event_ref"] for col in body["columns"]] == [
        f"cev_8275{2:08x}",
        f"cev_8275{3:08x}",
        f"cev_8275{4:08x}",
    ]
    assert "旧世代薬Z" not in res.text

    # 範囲外 offset は最大有効値（5 - 3 = 2）へクランプされる。
    clamped = _get_matrix(s.pharmacist, s.store_a, patient_ref, offset=99)
    assert clamped.status_code == 200, clamped.text
    clamped_body = clamped.json()
    assert clamped_body["offset"] == 2
    assert clamped_body["has_older"] is False
    assert clamped_body["has_newer"] is True
    assert [col["event_ref"] for col in clamped_body["columns"]] == [
        f"cev_8275{0:08x}",
        f"cev_8275{1:08x}",
        f"cev_8275{4:08x}",
    ]
    assert "旧世代薬Z" in clamped.text

    # 負の offset はバリデーションエラー（422）。
    negative = _get_matrix(s.pharmacist, s.store_a, patient_ref, offset=-1)
    assert negative.status_code == 422


def test_prescription_matrix_fewer_than_3_receptions_and_unspecified_usage_group_at_end(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-01 / AC-02: 3回未満の表示列・用法空の「用法未設定」グループ末尾配置を検証する。"""
    s = detail_scenario
    patient_ref = "pat_827000000009"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-matrix-few",
        public_ref=patient_ref,
        full_name="少数 用法子",
        full_name_kana="ショウスウ ヨウホウコ",
    )
    _insert_matrix_event(
        s.db_path,
        event_id="ev-few-01",
        public_ref="cev_827900000001",
        tenant_id="corp-a",
        patient_id="p-matrix-few",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-10T10:00:00+09:00",
        confirmed_at="2027-01-10T10:10:00+09:00",
        dispensed_medications=[
            _med(brand_name="空用法薬B", frequency_per_day="", dose_per_time="1錠", days="7日"),
        ],
    )
    _insert_matrix_event(
        s.db_path,
        event_id="ev-few-02",
        public_ref="cev_827900000002",
        tenant_id="corp-a",
        patient_id="p-matrix-few",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        confirmed_at="2027-01-15T10:10:00+09:00",
        dispensed_medications=[
            _med(
                brand_name="朝食薬A",
                frequency_per_day="朝食後",
                dose_per_time="1錠",
                days="14日",
            ),
            _med(brand_name="空白用法薬C", frequency_per_day="  ", dose_per_time="2錠", days="7日"),
        ],
    )

    res = _get_matrix(s.pharmacist, s.store_a, patient_ref)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total_confirmed_count"] == 2
    assert body["offset"] == 0
    assert body["has_older"] is False
    assert body["has_newer"] is False
    assert [col["event_ref"] for col in body["columns"]] == [
        "cev_827900000001",
        "cev_827900000002",
    ]
    assert [col["is_latest"] for col in body["columns"]] == [False, True]
    assert [group["usage_label"] for group in body["groups"]] == ["朝食後 14日", "用法未設定 7日"]
    # グループ内は薬剤名昇順（投入・初出順は空白用法薬Cが先だが、並びは薬剤名昇順で固定する）。
    assert [row["medication_name"] for row in body["groups"][1]["rows"]] == [
        "空用法薬B",
        "空白用法薬C",
    ]


def test_prescription_matrix_authorization_excludes_ungranted_store_and_conceals_foreign_tenant(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-08 / INV-A1 / INV-X1 / INV-T1: 権限外除外・隠蔽404・権限不足403を検証する。"""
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
        dispensed_medications=[
            _med(brand_name="許可A店薬", frequency_per_day="朝食後", days="14日"),
        ],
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
        dispensed_medications=[
            _med(brand_name="許可B店薬", frequency_per_day="朝食後", days="14日"),
        ],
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
        dispensed_medications=[
            _med(brand_name="権限外店舗薬X", frequency_per_day="朝食後", days="30日"),
        ],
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
        dispensed_medications=[
            _med(brand_name="閉店非公開薬C", frequency_per_day="朝食後", days="10日"),
        ],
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

    # 横断集約: store_a + store_b のみ見え、権限外・閉店非公開は列/行/件数/遡行に含まれない。
    pharm_res = _get_matrix(s.pharmacist, s.store_a, shared_ref)
    assert pharm_res.status_code == 200, pharm_res.text
    pharm_body = pharm_res.json()
    assert pharm_body["total_confirmed_count"] == 2
    assert pharm_body["has_older"] is False
    assert [col["event_ref"] for col in pharm_body["columns"]] == [
        "cev_827a00000002",
        "cev_827a00000001",
    ]
    assert [row["medication_name"] for row in pharm_body["groups"][0]["rows"]] == [
        "許可A店薬",
        "許可B店薬",
    ]
    assert "権限外店舗薬X" not in pharm_res.text
    assert "閉店非公開薬C" not in pharm_res.text

    # offset 指定時にも権限外店舗は漏れない。
    pharm_offset = _get_matrix(s.pharmacist, s.store_a, shared_ref, offset=1)
    assert pharm_offset.status_code == 200, pharm_offset.text
    assert pharm_offset.json()["offset"] == 0
    assert "権限外店舗薬X" not in pharm_offset.text
    assert "閉店非公開薬C" not in pharm_offset.text

    # 単一店舗閲覧権限の職員（store_a のみ許可）は store_b のイベントを除外する。
    single_store_res = _get_matrix(s.read_only_staff, s.store_a, shared_ref)
    assert single_store_res.status_code == 200, single_store_res.text
    single_body = single_store_res.json()
    assert single_body["total_confirmed_count"] == 1
    assert [col["event_ref"] for col in single_body["columns"]] == ["cev_827a00000001"]
    assert [row["medication_name"] for row in single_body["groups"][0]["rows"]] == ["許可A店薬"]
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


def test_prescription_matrix_authorization_offset_pagination_skips_hidden_records_between_visible(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-02/AC-08 / INV-A1 / INV-T1: 可視5件の遡行へ非可視記録が混入しないことを検証する。

    列・行・件数・直前回比較のいずれにも権限外・閉店非公開記録を含めない。
    """
    s = detail_scenario
    patient_ref = "pat_827000000012"
    closed_denied_store = _register_store(s.app, "閉店非公開店2", "corp-a")
    s.app.state.store_commands.change_business_status(
        closed_denied_store,
        ChangeStoreBusinessStatusInput("closed", effective_date=date(2027, 1, 15)),
    )
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-mat-auth-page",
        public_ref=patient_ref,
        full_name="遡行 認可子",
        full_name_kana="ソコウ ニンカコ",
    )

    def insert_visible(
        suffix: str,
        ref_suffix: str,
        store_id: str,
        occurred_at: str,
        meds: list[dict[str, str]],
    ) -> None:
        _insert_matrix_event(
            s.db_path,
            event_id=f"ev-ap-{suffix}",
            public_ref=f"cev_827a1{ref_suffix}",
            tenant_id="corp-a",
            patient_id="p-mat-auth-page",
            store_id=store_id,
            created_by=s.pharmacist_id,
            occurred_at=occurred_at,
            confirmed_at=occurred_at[:11] + "10:10:00+09:00",
            dispensed_medications=meds,
        )

    def common(dose: str, days: str) -> dict[str, str]:
        return _med(
            brand_name="アム薬A",
            dosage="5mg",
            dose_per_time=dose,
            frequency_per_day="朝食後",
            days="14日",
        )

    # 可視 V0（最新）。メト薬Mを先に投入する逆順入力でも行順は薬剤名昇順で固定する。
    insert_visible(
        "00",
        "0000000",
        s.store_a,
        "2027-01-15T10:00:00+09:00",
        [
            _med(
                brand_name="メト薬M",
                dosage="250mg",
                dose_per_time="2錠",
                frequency_per_day="朝食後",
                days="14日",
            ),
            common("5錠", "30日"),
        ],
    )
    # 権限外店舗の記録を可視 V0 と V1 の間へ挟む（同名薬の直前回比較に混入させない）。
    _insert_matrix_event(
        s.db_path,
        event_id="ev-ap-h1",
        public_ref="cev_827a10000001",
        tenant_id="corp-a",
        patient_id="p-mat-auth-page",
        store_id=s.ungranted_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T09:00:00+09:00",
        confirmed_at="2027-01-15T09:10:00+09:00",
        dispensed_medications=[
            common("99錠", "99日"),
            _med(
                brand_name="権限外薬X",
                frequency_per_day="朝食後",
                dose_per_time="9錠",
                days="9日",
            ),
        ],
    )
    insert_visible("02", "0000002", s.store_b, "2027-01-15T08:00:00+09:00", [common("4錠", "28日")])
    # 閲覧不可の閉店店舗の記録を可視 V1 と V2 の間へ挟む。
    _insert_matrix_event(
        s.db_path,
        event_id="ev-ap-h2",
        public_ref="cev_827a10000003",
        tenant_id="corp-a",
        patient_id="p-mat-auth-page",
        store_id=closed_denied_store,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-14T11:00:00+09:00",
        confirmed_at="2027-01-14T11:10:00+09:00",
        dispensed_medications=[
            common("98錠", "98日"),
            _med(
                brand_name="閉店非公開薬C",
                frequency_per_day="朝食後",
                dose_per_time="8錠",
                days="8日",
            ),
        ],
    )
    insert_visible("04", "0000004", s.store_a, "2027-01-14T10:00:00+09:00", [common("3錠", "21日")])
    insert_visible("05", "0000005", s.store_b, "2027-01-13T10:00:00+09:00", [common("2錠", "14日")])
    insert_visible("06", "0000006", s.store_a, "2027-01-12T10:00:00+09:00", [common("1錠", "7日")])

    def previous(dose: str, days: str) -> dict[str, str]:
        return {
            "dosage": "5mg",
            "dose_per_time": dose,
            "frequency_per_day": "朝食後",
            "days": "14日",
        }

    def amlodipine_cells(body: dict[str, Any]) -> list[Any]:
        assert [group["usage_label"] for group in body["groups"]] == ["朝食後 14日"]
        rows = body["groups"][0]["rows"]
        assert [row["medication_name"] for row in rows] == ["アム薬A", "メト薬M"]
        return cast(list[Any], rows[0]["cells"])

    def assert_hidden_absent(res: Response) -> None:
        for token in (
            "cev_827a10000001",
            "cev_827a10000003",
            "権限外薬X",
            "閉店非公開薬C",
            "99錠",
            "98錠",
        ):
            assert token not in res.text

    # offset=0: 可視5件中、右端最新＋左2列。直前回比較は非可視記録を飛ばして可視の直前回を解決する。
    res = _get_matrix(s.pharmacist, s.store_a, patient_ref)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total_confirmed_count"] == 5
    assert body["offset"] == 0
    assert body["has_older"] is True
    assert body["has_newer"] is False
    assert [col["event_ref"] for col in body["columns"]] == [
        "cev_827a10000004",
        "cev_827a10000002",
        "cev_827a10000000",
    ]
    assert [col["store_name"] for col in body["columns"]] == [
        "さくら本店",
        "さくら支店",
        "さくら本店",
    ]
    assert [col["is_latest"] for col in body["columns"]] == [False, False, True]
    cells = amlodipine_cells(body)
    assert [cell["dose_per_time"] for cell in cells] == ["3錠", "4錠", "5錠"]
    assert cells[0]["previous"] == previous("2錠", "14日")
    assert cells[1]["previous"] == previous("3錠", "21日")
    assert cells[2]["previous"] == previous("4錠", "28日")
    met_rows = body["groups"][0]["rows"][1]["cells"]
    assert met_rows[0] is None and met_rows[1] is None
    assert met_rows[2]["dose_per_time"] == "2錠"
    assert met_rows[2]["previous"] is None
    assert_hidden_absent(res)

    # offset=1: 左2列が過去へ遡り、最左列の previous は表示外の可視最古回（1錠）を解決する。
    older = _get_matrix(s.pharmacist, s.store_a, patient_ref, offset=1)
    assert older.status_code == 200, older.text
    older_body = older.json()
    assert older_body["total_confirmed_count"] == 5
    assert older_body["offset"] == 1
    assert older_body["has_older"] is True
    assert older_body["has_newer"] is True
    assert [col["event_ref"] for col in older_body["columns"]] == [
        "cev_827a10000005",
        "cev_827a10000004",
        "cev_827a10000000",
    ]
    older_cells = amlodipine_cells(older_body)
    assert [cell["dose_per_time"] for cell in older_cells] == ["2錠", "3錠", "5錠"]
    assert older_cells[0]["previous"] == previous("1錠", "7日")
    assert older_cells[1]["previous"] == previous("2錠", "14日")
    assert older_cells[2]["previous"] == previous("4錠", "28日")
    assert_hidden_absent(older)

    # offset=2（最大）: 最古回が最左列に現れ、範囲外は最大へクランプされる。
    oldest = _get_matrix(s.pharmacist, s.store_a, patient_ref, offset=2)
    assert oldest.status_code == 200, oldest.text
    oldest_body = oldest.json()
    assert oldest_body["offset"] == 2
    assert oldest_body["has_older"] is False
    assert oldest_body["has_newer"] is True
    assert [col["event_ref"] for col in oldest_body["columns"]] == [
        "cev_827a10000006",
        "cev_827a10000005",
        "cev_827a10000000",
    ]
    oldest_cells = amlodipine_cells(oldest_body)
    assert oldest_cells[0]["previous"] is None
    assert oldest_cells[1]["previous"] == previous("1錠", "7日")
    assert oldest_cells[2]["previous"] == previous("4錠", "28日")
    assert_hidden_absent(oldest)
    clamped = _get_matrix(s.pharmacist, s.store_a, patient_ref, offset=99)
    assert clamped.status_code == 200, clamped.text
    assert clamped.json()["offset"] == 2
    assert_hidden_absent(clamped)

    # 単一店舗（store_a のみ許可）の職員では可視は3件となり、store_b の回も除外される。
    single = _get_matrix(s.read_only_staff, s.store_a, patient_ref)
    assert single.status_code == 200, single.text
    single_body = single.json()
    assert single_body["total_confirmed_count"] == 3
    assert single_body["has_older"] is False
    assert single_body["has_newer"] is False
    assert [col["event_ref"] for col in single_body["columns"]] == [
        "cev_827a10000006",
        "cev_827a10000004",
        "cev_827a10000000",
    ]
    single_cells = amlodipine_cells(single_body)
    assert [cell["dose_per_time"] for cell in single_cells] == ["1錠", "3錠", "5錠"]
    assert single_cells[0]["previous"] is None
    assert single_cells[1]["previous"] == previous("1錠", "7日")
    assert single_cells[2]["previous"] == previous("3錠", "21日")
    assert "4錠" not in single.text
    assert_hidden_absent(single)


def test_prescription_matrix_excludes_draft_scheduled_future_and_fixes_jst_date(
    detail_scenario: PatientDetailScenario,
) -> None:
    """INV-E3 / INV-D1 / INV-T1: 未確定・予定・未来日・訂正前除外と JST 暦日を検証する。"""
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
    upd_res = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/nsips-import",
        json={
            "file_name": "U_RCPT-MAT-H.json",
            "patient": {
                "insurance_symbol": "123456",
                "insurance_number": "82700001",
                "name": "除外 境界子",
                "kana": "ジョガイ キョウカイコ",
                "date_of_birth": "1980-01-01",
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
                                "drug_name": "訂正後上書き薬H",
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

    # 再完了前（reopen_pending=True）は ev-overwrite も除外される。
    before_recomplete = _get_matrix(s.pharmacist, s.store_a, patient_ref)
    assert before_recomplete.status_code == 200, before_recomplete.text
    before_body = before_recomplete.json()
    assert before_body["total_confirmed_count"] == 3
    assert [col["event_ref"] for col in before_body["columns"]] == [
        "cev_827b00000007",
        "cev_827b00000002",
        "cev_827b00000001",
    ]
    assert [col["prescription_date"] for col in before_body["columns"]] == [
        "2027-01-13",
        "2027-01-14",
        "2027-01-15",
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

    # 再完了後は総件数4件となり、offset=1 で上書き後の現在値（訂正後上書き薬H）のみが現れる。
    recomplete_res = s.pharmacist.post(
        f"{_API}/stores/{s.store_a}/events/ev-overwrite/nsips-recomplete",
        json={"receipt_version": 2, "base_version": 4},
    )
    assert recomplete_res.status_code == 200, recomplete_res.text

    after_recomplete = _get_matrix(s.pharmacist, s.store_a, patient_ref, offset=1)
    assert after_recomplete.status_code == 200, after_recomplete.text
    after_body = after_recomplete.json()
    assert after_body["total_confirmed_count"] == 4
    assert [col["event_ref"] for col in after_body["columns"]] == [
        "cev_827b00000008",
        "cev_827b00000007",
        "cev_827b00000001",
    ]
    medication_names = [
        row["medication_name"] for group in after_body["groups"] for row in group["rows"]
    ]
    assert "訂正後上書き薬H" in medication_names
    assert "訂正前旧薬H" not in after_recomplete.text


def test_prescription_matrix_hides_forbidden_identifiers_and_records_safe_audit_log(
    detail_scenario: PatientDetailScenario,
) -> None:
    """INV-E6: 禁止識別子の非露出と監査ログ（種別・対象・結果・機密除外）を検証する。"""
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
        "offset": 0,
        "has_older": False,
        "has_newer": False,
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


def test_prescription_matrix_joins_duplicate_drugs_per_usage_and_splits_different_usages(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-02 / INV-T1: 同一用法×同一薬剤は「 / 」結合し、異用法は別グループ・別行に分離する。"""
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

    # 同一受付に、同一用法の表記揺れ2件と異用法・空用法を混在投入する。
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
                dosage="5mg",
                dose_per_time="1錠",
                frequency_per_day="朝食後",
                days="30日",
            ),
            _med(
                brand_name="  アムロジピン錠５ｍｇ ",
                dosage="5mg",
                dose_per_time="0.5錠",
                frequency_per_day="朝食後",
                days="14日",
            ),
            _med(
                brand_name="あむろじぴん錠５ｍｇ",
                dosage="5mg",
                dose_per_time="2錠",
                frequency_per_day="",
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

    # 同一用法・日数は出現順に結合、別日数・空用法は別グループへ分離される。
    assert [group["usage_label"] for group in body["groups"]] == [
        "朝食後 14日",
        "朝食後 30日",
        "用法未設定",
    ]
    assert body["groups"][0]["rows"] == [
        {
            "medication_name": "アムロジピン錠５ｍｇ",
            "cells": [
                {
                    "dosage": "5mg",
                    "dose_per_time": "0.5錠",
                    "frequency_per_day": "朝食後",
                    "days": "14日",
                    "previous": None,
                }
            ],
        }
    ]
    assert body["groups"][1]["rows"] == [
        {
            "medication_name": "アムロジピン錠5mg",
            "cells": [
                {
                    "dosage": "5mg",
                    "dose_per_time": "1錠",
                    "frequency_per_day": "朝食後",
                    "days": "30日",
                    "previous": None,
                }
            ],
        }
    ]
    assert body["groups"][2]["rows"] == [
        {
            "medication_name": "あむろじぴん錠５ｍｇ",
            "cells": [
                {
                    "dosage": "5mg",
                    "dose_per_time": "2錠",
                    "frequency_per_day": "",
                    "days": "",
                    "previous": None,
                }
            ],
        }
    ]


def test_prescription_matrix_offset_leftmost_previous_comes_from_outside_display_window(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-05 / INV-T1: offset>0 の最左列の previous は表示外の直前回から解決する。"""
    s = detail_scenario
    patient_ref = "pat_827000000010"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-matrix-offprev",
        public_ref=patient_ref,
        full_name="遡行 直前子",
        full_name_kana="ソコウ チョクゼンシ",
    )
    # 時系列 idx0（最古）から idx4（最新）まで同一薬を回ごとに異なる1回量で処方する。
    for idx in range(5):
        day = 10 + idx
        _insert_matrix_event(
            s.db_path,
            event_id=f"ev-op-{idx:02}",
            public_ref=f"cev_827e{idx:08x}",
            tenant_id="corp-a",
            patient_id="p-matrix-offprev",
            store_id=s.store_a,
            created_by=s.pharmacist_id,
            occurred_at=f"2027-01-{day:02}T10:00:00+09:00",
            confirmed_at=f"2027-01-{day:02}T10:10:00+09:00",
            dispensed_medications=[
                _med(
                    brand_name="連続薬A",
                    dosage="5mg",
                    dose_per_time=f"{idx}錠",
                    frequency_per_day="朝食後",
                    days="7日",
                )
            ],
        )

    # offset=1 の表示列は idx1・idx2・idx4。最左 idx1 の previous は表示外の idx0 の値。
    res = _get_matrix(s.pharmacist, s.store_a, patient_ref, offset=1)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total_confirmed_count"] == 5
    assert body["offset"] == 1
    assert [col["event_ref"] for col in body["columns"]] == [
        "cev_827e00000001",
        "cev_827e00000002",
        "cev_827e00000004",
    ]
    assert body["groups"] == [
        {
            "usage_label": "朝食後 7日",
            "rows": [
                {
                    "medication_name": "連続薬A",
                    "cells": [
                        {
                            "dosage": "5mg",
                            "dose_per_time": "1錠",
                            "frequency_per_day": "朝食後",
                            "days": "7日",
                            "previous": {
                                "dosage": "5mg",
                                "dose_per_time": "0錠",
                                "frequency_per_day": "朝食後",
                                "days": "7日",
                            },
                        },
                        {
                            "dosage": "5mg",
                            "dose_per_time": "2錠",
                            "frequency_per_day": "朝食後",
                            "days": "7日",
                            "previous": {
                                "dosage": "5mg",
                                "dose_per_time": "1錠",
                                "frequency_per_day": "朝食後",
                                "days": "7日",
                            },
                        },
                        {
                            "dosage": "5mg",
                            "dose_per_time": "4錠",
                            "frequency_per_day": "朝食後",
                            "days": "7日",
                            "previous": {
                                "dosage": "5mg",
                                "dose_per_time": "3錠",
                                "frequency_per_day": "朝食後",
                                "days": "7日",
                            },
                        },
                    ],
                }
            ],
        }
    ]


def test_prescription_matrix_unspecified_usage_group_is_last_after_tonpuku(
    detail_scenario: PatientDetailScenario,
) -> None:
    """AC-02 / INV-T1: 「用法未設定」は Unicode 順で後になる用法（頓服）より後ろに置く。"""
    s = detail_scenario
    patient_ref = "pat_827000000011"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id="p-matrix-last",
        public_ref=patient_ref,
        full_name="末尾 配置子",
        full_name_kana="マツビ ハイチシ",
    )
    _insert_matrix_event(
        s.db_path,
        event_id="ev-last-01",
        public_ref="cev_827f00000001",
        tenant_id="corp-a",
        patient_id="p-matrix-last",
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        confirmed_at="2027-01-15T10:10:00+09:00",
        dispensed_medications=[
            _med(brand_name="頓服薬A", frequency_per_day="頓服", dose_per_time="1錠", days="5回分"),
            _med(brand_name="空用法薬B", frequency_per_day="", dose_per_time="2錠", days="7日"),
        ],
    )

    res = _get_matrix(s.pharmacist, s.store_a, patient_ref)
    assert res.status_code == 200, res.text
    body = res.json()
    assert [group["usage_label"] for group in body["groups"]] == ["頓服 5回分", "用法未設定 7日"]


def test_prescription_matrix_groups_by_frequency_per_day_and_orders_internal_before_external(
    detail_scenario: PatientDetailScenario,
) -> None:
    """dosage ではなく frequency_per_day でグルーピングし、内服→外用→その他→未設定に並べる。"""
    s = detail_scenario
    patient_id = "p-matrix-route-order"
    patient_ref = "pat_827000000099"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="経路順 確認",
        full_name_kana="ケイロジュン カクニン",
    )
    _insert_matrix_event(
        s.db_path,
        event_id="ev-route-01",
        public_ref="cev_827000000099",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        confirmed_at="2027-01-15T10:10:00+09:00",
        dispensed_medications=[
            _med(
                brand_name="空用法薬Z",
                dosage="10mg",
                dose_per_time="1錠",
                frequency_per_day="",
                days="7日",
            ),
            _med(
                brand_name="その他薬Y",
                dosage="1本",
                dose_per_time="1回",
                frequency_per_day="医師指示通り",
                days="1本",
            ),
            _med(
                brand_name="外用薬X",
                dosage="0.1%",
                dose_per_time="適量",
                frequency_per_day="1日2回塗布",
                days="1本",
            ),
            _med(
                brand_name="インスリン製剤",
                dosage="100単位/mL",
                dose_per_time="10単位",
                frequency_per_day="１日１回就寝前",
                days="1本",
            ),
        ],
    )

    res = _get_matrix(s.pharmacist, s.store_a, patient_ref)
    assert res.status_code == 200, res.text
    body = res.json()
    assert [group["usage_label"] for group in body["groups"]] == [
        "１日１回就寝前 1本",
        "1日2回塗布 1本",
        "医師指示通り 1本",
        "用法未設定 7日",
    ]


def test_prescription_matrix_orders_by_daily_count_and_morning_noon_evening(
    detail_scenario: PatientDetailScenario,
) -> None:
    """1日1回→1日2回→1日3回の順、同一回数内は朝→昼→夕→就寝前の順に並べる。"""
    s = detail_scenario
    patient_id = "p-matrix-daily-timing"
    patient_ref = "pat_827000000098"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="回数順 確認",
        full_name_kana="カイスウジュン カクニン",
    )
    _insert_matrix_event(
        s.db_path,
        event_id="ev-timing-01",
        public_ref="cev_827000000098",
        tenant_id="corp-a",
        patient_id=patient_id,
        store_id=s.store_a,
        created_by=s.pharmacist_id,
        occurred_at="2027-01-15T10:00:00+09:00",
        confirmed_at="2027-01-15T10:10:00+09:00",
        dispensed_medications=[
            _med(brand_name="薬A", frequency_per_day="１日３回毎食後", days="7日"),
            _med(brand_name="薬B", frequency_per_day="１日２回朝夕食後", days="7日"),
            _med(brand_name="薬C", frequency_per_day="１日１回就寝前", days="7日"),
            _med(brand_name="薬D", frequency_per_day="１日１回夕食後", days="7日"),
            _med(brand_name="薬E", frequency_per_day="１日１回昼食後", days="7日"),
            _med(brand_name="薬F", frequency_per_day="１日１回朝食後", days="7日"),
        ],
    )

    res = _get_matrix(s.pharmacist, s.store_a, patient_ref)
    assert res.status_code == 200, res.text
    body = res.json()
    assert [group["usage_label"] for group in body["groups"]] == [
        "１日１回朝食後 7日",
        "１日１回昼食後 7日",
        "１日１回夕食後 7日",
        "１日１回就寝前 7日",
        "１日２回朝夕食後 7日",
        "１日３回毎食後 7日",
    ]


def test_prescription_matrix_pages_progress_and_reclamp_after_visible_count_changes(
    detail_scenario: PatientDetailScenario,
) -> None:
    """#997 AC-01・02・04: 最新列を固定して遡り、可視件数の減少後は補正位置から戻る。"""
    s = detail_scenario
    patient_id = "p-matrix-paging-997"
    patient_ref = "pat_997000000001"
    hidden_drug = "権限外店舗のページング薬"
    _insert_detail_profile(
        s.db_path,
        tenant_id="corp-a",
        patient_id=patient_id,
        public_ref=patient_ref,
        full_name="過去処方 ページング",
        full_name_kana="カコショホウ ページング",
    )

    def insert_reception(
        day: int, store_id: str, *, confirmed: bool = True, drug_name: str = "ページング対象薬"
    ) -> None:
        _insert_matrix_event(
            s.db_path,
            event_id=f"ev-matrix-paging-{day}",
            public_ref=f"cev_997000000{day:03d}",
            tenant_id="corp-a",
            patient_id=patient_id,
            store_id=store_id,
            created_by=s.pharmacist_id,
            occurred_at=f"2027-01-{day:02d}T01:00:00+00:00",
            confirmed_at=f"2027-01-{day:02d}T02:00:00+00:00" if confirmed else None,
            dispensed_medications=[_med(brand_name=drug_name, frequency_per_day="朝食後")],
        )

    def assert_window(
        requested_offset: int,
        *,
        offset: int,
        days: list[int],
        total_count: int,
        has_older: bool,
        has_newer: bool,
    ) -> tuple[int, bool]:
        response = _get_matrix(s.pharmacist, s.store_a, patient_ref, offset=requested_offset)
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["offset"] == offset
        assert body["total_confirmed_count"] == total_count
        assert [column["event_ref"] for column in body["columns"]] == [
            f"cev_997000000{day:03d}" for day in days
        ]
        assert body["has_older"] is has_older
        assert body["has_newer"] is has_newer
        assert "cev_997000000011" not in response.text
        assert hidden_drug not in response.text
        return cast(int, body["offset"]), cast(bool, body["has_older"])

    # 閲覧可能な未確定受付を残し、確定受付が空・3列ぴったり・1件超過の場合を確認する。
    insert_reception(7, s.store_a, confirmed=False)
    insert_reception(11, s.ungranted_store, drug_name=hidden_drug)
    assert_window(0, offset=0, days=[], total_count=0, has_older=False, has_newer=False)

    insert_reception(13, s.store_a)
    insert_reception(12, s.store_a)
    insert_reception(14, s.store_a)
    assert_window(0, offset=0, days=[12, 13, 14], total_count=3, has_older=False, has_newer=False)

    insert_reception(10, s.store_a)
    assert_window(0, offset=0, days=[12, 13, 14], total_count=4, has_older=True, has_newer=False)
    assert_window(1, offset=1, days=[10, 12, 14], total_count=4, has_older=False, has_newer=True)

    # 応答位置から1回ずつ遡り、各窓で左2列の進行と右端の最新列を検証する。
    insert_reception(9, s.store_b)
    requested_offset = 0
    for offset, days in enumerate(([12, 13, 14], [10, 12, 14], [9, 10, 14])):
        response_offset, has_older = assert_window(
            requested_offset,
            offset=offset,
            days=days,
            total_count=5,
            has_older=offset < 2,
            has_newer=offset > 0,
        )
        if has_older:
            requested_offset = response_offset + 1

    # 可視4件に減ると要求2が1へ補正され、その応答位置から最新窓に戻れる。
    revoked = _grant(s.admin, s.pharmacist_id, "medication_history_read", s.store_b, "revoke")
    assert revoked.status_code == 200, revoked.text
    clamped_offset, _ = assert_window(
        requested_offset,
        offset=1,
        days=[10, 12, 14],
        total_count=4,
        has_older=False,
        has_newer=True,
    )
    assert_window(
        clamped_offset - 1,
        offset=0,
        days=[12, 13, 14],
        total_count=4,
        has_older=True,
        has_newer=False,
    )

    insert_reception(8, s.store_a)
    response_offset, _ = assert_window(
        1, offset=1, days=[10, 12, 14], total_count=5, has_older=True, has_newer=True
    )
    assert_window(
        response_offset + 1,
        offset=2,
        days=[8, 10, 14],
        total_count=5,
        has_older=False,
        has_newer=True,
    )
