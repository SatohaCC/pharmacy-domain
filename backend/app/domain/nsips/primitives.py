"""NSIPS 取込台帳のドメインプリミティブ。"""

import unicodedata

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import NonEmptyString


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
    """NSIPS ファイル名から抽出した論理識別子（1〜128文字、英数字・ハイフン・アンダースコア）。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 128 or not all(
            char.isascii() and (char.isalnum() or char in "-_") for char in self.value
        ):
            raise DomainValidationError(
                "NSIPSファイルIDは128文字以内の英数字・ハイフン・アンダースコアで指定してください。"
            )


class NsipsFailureReason(NonEmptyString):
    """NSIPS 取込失敗時の安全な失敗理由（1〜500文字、制御文字不可・機密非露出）。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 500:
            raise DomainValidationError("NSIPS取込の失敗理由は500文字以内で指定してください。")
        if any(unicodedata.category(char) == "Cc" for char in self.value):
            raise DomainValidationError("NSIPS取込の失敗理由に制御文字は指定できません。")
