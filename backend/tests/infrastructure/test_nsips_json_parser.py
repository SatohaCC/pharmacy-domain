"""新構造 NSIPS JSON パーサの単体テスト（AC-01 / AC-02 / INV-T1）。"""

import json
from datetime import date

import pytest

from app.application.foundation.errors import ApplicationValidationError
from app.infrastructure.nsips.json_parser import DefaultNsipsJsonParser

_AS_OF = date(2026, 7, 22)


def _sample_payload() -> dict[str, object]:
    return {
        "file_name": "A_20260722-0001.json",
        "patient": {
            "insurance_symbol": "１２３４",
            "insurance_number": "５６７ ８９０",
            "name": "山田 太郎",
            "kana": "ヤマダ タロウ",
            "date_of_birth": "1980-04-01",
            "sex": "male",
            "address": "東京都千代田区千代田1-1",
            "local_patient_number": "P000123",
        },
        "prescription": {
            "institution_name": "サンプル内科クリニック",
            "department_name": "内科",
            "prescriber_name": "佐藤 花子",
            "prescription_date": "2026-07-22",
            "dispensing_date": "2026-07-22",
            "rp_groups": [
                {
                    "rp_number": 1,
                    "dosage_form_code": "1",
                    "usage_name": "1日3回 毎食後",
                    "dispensing_quantity": 14,
                    "drugs": [
                        {
                            "drug_code": "620000001",
                            "drug_name": "アムロジピン錠5mg",
                            "dosage": "1錠",
                            "days_supply": 14,
                            "info_category": "unknown_value",
                            "uneven_doses": [1.0, 2.0, None, 0.5, 1.5, 9.9],
                        }
                    ],
                }
            ],
        },
        "billing": {
            "points": [
                {
                    "code": "410000010",
                    "name": "調剤基本料1",
                    "points": 45,
                    "category": "base",
                }
            ]
        },
    }


def test_default_nsips_json_parser_parses_and_normalizes_structured_payload() -> None:
    """新構造 JSON を解析し、患者記号/番号正規化・未知 info_category・uneven_doses 切詰を行う。"""
    parsed = DefaultNsipsJsonParser().parse(json.dumps(_sample_payload()), as_of=_AS_OF)

    assert parsed.file_name == "A_20260722-0001.json"
    assert parsed.patient is not None
    assert parsed.patient.insurance_symbol == "1234"
    assert parsed.patient.insurance_number == "567890"
    assert parsed.prescription is not None
    drug = parsed.prescription.rp_groups[0].drugs[0]
    assert drug.info_category == "drug"
    assert drug.uneven_doses == (1.0, 2.0, None, 0.5, 1.5)
    assert parsed.billing is not None
    assert parsed.billing.points[0].category == "base"


def test_default_nsips_json_parser_rejects_legacy_demo_v1_payload() -> None:
    """旧 pharmacy-demo-nsips/v1 JSON は拒否される。"""
    legacy = json.dumps(
        {
            "format": "pharmacy-demo-nsips/v1",
            "receiptId": "demo-001",
            "receivedAt": "2026-07-22T10:00:00+09:00",
        }
    )
    with pytest.raises(ApplicationValidationError):
        DefaultNsipsJsonParser().parse(legacy, as_of=_AS_OF)


def test_default_nsips_json_parser_accepts_delete_payload_without_patient_or_prescription() -> None:
    """delete 用 JSON は patient / prescription なしで解析できる。"""
    parsed = DefaultNsipsJsonParser().parse(
        json.dumps({"file_name": "D_20260722-0001.json"}),
        as_of=_AS_OF,
    )
    assert parsed.file_name == "D_20260722-0001.json"
    assert parsed.patient is None
    assert parsed.prescription is None


def test_default_nsips_json_parser_rejects_duplicate_keys() -> None:
    """重複 JSON キーは形式不正として拒否する。"""
    with pytest.raises(ApplicationValidationError):
        DefaultNsipsJsonParser().parse(
            '{"file_name": "A_1.json", "file_name": "A_2.json"}',
            as_of=_AS_OF,
        )
