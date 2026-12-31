"""CSV 列数でバージョン判定し変換関数へ委譲する NSIPS パーサ骨格。"""

from collections.abc import Callable, Mapping

from app.application.medication_history.reception import ParsedNsipsCsv

type CsvVersionConverter = Callable[[list[list[str]]], ParsedNsipsCsv]

CSV_VERSION_CONVERTERS: Mapping[int, CsvVersionConverter] = {}


class VersionedNsipsCsvParser:
    """CSV ヘッダ列数でバージョンを判定し登録済み変換関数へ委譲するパーサ。"""

    def __init__(
        self,
        converters: Mapping[int, CsvVersionConverter] | None = None,
    ) -> None:
        self._converters = CSV_VERSION_CONVERTERS if converters is None else converters

    def parse(self, payload: str) -> ParsedNsipsCsv:
        raise NotImplementedError("VersionedNsipsCsvParser.parse は未実装です。")
