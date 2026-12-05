"""法人コンテキストの Domain Primitive。"""

import hashlib
import re
from dataclasses import dataclass
from typing import Self

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import NonEmptyString, StringPrimitive

_MAX_NAME_LENGTH = 200
_MAX_ADDRESS_LENGTH = 500
_CORPORATE_NUMBER_PATTERN = re.compile(r"[0-9]{13}")
_CORPORATION_KEY_PATTERN = re.compile(r"^[A-Z0-9]{6}$")
_CORPORATION_KEY_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_CONTROL_CHAR_PATTERN = re.compile(r"[\x00-\x1f\x7f]")


def _require_str(value: object, *, label: str, field: str) -> str:
    if not isinstance(value, str):
        raise DomainValidationError(
            f"{label}は文字列である必要があります。",
            details={"field": field},
        )
    return value


@dataclass(frozen=True, slots=True)
class CorporationName(NonEmptyString):
    """法人名（個人区分の場合は氏名・屋号等）を表す Domain Primitive。"""

    def validate(self) -> None:
        _require_str(self.value, label="法人名", field="name")
        if not self.value or self.value != self.value.strip():
            raise DomainValidationError(
                "法人名は空文字や前後の空白を指定できません。",
                details={"field": "name"},
            )
        super().validate()
        if _CONTROL_CHAR_PATTERN.search(self.value):
            raise DomainValidationError(
                "法人名に制御文字は使用できません。",
                details={"field": "name"},
            )
        if len(self.value) > _MAX_NAME_LENGTH:
            raise DomainValidationError(
                f"法人名は {_MAX_NAME_LENGTH} 文字以内で指定してください。",
                details={"field": "name"},
            )

    @classmethod
    def parse(cls, raw: str) -> Self:
        """外部入力文字列の前後空白を除去して CorporationName を生成する。"""
        return cls(_require_str(raw, label="法人名", field="name").strip())


@dataclass(frozen=True, slots=True)
class RepresentativeName(NonEmptyString):
    """代表者名（個人区分の場合は開設者氏名）を表す Domain Primitive。"""

    def validate(self) -> None:
        _require_str(self.value, label="代表者名（開設者氏名）", field="representative_name")
        if not self.value:
            raise DomainValidationError(
                "代表者名（開設者氏名）を入力してください。",
                details={"field": "representative_name"},
            )
        if self.value != self.value.strip():
            raise DomainValidationError(
                "代表者名（開設者氏名）の前後に空白は指定できません。",
                details={"field": "representative_name"},
            )
        super().validate()
        if _CONTROL_CHAR_PATTERN.search(self.value):
            raise DomainValidationError(
                "代表者名（開設者氏名）に制御文字は使用できません。",
                details={"field": "representative_name"},
            )
        if len(self.value) > _MAX_NAME_LENGTH:
            raise DomainValidationError(
                f"代表者名（開設者氏名）は {_MAX_NAME_LENGTH} 文字以内で指定してください。",
                details={"field": "representative_name"},
            )

    @classmethod
    def parse(cls, raw: str) -> Self:
        """入力値の前後空白を除去し、必須・形式を検証して RepresentativeName を生成する。"""
        return cls(
            _require_str(raw, label="代表者名（開設者氏名）", field="representative_name").strip()
        )


@dataclass(frozen=True, slots=True)
class CorporateNumber(NonEmptyString):
    """13 桁の法人番号を表す Domain Primitive。"""

    def validate(self) -> None:
        _require_str(self.value, label="法人番号", field="corporate_number")
        if not _CORPORATE_NUMBER_PATTERN.fullmatch(self.value):
            raise DomainValidationError(
                "法人番号は 13 桁の半角数字で指定してください。",
                details={"field": "corporate_number"},
            )
        super().validate()

    @classmethod
    def parse(cls, raw: str) -> Self:
        """外部入力文字列の前後空白を除去して CorporateNumber を生成する。"""
        return cls(_require_str(raw, label="法人番号", field="corporate_number").strip())


@dataclass(frozen=True, slots=True)
class CorporateAddress(StringPrimitive):
    """法人の所在地を表す Domain Primitive。未設定時は空文字を許容する。"""

    def validate(self) -> None:
        _require_str(self.value, label="所在地", field="address")
        super().validate()
        if self.value != self.value.strip():
            raise DomainValidationError(
                "所在地の前後に空白は指定できません。",
                details={"field": "address"},
            )
        if _CONTROL_CHAR_PATTERN.search(self.value):
            raise DomainValidationError(
                "所在地に制御文字は使用できません。",
                details={"field": "address"},
            )
        if len(self.value) > _MAX_ADDRESS_LENGTH:
            raise DomainValidationError(
                f"所在地は {_MAX_ADDRESS_LENGTH} 文字以内で指定してください。",
                details={"field": "address"},
            )

    @classmethod
    def parse(cls, raw: str) -> Self:
        """外部入力文字列の前後空白を除去して CorporateAddress を生成する。"""
        return cls(_require_str(raw, label="所在地", field="address").strip())


@dataclass(frozen=True, slots=True)
class CorporationKey(NonEmptyString):
    """ログインおよび顧客識別用の英数字 6 文字（大文字正規化）の法人 Key。"""

    def validate(self) -> None:
        _require_str(self.value, label="法人Key", field="corporation_key")
        if not self.value or self.value != self.value.strip():
            raise DomainValidationError(
                "法人Keyは半角英数字 6 文字で指定してください。",
                details={"field": "corporation_key"},
            )
        super().validate()
        if _CONTROL_CHAR_PATTERN.search(self.value):
            raise DomainValidationError(
                "法人Keyに制御文字は使用できません。",
                details={"field": "corporation_key"},
            )
        if not _CORPORATION_KEY_PATTERN.fullmatch(self.value):
            raise DomainValidationError(
                "法人Keyは半角英数字 6 文字で指定してください。",
                details={"field": "corporation_key"},
            )

    @classmethod
    def parse(cls, raw: str) -> Self:
        """前後空白を除去し大文字正規化して CorporationKey を生成する。"""
        normalized = _require_str(raw, label="法人Key", field="corporation_key").strip().upper()
        return cls(normalized)


def derive_corporation_key(seed: str) -> CorporationKey:
    """シード文字列から決定論的に英数字 6 文字の法人 Key を生成する。"""
    digest = hashlib.sha256(seed.encode("utf-8")).digest()
    number = int.from_bytes(digest[:8], "big")
    chars: list[str] = []
    base = len(_CORPORATION_KEY_ALPHABET)
    for _ in range(6):
        chars.append(_CORPORATION_KEY_ALPHABET[number % base])
        number //= base
    return CorporationKey("".join(chars))
