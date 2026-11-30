"""スタッフの基本情報を表すドメインプリミティブ。"""

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import MaskedPiiString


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
