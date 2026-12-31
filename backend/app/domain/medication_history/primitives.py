"""薬歴のドメインプリミティブ。"""

import unicodedata

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import IntPrimitive, NonEmptyString


def _validate_audit_text(value: str, label: str) -> None:
    """監査・照会テキストの文字数（2000文字以内）と制御文字（改行以外）を検証する。"""
    if len(value) > 2000:
        raise DomainValidationError(f"{label}は2000文字以内で指定してください。")
    if any(unicodedata.category(char) == "Cc" and char != "\n" for char in value):
        raise DomainValidationError(f"{label}に制御文字は指定できません。")


class CheckItem(NonEmptyString):
    """イベント種別ごとの記載チェック項目名。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 80 or not self.value.isprintable():
            raise DomainValidationError(
                "記載チェック項目は80文字以内の表示可能な文字で指定してください。"
            )


class EventTypeName(NonEmptyString):
    """法人独自イベント種別の表示名。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 60 or not self.value.isprintable():
            raise DomainValidationError(
                "イベント種別名は60文字以内の表示可能な文字で指定してください。"
            )


class RevisionReason(NonEmptyString):
    """追記・訂正を行う理由。訂正の経緯を追跡するために必須とする。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 500 or not self.value.isprintable():
            raise DomainValidationError(
                "追記・訂正の理由は500文字以内の表示可能な文字で指定してください。"
            )


class NsipsReceiptVersion(IntPrimitive):
    """NSIPS 受信履歴の版。同一受付内での受信順序を表す1以上の整数。"""

    def validate(self) -> None:
        super().validate()
        if self.value < 1:
            raise DomainValidationError("NSIPS 受信版は1以上で指定してください。")


class LabItemName(NonEmptyString):
    """検査値の項目名（1〜60文字の表示可能文字）。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 60 or not self.value.isprintable():
            raise DomainValidationError(
                "検査項目名は60文字以内の表示可能な文字で指定してください。"
            )


class LabResultUnit(NonEmptyString):
    """検査値の単位（1〜30文字の表示可能文字）。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 30 or not self.value.isprintable():
            raise DomainValidationError(
                "検査値の単位は30文字以内の表示可能な文字で指定してください。"
            )


class LabResultSource(NonEmptyString):
    """検査値の出典・根拠（1〜120文字の表示可能文字）。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 120 or not self.value.isprintable():
            raise DomainValidationError(
                "検査値の出典は120文字以内の表示可能な文字で指定してください。"
            )


class PrescriptionAuditNote(NonEmptyString):
    """処方監査の確認内容・判断根拠（1〜2000文字、改行可・制御文字不可）。"""

    def validate(self) -> None:
        super().validate()
        _validate_audit_text(self.value, "確認内容")


class PrescriptionInquiryContent(NonEmptyString):
    """疑義照会の照会内容（1〜2000文字、改行可・制御文字不可）。"""

    def validate(self) -> None:
        super().validate()
        _validate_audit_text(self.value, "照会内容")


class PrescriptionInquiryResponse(NonEmptyString):
    """疑義照会の回答内容（1〜2000文字、改行可・制御文字不可）。"""

    def validate(self) -> None:
        super().validate()
        _validate_audit_text(self.value, "回答内容")


class RemainingMedicationQuantity(NonEmptyString):
    """残薬数（1〜120文字、単一行の制御文字不可）。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 120:
            raise DomainValidationError("残薬数は120文字以内で指定してください。")
        if any(unicodedata.category(char) == "Cc" for char in self.value):
            raise DomainValidationError("残薬数に制御文字は指定できません。")


class RemainingMedicationReason(NonEmptyString):
    """残薬確認の理由・未確認理由（1〜1000文字、改行可・制御文字不可）。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 1000:
            raise DomainValidationError("理由は1000文字以内で指定してください。")
        if any(unicodedata.category(char) == "Cc" and char != "\n" for char in self.value):
            raise DomainValidationError("理由に制御文字は指定できません。")


class NextConfirmationPlan(NonEmptyString):
    """残薬確認の次回確認計画（1〜1000文字、改行可・制御文字不可）。"""

    def validate(self) -> None:
        super().validate()
        if len(self.value) > 1000:
            raise DomainValidationError("次回確認計画は1000文字以内で指定してください。")
        if any(unicodedata.category(char) == "Cc" and char != "\n" for char in self.value):
            raise DomainValidationError("次回確認計画に制御文字は指定できません。")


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
