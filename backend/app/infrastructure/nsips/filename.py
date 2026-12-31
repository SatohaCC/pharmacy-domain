"""NSIPS ファイル名から操作種別（A/U/D/B）と file_id を判定するパーサ骨格。"""

from app.application.medication_history.reception import ParsedNsipsFileName


def parse_nsips_file_name(file_name: str) -> ParsedNsipsFileName:
    """ファイル名先頭 1 文字から操作種別と file_id を抽出する。"""
    raise NotImplementedError("parse_nsips_file_name は未実装です。")


class DefaultNsipsFileNameParser:
    """NSIPS ファイル名パーサの既定実装。"""

    def parse(self, file_name: str) -> ParsedNsipsFileName:
        return parse_nsips_file_name(file_name)
