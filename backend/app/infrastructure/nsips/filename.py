"""NSIPS ファイル名から操作種別（A/U/D/B）と file_id を判定するパーサ。"""

from typing import Literal

from app.application.foundation.errors import ApplicationValidationError
from app.application.nsips.reception import ParsedNsipsFileName
from app.domain.foundation.exceptions import DomainValidationError
from app.domain.nsips.primitives import NsipsFileId, NsipsFileName

_OPERATION_BY_PREFIX: dict[str, Literal["register", "update", "delete", "bulk"]] = {
    "A": "register",
    "U": "update",
    "D": "delete",
    "B": "bulk",
}


def parse_nsips_file_name(file_name: str) -> ParsedNsipsFileName:
    """ファイル名先頭 1 文字で操作を判定し、拡張子を除いた残りを file_id とする。

    未知の操作文字・不正な命名は ``NSIPS_INVALID_FILENAME`` で拒否し、登録と誤認しない。
    """
    operation = _OPERATION_BY_PREFIX.get(file_name[:1])
    if operation is None:
        raise ApplicationValidationError(
            "NSIPSファイル名の形式が正しくありません。", code="NSIPS_INVALID_FILENAME"
        )
    remainder = file_name[1:]
    if "." in remainder:
        file_id, extension = remainder.rsplit(".", 1)
        if not extension:
            raise ApplicationValidationError(
                "NSIPSファイル名の形式が正しくありません。", code="NSIPS_INVALID_FILENAME"
            )
    else:
        file_id = remainder
    try:
        NsipsFileName(file_name)
        NsipsFileId(file_id)
    except DomainValidationError:
        raise ApplicationValidationError(
            "NSIPSファイル名の形式が正しくありません。", code="NSIPS_INVALID_FILENAME"
        ) from None
    return ParsedNsipsFileName(
        file_name=file_name,
        operation=operation,
        file_id=file_id,
    )


class DefaultNsipsFileNameParser:
    """NSIPS ファイル名パーサの既定実装。"""

    def parse(self, file_name: str) -> ParsedNsipsFileName:
        return parse_nsips_file_name(file_name)
