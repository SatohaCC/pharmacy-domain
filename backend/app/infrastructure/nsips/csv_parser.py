"""CSV 列数でレイアウトを判定し委譲する NSIPS CSV パースフレームワーク。"""

import csv
import io
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from app.application.nsips.reception import (
    CsvRowError,
    NsipsCsvValidationError,
    ParsedNsipsCsv,
)

type CsvRowsParser = Callable[[list[list[str]]], ParsedNsipsCsv]


@dataclass(frozen=True, slots=True)
class NsipsCsvLayout:
    """NSIPS CSV バージョン別レイアウト登録エントリ。"""

    version: str
    column_count: int
    parse_rows: CsvRowsParser


class VersionedNsipsCsvParser:
    """BOM 除去・空行除外・全行列数一致検証を行い、列数キーでレイアウトへ委譲するパーサ。"""

    def __init__(
        self,
        layouts: Mapping[int, NsipsCsvLayout] | None = None,
        *,
        delimiter: str = ",",
    ) -> None:
        if len(delimiter) != 1:
            raise ValueError("delimiter は 1 文字で指定してください。")
        # 実ベンダーの NSIPS CSV 列位置は未検証のため、既定は未登録（空）。
        self._layouts: dict[int, NsipsCsvLayout] = {}
        if layouts is not None:
            for key, layout in layouts.items():
                if key != layout.column_count:
                    raise ValueError(
                        f"レイアウト登録キー ({key}) と column_count ({layout.column_count}) "
                        "が一致しません。"
                    )
                self._layouts[key] = layout
        self._delimiter = delimiter

    def register(self, layout: NsipsCsvLayout) -> None:
        """列数をキーとして CSV レイアウトを登録する（重複登録は拒否）。"""
        if layout.column_count in self._layouts:
            raise ValueError(f"列数 {layout.column_count} のレイアウトは既に登録されています。")
        self._layouts[layout.column_count] = layout

    def parse(self, payload: str) -> ParsedNsipsCsv:
        """CSV 文字列を検証し、列数に対応する登録済みレイアウトへ委譲する。"""
        text = payload.lstrip("\ufeff")
        try:
            records = [
                record
                for record in csv.reader(io.StringIO(text), delimiter=self._delimiter)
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
        mismatch_errors = tuple(
            CsvRowError(
                row=index,
                column="row",
                reason=f"列数が一致しません（期待: {column_count}, 実際: {len(record)}）。",
            )
            for index, record in enumerate(records[1:], start=2)
            if len(record) != column_count
        )
        if mismatch_errors:
            raise NsipsCsvValidationError(
                "CSVの列数が全行で一致していません。",
                code="NSIPS_CSV_INVALID",
                row_errors=mismatch_errors,
                details={"column_count": column_count},
            )
        layout = self._layouts.get(column_count)
        if layout is None:
            raise NsipsCsvValidationError(
                "CSVの列数が未登録のバージョンです。",
                code="NSIPS_CSV_UNSUPPORTED_COLUMNS",
                details={"column_count": column_count},
            )
        try:
            return layout.parse_rows(records)
        except csv.Error:
            raise NsipsCsvValidationError(
                "CSVの形式が正しくありません。",
                row_errors=(
                    CsvRowError(row=1, column="header", reason="CSVの形式が正しくありません。"),
                ),
            ) from None
