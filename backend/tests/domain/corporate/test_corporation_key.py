"""法人 Key（CorporationKey）の値検証と正規化のドメイン単体テスト。"""

import pytest

from app.domain.corporate.primitives import CorporationKey, derive_corporation_key
from app.domain.foundation.exceptions import DomainValidationError


def test_corporation_key_normalizes_case_and_whitespace() -> None:
    key = CorporationKey.parse("  a7k3p9 ")
    assert key.value == "A7K3P9"


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "A7K3P",
        "A7K3P90",
        "A7K-39",
        "A7K 39",
        "あ7K3P9",
        "A7K3\n9",
    ],
)
def test_corporation_key_rejects_invalid_formats(raw: str) -> None:
    with pytest.raises(DomainValidationError) as exc_info:
        CorporationKey.parse(raw)
    assert exc_info.value.details == {"field": "corporation_key"}


def test_derive_corporation_key_returns_valid_6_char_alphanumeric_key() -> None:
    derived = derive_corporation_key("corp-seed-1")
    assert len(derived.value) == 6
    assert derived.value.isalnum()
    assert derived.value == derived.value.upper()
