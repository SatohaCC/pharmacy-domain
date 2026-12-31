"""NSIPS ファイル名から操作種別（A/U/D/B）と file_id を判定するパーサ。"""

from app.application.medication_history.reception import (
    ParsedNsipsFileName,
)
from app.application.medication_history.reception import (
    parse_nsips_file_name as _parse_nsips_file_name,
)


def parse_nsips_file_name(file_name: str) -> ParsedNsipsFileName:
    """ファイル名先頭 1 文字から操作種別と file_id を抽出する。"""
    return _parse_nsips_file_name(file_name)


class DefaultNsipsFileNameParser:
    """NSIPS ファイル名パーサの既定実装。"""

    def parse(self, file_name: str) -> ParsedNsipsFileName:
        return parse_nsips_file_name(file_name)
