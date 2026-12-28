"""NSIPSのCSV取込（v1・固定22列）の構文解析。"""

import csv
import io
from datetime import date, datetime

from app.application.medication_history.reception import (
    CsvRowError,
    NsipsCsvDrugRow,
    NsipsCsvReceipt,
    NsipsCsvValidationError,
    ParsedNsipsCsv,
)
from app.domain.store.value_objects import JAPAN_TIME

CSV_HEADER: tuple[str, ...] = (
    "rececon_patient_id",
    "patient_name",
    "patient_name_kana",
    "birth_date",
    "sex",
    "insurance_symbol",
    "insurance_number",
    "address",
    "receipt_id",
    "received_at",
    "institution_name",
    "department_name",
    "prescriber_name",
    "prescription_date",
    "drug_code",
    "drug_name",
    "dosage",
    "dose_per_time",
    "frequency_per_day",
    "days",
    "dispensed_quantity",
    "dispensed_at",
)

MAX_DATA_ROWS = 1000

_SEX_MAP = {"男": "male", "女": "female", "不明": "unknown", "": "unknown"}

_REQUIRED_FIELDS = (
    "rececon_patient_id",
    "patient_name",
    "patient_name_kana",
    "receipt_id",
    "received_at",
    "insurance_symbol",
    "insurance_number",
    "drug_name",
)


def _parse_date(value: str, *, row: int, column: str, errors: list[CsvRowError]) -> date | None:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        errors.append(
            CsvRowError(row=row, column=column, reason="日付はYYYY-MM-DD形式で指定してください。")
        )
        return None


def _parse_datetime(
    value: str, *, row: int, column: str, errors: list[CsvRowError]
) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        errors.append(
            CsvRowError(row=row, column=column, reason="日時はISO8601形式で指定してください。")
        )
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=JAPAN_TIME)
    return parsed


class DemoNsipsCsvParser:
    """NSIPSのCSV取込（v1・固定22列）の構文解析。"""

    def parse(self, payload: str) -> ParsedNsipsCsv:
        return parse_nsips_csv(payload)


def parse_nsips_csv(payload: str) -> ParsedNsipsCsv:
    """CSV全文を検証し、受付単位に束ねた解析結果を返す。行番号はヘッダー行を1とするレコード番号。"""
    text = payload.lstrip("\ufeff")
    records = [
        record for record in csv.reader(io.StringIO(text)) if any(cell.strip() for cell in record)
    ]
    errors: list[CsvRowError] = []
    if not records:
        raise NsipsCsvValidationError(
            "CSVが空です。",
            row_errors=(CsvRowError(row=1, column="header", reason="ヘッダー行が必要です。"),),
        )
    header = tuple(cell.strip() for cell in records[0])
    if header != CSV_HEADER:
        raise NsipsCsvValidationError(
            "CSVのヘッダー行がv1形式と一致しません。",
            row_errors=(
                CsvRowError(
                    row=1, column="header", reason="ヘッダー行をv1の22列定義に合わせてください。"
                ),
            ),
        )
    data_rows = records[1:]
    if len(data_rows) > MAX_DATA_ROWS:
        raise NsipsCsvValidationError(
            "CSVの行数が上限を超えています。",
            details={"limit": MAX_DATA_ROWS, "row_count": len(data_rows)},
        )

    receipts: dict[str, dict[str, object]] = {}
    order: list[str] = []
    for index, record in enumerate(data_rows, start=2):
        if len(record) != len(CSV_HEADER):
            errors.append(
                CsvRowError(row=index, column="record", reason="列数が22列と一致しません。")
            )
            continue
        cells = {name: cell.strip() for name, cell in zip(CSV_HEADER, record, strict=True)}
        for field in _REQUIRED_FIELDS:
            if not cells[field]:
                errors.append(CsvRowError(row=index, column=field, reason="必須項目が空です。"))
        sex = _SEX_MAP.get(cells["sex"])
        if sex is None:
            errors.append(
                CsvRowError(
                    row=index,
                    column="sex",
                    reason="性別は男・女・不明のいずれかで指定してください。",
                )
            )
        birth_date = _parse_date(cells["birth_date"], row=index, column="birth_date", errors=errors)
        prescription_date = _parse_date(
            cells["prescription_date"], row=index, column="prescription_date", errors=errors
        )
        received_at = _parse_datetime(
            cells["received_at"], row=index, column="received_at", errors=errors
        )
        if any(not cells[field] for field in _REQUIRED_FIELDS):
            continue
        if sex is None or received_at is None:
            continue
        if birth_date is None and cells["birth_date"]:
            continue
        if prescription_date is None and cells["prescription_date"]:
            continue
        receipt_id = cells["receipt_id"]
        group = receipts.get(receipt_id)
        if group is None:
            group = {
                "first_row": index,
                "cells": cells,
                "received_at": received_at,
                "birth_date": birth_date,
                "prescription_date": prescription_date,
                "sex": sex,
                "drugs": [],
            }
            receipts[receipt_id] = group
            order.append(receipt_id)
        else:
            base = group["cells"]
            assert isinstance(base, dict)
            for field in (
                "rececon_patient_id",
                "patient_name",
                "patient_name_kana",
                "insurance_symbol",
                "insurance_number",
            ):
                if base[field] != cells[field]:
                    errors.append(
                        CsvRowError(
                            row=index,
                            column=field,
                            reason="同一受付番号で患者情報が一致しません。",
                        )
                    )
            if group["received_at"] != received_at:
                errors.append(
                    CsvRowError(
                        row=index,
                        column="received_at",
                        reason="同一受付番号で受付日時が一致しません。",
                    )
                )
        drugs = group["drugs"]
        assert isinstance(drugs, list)
        drugs.append(
            NsipsCsvDrugRow(
                drug_code=cells["drug_code"],
                drug_name=cells["drug_name"],
                dosage=cells["dosage"],
                dose_per_time=cells["dose_per_time"],
                frequency_per_day=cells["frequency_per_day"],
                days=cells["days"],
                dispensed_quantity=cells["dispensed_quantity"],
            )
        )

    if errors:
        raise NsipsCsvValidationError("CSVの検証に失敗しました。", row_errors=tuple(errors))

    parsed: list[NsipsCsvReceipt] = []
    for receipt_id in order:
        group = receipts[receipt_id]
        base = group["cells"]
        assert isinstance(base, dict)
        drugs = group["drugs"]
        assert isinstance(drugs, list)
        received_raw = group["received_at"]
        assert isinstance(received_raw, datetime)
        birth_raw = group["birth_date"]
        birth_date = birth_raw if isinstance(birth_raw, date) else None
        prescription_raw = group["prescription_date"]
        prescription_date = prescription_raw if isinstance(prescription_raw, date) else None
        first_row = group["first_row"]
        assert isinstance(first_row, int)
        parsed.append(
            NsipsCsvReceipt(
                receipt_id=receipt_id,
                received_at=received_raw,
                rececon_patient_id=str(base["rececon_patient_id"]),
                patient_name=str(base["patient_name"]),
                patient_name_kana=str(base["patient_name_kana"]),
                birth_date=birth_date,
                sex=str(group["sex"]),
                insurance_symbol=str(base["insurance_symbol"]),
                insurance_number=str(base["insurance_number"]),
                address=str(base["address"]),
                institution_name=str(base["institution_name"]),
                department_name=str(base["department_name"]),
                prescriber_name=str(base["prescriber_name"]),
                prescription_date=prescription_date,
                drugs=tuple(drugs),
                first_row=first_row,
            )
        )
    return ParsedNsipsCsv(receipts=tuple(parsed), row_count=len(data_rows))
