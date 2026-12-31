"""NSIPS CSV の仮構造 v1（固定 22 列）変換。既存 demo パーサへ委譲する。"""

import csv
import io

from app.application.medication_history.reception import ParsedNsipsCsv
from app.infrastructure.demo_nsips_csv_parser import DemoNsipsCsvParser


def convert_demo_v1_csv(records: list[list[str]]) -> ParsedNsipsCsv:
    """列数判定済みのレコード列を v1 変換関数へ委譲する。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerows(records)
    return DemoNsipsCsvParser().parse(buffer.getvalue())
