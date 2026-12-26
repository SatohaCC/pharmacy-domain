import json
from datetime import UTC, datetime

import pytest

from app.application.foundation.errors import ApplicationValidationError
from app.infrastructure.demo_nsips_parser import DemoNsipsParser

_RECEPTION = {
    "format": "pharmacy-demo-nsips/v1",
    "receiptId": "demo-001",
    "patientId": "synthetic-patient",
    "receivedAt": "2026-01-01T10:00:00+09:00",
}


def test_demo_nsips_parser_returns_normalized_reception() -> None:
    reception = DemoNsipsParser().parse(json.dumps(_RECEPTION))

    assert reception.receipt_id == "demo-001"
    assert reception.patient_id == "synthetic-patient"
    assert reception.received_at == datetime(2026, 1, 1, 1, tzinfo=UTC)


@pytest.mark.parametrize(
    "payload",
    [
        "{",
        json.dumps({**_RECEPTION, "format": "pharmacy-demo-nsips/v2"}),
        json.dumps({key: value for key, value in _RECEPTION.items() if key != "receiptId"}),
        json.dumps({**_RECEPTION, "receivedAt": "2026-01-01T10:00:00"}),
        json.dumps({**_RECEPTION, "receivedAt": "2026-02-30T10:00:00+09:00"}),
        json.dumps({**_RECEPTION, "receivedAt": "2026-01-01T10:00:00+00:61"}),
        json.dumps({**_RECEPTION, "receiptId": "bad\u0000id"}),
        json.dumps({**_RECEPTION, "prescription": "検証用の用途外項目"}),
        json.dumps(_RECEPTION).replace('"receiptId":', '"receiptId":"other", "receiptId":'),
    ],
)
def test_demo_nsips_parser_rejects_invalid_data(payload: str) -> None:
    with pytest.raises(ApplicationValidationError, match="架空のNSIPS受付"):
        DemoNsipsParser().parse(payload)
