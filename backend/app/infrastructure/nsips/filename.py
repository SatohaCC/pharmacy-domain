"""NSIPS ファイル名から操作種別（A/U/D/B）・file_id・is_bulk を判定するパーサ。"""

import re
from typing import Literal

from app.application.foundation.errors import ApplicationValidationError
from app.application.nsips.reception import ParsedNsipsFileName
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.nsips.primitives import NsipsFileId, NsipsFileName

_FILENAME_PATTERN = re.compile(
    r"^(?P<operation>[A-Za-z])[_-](?P<file_id>[0-9A-Za-z][0-9A-Za-z._-]*)\.(?:xml|csv|dat|txt|json)$",
    re.IGNORECASE,
)

_OPERATION_BY_PREFIX: dict[str, tuple[Literal["create", "update", "delete"], bool]] = {
    "A": ("create", False),
    "U": ("update", False),
    "B": ("create", True),
    "D": ("delete", False),
}


def parse_nsips_file_name(file_name: str) -> ParsedNsipsFileName:
    """ファイル名先頭 1 文字（大小無視）・区切り文字・拡張子から操作と file_id を判定する。

    未知の操作文字・不正な命名は ``NSIPS_INVALID_FILENAME`` で拒否し、登録と誤認しない。
    """
    try:
        NsipsFileName(file_name)
    except DomainValidationError:
        raise ApplicationValidationError(
            "NSIPSファイル名の形式が正しくありません。", code="NSIPS_INVALID_FILENAME"
        ) from None
    match = _FILENAME_PATTERN.fullmatch(file_name)
    if match is None:
        raise ApplicationValidationError(
            "NSIPSファイル名の形式が正しくありません。", code="NSIPS_INVALID_FILENAME"
        )
    mapping = _OPERATION_BY_PREFIX.get(match.group("operation").upper())
    if mapping is None:
        raise ApplicationValidationError(
            "NSIPSファイル名の形式が正しくありません。", code="NSIPS_INVALID_FILENAME"
        )
    operation, is_bulk = mapping
    file_id = match.group("file_id")
    try:
        NsipsFileId(file_id)
    except DomainValidationError:
        raise ApplicationValidationError(
            "NSIPSファイル名の形式が正しくありません。", code="NSIPS_INVALID_FILENAME"
        ) from None
    return ParsedNsipsFileName(
        file_name=file_name,
        operation=operation,
        file_id=file_id,
        is_bulk=is_bulk,
    )


class DefaultNsipsFileNameParser:
    """NSIPS ファイル名パーサの既定実装。"""

    def parse(self, file_name: str) -> ParsedNsipsFileName:
        return parse_nsips_file_name(file_name)
