"""店舗名に適用するドメイン制約。"""

from app.domain.foundation.exceptions import DomainValidationError

_MAX_STORE_NAME_LENGTH = 120


def normalize_store_name(raw: str) -> str:
    """外部入力の前後空白を除去して店舗名を検証する。"""
    if not isinstance(raw, str):
        raise DomainValidationError("文字列である必要があります。")
    name = raw.strip()
    validate_store_name(name)
    return name


def validate_store_name(value: str) -> None:
    """前後空白、空文字、制御文字、長さの制約を検証する。"""
    if not isinstance(value, str):
        raise DomainValidationError("文字列である必要があります。")
    if not value or value != value.strip():
        raise DomainValidationError("空文字や前後の空白のみにできません。")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise DomainValidationError(
            "店舗名に制御文字は使用できません。",
            details={"field": "name"},
        )
    if len(value) > _MAX_STORE_NAME_LENGTH:
        raise DomainValidationError(
            f"店舗名は {_MAX_STORE_NAME_LENGTH} 文字以内で指定してください。",
            details={"field": "name", "max_length": _MAX_STORE_NAME_LENGTH},
        )
