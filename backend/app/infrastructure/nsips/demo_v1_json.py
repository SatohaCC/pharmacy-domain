"""NSIPS JSON の仮構造 v1（demo形式）変換。既存 demo パーサへ委譲する。"""

from app.application.medication_history.reception import ImportedReception
from app.infrastructure.demo_nsips_parser import DemoNsipsParser


def parse_demo_v1_json(payload: str) -> ImportedReception:
    """JSON文字列を v1 変換関数へ委譲する。"""
    return DemoNsipsParser().parse(payload)


class DemoV1JsonParser:
    """NSIPS JSON の仮構造 v1 パーサ（ReceptionParser 境界への適合）。"""

    def parse(self, payload: str) -> ImportedReception:
        return parse_demo_v1_json(payload)
