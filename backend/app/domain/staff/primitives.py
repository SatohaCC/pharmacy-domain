"""スタッフの基本情報を表すドメインプリミティブ。"""

from app.domain.foundation.exceptions import DomainValidationError
from app.domain.foundation.primitives import MaskedPiiString, NonEmptyString


# 以下は `professional_development.py` からの逐語移設である。
class DevelopmentTitle(NonEmptyString):
    """研修名・認定資格名・地域活動名。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 150:
            raise DomainValidationError(
                "実績または資格更新の名称は150文字以内の表示可能な文字列で指定してください。",
                details={"field": "title"},
            )


class OrganizerName(NonEmptyString):
    """主催者または認定機関の名称。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 150:
            raise DomainValidationError(
                "主催者・認定機関は150文字以内の表示可能な文字列で指定してください。",
                details={"field": "organizer"},
            )


class EvaluationFramework(NonEmptyString):
    """実績を利用する評価制度の区分名。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 100:
            raise DomainValidationError(
                "利用する評価制度は100文字以内の表示可能な文字列で指定してください。",
                details={"field": "evaluation_framework"},
            )


class EvidenceReference(NonEmptyString):
    """証憑番号・保管場所・URL などの根拠情報。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 255:
            raise DomainValidationError(
                "証憑情報は255文字以内の表示可能な文字列で指定してください。",
                details={"field": "evidence_reference"},
            )


class VerificationNote(NonEmptyString):
    """確認または差戻し時の補足メモ。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 500:
            raise DomainValidationError(
                "確認メモは500文字以内の表示可能な文字列で指定してください。",
                details={"field": "verification_note"},
            )


# 以下は `qualifications.py` からの逐語移設である。
class QualificationKind(NonEmptyString):
    """資格を分類する名称。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 100:
            raise DomainValidationError("資格種別を確認してください。", details={"field": "kind"})


class QualificationIdentifier(MaskedPiiString):
    """資格の登録番号等を表す。"""

    def validate(self) -> None:
        super().validate()
        if not self.value.isprintable() or len(self.value) > 100:
            raise DomainValidationError(
                "資格の識別情報を確認してください。", details={"field": "identifier"}
            )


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
