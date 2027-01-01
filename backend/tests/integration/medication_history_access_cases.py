"""処方監査と残薬確認の一覧・登録で共用する認可ケース（疑義照会は処方監査固有）。"""

from dataclasses import dataclass
from typing import Literal

import pytest
from httpx import Response

type Store = Literal["store_a", "store_b", "suspended_store", "ungranted_store", "foreign_store"]


@dataclass(frozen=True)
class AccessCase:
    actor: Literal["pharmacist", "read_only_staff"]
    operation_store: Store | None
    reception_store: Store | None
    list_status: int
    register_status: int


CONCEALED_PATIENT_DETAIL = "対象の患者が見つかりません。"
FORBIDDEN_DETAIL = "指定された操作を行う権限がありません。"


def assert_same_concealed_404(hidden: Response, missing: Response) -> None:
    assert missing.status_code == 404, missing.text
    assert missing.json()["code"] == "NOT_FOUND"
    assert missing.json()["detail"] == CONCEALED_PATIENT_DETAIL
    assert hidden.status_code == 404, hidden.text
    assert hidden.json() == missing.json()


ACCESS_CASES = (
    pytest.param(AccessCase("pharmacist", "store_a", "store_a", 200, 201), id="writer"),
    pytest.param(
        AccessCase("pharmacist", "suspended_store", "suspended_store", 200, 403),
        id="read-only-store",
    ),
    pytest.param(AccessCase("read_only_staff", "store_a", "store_a", 200, 403), id="reader"),
    pytest.param(
        AccessCase("pharmacist", "store_a", "store_b", 200, 403), id="other-readable-source"
    ),
    pytest.param(
        AccessCase("pharmacist", "ungranted_store", "store_a", 403, 403),
        id="ungranted-operation-store",
    ),
    pytest.param(
        AccessCase("pharmacist", "store_a", "ungranted_store", 200, 404),
        id="ungranted-source",
    ),
    pytest.param(
        AccessCase("pharmacist", "foreign_store", "store_a", 404, 404), id="foreign-store"
    ),
    pytest.param(AccessCase("pharmacist", None, "store_a", 404, 404), id="missing-store"),
    pytest.param(AccessCase("pharmacist", "store_a", None, 200, 404), id="missing-reception"),
)
