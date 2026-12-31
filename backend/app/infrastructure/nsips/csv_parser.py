"""CSV 列数でバージョン判定し変換関数へ委譲する NSIPS パーサ。"""

import csv
import io
from collections.abc import Callable, Mapping

from app.application.medication_history.reception import (
    CsvRowError,
    NsipsCsvValidationError,
    ParsedNsipsCsv,
)
from app.infrastructure.nsips.demo_v1_csv import convert_demo_v1_csv

type CsvVersionConverter = Callable[[list[list[str]]], ParsedNsipsCsv]

CSV_VERSION_CONVERTERS: Mapping[int, CsvVersionConverter] = {22: convert_demo_v1_csv}


class VersionedNsipsCsvParser:
    """CSV ヘッダ列数でバージョンを判定し登録済み変換関数へ委譲するパーサ。"""

    def __init__(
        self,
        converters: Mapping[int, CsvVersionConverter] | None = None,
    ) -> None:
        self._converters = CSV_VERSION_CONVERTERS if converters is None else converters

    def parse(self, payload: str) -> ParsedNsipsCsv:
        text = payload.lstrip("\ufeff")
        try:
            records = [
                record
                for record in csv.reader(io.StringIO(text))
                if any(cell.strip() for cell in record)
            ]
        except csv.Error:
            raise NsipsCsvValidationError(
                "CSVの形式が正しくありません。",
                row_errors=(
                    CsvRowError(row=1, column="header", reason="CSVの形式が正しくありません。"),
                ),
            ) from None
        if not records:
            raise NsipsCsvValidationError(
                "CSVが空です。",
                row_errors=(CsvRowError(row=1, column="header", reason="ヘッダー行が必要です。"),),
            )
        column_count = len(records[0])
        converter = self._converters.get(column_count)
        if converter is None:
            raise NsipsCsvValidationError(
                "CSVの列数が未登録のバージョンです。",
                code="NSIPS_CSV_UNSUPPORTED_COLUMNS",
                details={"column_count": column_count},
            )
        try:
            return converter(records)
        except csv.Error:
            raise NsipsCsvValidationError(
                "CSVの形式が正しくありません。",
                row_errors=(
                    CsvRowError(row=1, column="header", reason="CSVの形式が正しくありません。"),
                ),
            ) from None
