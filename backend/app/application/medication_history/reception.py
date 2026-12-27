"""受付取込でパーサーと業務処理が共有する契約。"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class ImportedReception:
    receipt_id: str
    patient_id: str | None
    received_at: datetime


class ReceptionParser(Protocol):
    def parse(self, payload: str) -> ImportedReception: ...
