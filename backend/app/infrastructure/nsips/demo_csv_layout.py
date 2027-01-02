"""検証・デモ・E2E 専用の仮 NSIPS CSV レイアウト（21 列）。

実ベンダーの NSIPS CSV 列仕様は契約後でないと判明しないため、
本モジュールは検証・デモ・E2E 用の独自 21 列レイアウトとして明示的に分離する。
実フォーマット確定後は ``NsipsCsvLayout`` を追加し差し替える。
"""

from datetime import date, datetime

from app.application.nsips.reception import (
    CsvRowError,
    NsipsCsvDrugRow,
    NsipsCsvReceipt,
    NsipsCsvValidationError,
    ParsedNsipsCsv,
)
from app.infrastructure.nsips.csv_parser import NsipsCsvLayout

_EXPECTED_COLUMNS = 21
_ALLOWED_SEX = frozenset({"male", "female", "unknown"})


def parse_demo_csv_rows(records: list[list[str]]) -> ParsedNsipsCsv:
    """検証用 21 列 CSV（ヘッダー行あり）を ``ParsedNsipsCsv`` へ変換する。"""
    data_rows = records[1:]
    grouped: dict[str, list[tuple[int, list[str]]]] = {}
    errors: list[CsvRowError] = []

    for row_no, cols in enumerate(data_rows, start=2):
        rececon_patient_id = cols[0].strip()
        patient_name = cols[1].strip()
        birth_raw = cols[3].strip()
        sex = cols[4].strip()
        insurance_number = cols[6].strip()
        receipt_id = cols[8].strip()
        received_at_raw = cols[9].strip()
        prescription_date_raw = cols[13].strip()
        drug_name = cols[15].strip()

        row_invalid = False
        if not receipt_id:
            errors.append(
                CsvRowError(row=row_no, column="receipt_id", reason="受付番号は必須です。")
            )
            row_invalid = True
        if not patient_name:
            errors.append(
                CsvRowError(row=row_no, column="patient_name", reason="患者氏名は必須です。")
            )
            row_invalid = True
        if not insurance_number:
            errors.append(
                CsvRowError(row=row_no, column="insurance_number", reason="保険番号は必須です。")
            )
            row_invalid = True
        if sex not in _ALLOWED_SEX:
            errors.append(
                CsvRowError(
                    row=row_no,
                    column="sex",
                    reason="性別は male / female / unknown のいずれかで指定してください。",
                )
            )
            row_invalid = True
        if not drug_name:
            errors.append(CsvRowError(row=row_no, column="drug_name", reason="薬品名は必須です。"))
            row_invalid = True
        if birth_raw:
            try:
                date.fromisoformat(birth_raw)
            except ValueError:
                errors.append(
                    CsvRowError(
                        row=row_no, column="birth_date", reason="生年月日の形式が不正です。"
                    )
                )
                row_invalid = True
        try:
            parsed_received_at = datetime.fromisoformat(received_at_raw)
        except ValueError:
            parsed_received_at = None
        if parsed_received_at is None or parsed_received_at.tzinfo is None:
            errors.append(
                CsvRowError(
                    row=row_no,
                    column="received_at",
                    reason="受付日時はタイムゾーン付き ISO 8601 形式で指定してください。",
                )
            )
            row_invalid = True
        if prescription_date_raw:
            try:
                date.fromisoformat(prescription_date_raw)
            except ValueError:
                errors.append(
                    CsvRowError(
                        row=row_no, column="prescription_date", reason="処方日の形式が不正です。"
                    )
                )
                row_invalid = True
        if row_invalid:
            continue
        if not rececon_patient_id:
            errors.append(
                CsvRowError(
                    row=row_no, column="rececon_patient_id", reason="レセコン患者番号は必須です。"
                )
            )
            continue
        grouped.setdefault(receipt_id, []).append((row_no, cols))

    if errors:
        raise NsipsCsvValidationError("CSVの検証に失敗しました。", row_errors=tuple(errors))

    receipts: list[NsipsCsvReceipt] = []
    for receipt_id, items in grouped.items():
        first_row, head = items[0]
        drugs = tuple(
            NsipsCsvDrugRow(
                drug_code=cols[14].strip(),
                drug_name=cols[15].strip(),
                dosage=cols[16].strip(),
                dose_per_time=cols[17].strip(),
                frequency_per_day=cols[18].strip(),
                days=cols[19].strip(),
                dispensed_quantity=cols[20].strip(),
            )
            for _, cols in items
        )
        birth_raw = head[3].strip()
        prescription_date_raw = head[13].strip()
        receipts.append(
            NsipsCsvReceipt(
                receipt_id=receipt_id,
                received_at=datetime.fromisoformat(head[9].strip()),
                rececon_patient_id=head[0].strip(),
                patient_name=head[1].strip(),
                patient_name_kana=head[2].strip(),
                birth_date=date.fromisoformat(birth_raw) if birth_raw else None,
                sex=head[4].strip(),
                insurance_symbol=head[5].strip(),
                insurance_number=head[6].strip(),
                address=head[7].strip(),
                institution_name=head[10].strip(),
                department_name=head[11].strip(),
                prescriber_name=head[12].strip(),
                prescription_date=(
                    date.fromisoformat(prescription_date_raw) if prescription_date_raw else None
                ),
                drugs=drugs,
                first_row=first_row,
            )
        )
    return ParsedNsipsCsv(receipts=tuple(receipts), row_count=len(data_rows))


DEMO_NSIPS_CSV_LAYOUT = NsipsCsvLayout(
    version="demo-21col",
    column_count=_EXPECTED_COLUMNS,
    parse_rows=parse_demo_csv_rows,
)
