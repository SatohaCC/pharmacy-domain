"""スタッフの基本情報を表すドメインプリミティブ。"""

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import MaskedPiiString, NonEmptyString


class StaffNamePart(MaskedPiiString):
    """名字または名前を表す。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable():
            raise DomainValidationError("氏名に制御文字を含めることはできません。")


class StaffContact(MaskedPiiString):
    """スタッフの任意の業務連絡先を表す。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable():
            raise DomainValidationError("連絡先に制御文字を含めることはできません。")


class StaffRelationLabel(NonEmptyString):
    """所属区分・配属区分に使う業務ラベル（`relations.py` から逐語移設）。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable():
            raise DomainValidationError("区分に制御文字は使用できません。")
