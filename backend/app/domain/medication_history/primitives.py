"""薬歴のドメインプリミティブ。"""

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import IntPrimitive, NonEmptyString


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
        """契約骨格（Green 工程で文字数上限・制御文字検証を本実装）。"""
        super().validate()


class PrescriptionInquiryContent(NonEmptyString):
    """疑義照会の照会内容（1〜2000文字、改行可・制御文字不可）。"""

    def validate(self) -> None:
        """契約骨格（Green 工程で文字数上限・制御文字検証を本実装）。"""
        super().validate()


class PrescriptionInquiryResponse(NonEmptyString):
    """疑義照会の回答内容（1〜2000文字、改行可・制御文字不可）。"""

    def validate(self) -> None:
        """契約骨格（Green 工程で文字数上限・制御文字検証を本実装）。"""
        super().validate()
