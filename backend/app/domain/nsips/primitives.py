"""NSIPS 取込台帳のドメインプリミティブ。"""

import re
import unicodedata
from typing import Self

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import NonEmptyString, StringPrimitive

_FILE_ID_PATTERN = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._-]*$")
# 旧規約で永続化済みの file_id（先頭 _ / - や 101〜128 文字）を復元互換のため許容する。
_LEGACY_FILE_ID_PATTERN = re.compile(r"^[0-9A-Za-z_-]{1,128}$")
_FULLWIDTH_ALNUM_TABLE = str.maketrans(
    "０１２３４５６７８９ＡＢＣＤＥＦＧＨＩＪＫＬＭＮＯＰＱＲＳＴＵＶＷＸＹＺ"
    "ａｂｃｄｅｆｇｈｉｊｋｌｍｎｏｐｑｒｓｔｕｖｗｘｙｚ",
    "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
)
_FULLWIDTH_DIGIT_TABLE = str.maketrans("０１２３４５６７８９", "0123456789")
_WHITESPACE_PATTERN = re.compile(r"\s+")


class NsipsFileName(NonEmptyString):
    """NSIPS 受信ファイル名（1〜255文字、制御文字・パス区切り不可）。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 255:
            raise DomainValidationError("NSIPSファイル名は255文字以内で指定してください。")
        if "/" in self.value or "\\" in self.value:
            raise DomainValidationError("NSIPSファイル名にパス区切りは指定できません。")
        if any(unicodedata.category(char) == "Cc" for char in self.value):
            raise DomainValidationError("NSIPSファイル名に制御文字は指定できません。")


class NsipsFileId(NonEmptyString):
    """NSIPS の論理ファイル識別子（1〜100文字、先頭英数字、英数字と . _ - のみ）。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 100 or _FILE_ID_PATTERN.fullmatch(self.value) is None:
            raise DomainValidationError(
                "NSIPSファイルIDは100文字以内で先頭を英数字とし、"
                "英数字・ドット・ハイフン・アンダースコアで指定してください。"
            )

    @classmethod
    def from_persisted(cls, raw: str) -> Self:
        """永続化済みのファイルIDを復元する（旧規約の先頭 _ / -・101〜128文字を互換許容）。"""
        if not isinstance(raw, str) or not raw or raw != raw.strip():
            raise DomainValidationError("永続化済みのNSIPSファイルIDの形式が正しくありません。")
        if len(raw) <= 100 and _FILE_ID_PATTERN.fullmatch(raw) is not None:
            return cls(raw)
        if _LEGACY_FILE_ID_PATTERN.fullmatch(raw) is not None:
            instance = object.__new__(cls)
            object.__setattr__(instance, "value", raw)
            return instance
        raise DomainValidationError("永続化済みのNSIPSファイルIDの形式が正しくありません。")


class NsipsFailureReason(NonEmptyString):
    """NSIPS 取込失敗時の安全な失敗理由（1〜500文字、制御文字不可・機密非露出）。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 500:
            raise DomainValidationError("NSIPS取込の失敗理由は500文字以内で指定してください。")
        if any(unicodedata.category(char) == "Cc" for char in self.value):
            raise DomainValidationError("NSIPS取込の失敗理由に制御文字は指定できません。")


class NsipsInsuranceSymbol(StringPrimitive):
    """健康保険証の記号（全角英数字を半角化・trim、空文字許容）。"""

    @classmethod
    def parse(cls, raw: str) -> Self:
        """全角英数字を半角化し前後空白を除去して生成する（空文字許容）。"""
        if not isinstance(raw, str):
            raise DomainValidationError("保険記号は文字列で指定してください。")
        return cls(raw.translate(_FULLWIDTH_ALNUM_TABLE).strip())


class NsipsInsuranceNumber(NonEmptyString):
    """健康保険証の番号（全角数字を半角化・空白除去、空文字不可）。"""

    @classmethod
    def parse(cls, raw: str) -> Self:
        """全角数字を半角化しすべての空白を除去して生成する（空文字不可）。"""
        if not isinstance(raw, str):
            raise DomainValidationError("保険番号は文字列で指定してください。")
        normalized = _WHITESPACE_PATTERN.sub("", raw.translate(_FULLWIDTH_DIGIT_TABLE))
        return cls(normalized)
