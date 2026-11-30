"""法人テナントに属するスタッフの基本情報。"""

from dataclasses import dataclass, replace

from app.domain.auth.identifiers import UserId
from app.domain.corporate.identifiers import CorporationId
from app.domain.staff.identifiers import StaffId
from app.domain.staff.primitives import StaffContact, StaffNamePart


@dataclass(frozen=True, slots=True)
class Staff:
    """ログイン主体と区別してスタッフの人物情報を保持する。"""

    id: StaffId
    corporation_id: CorporationId
    user_id: UserId
    family_name: StaffNamePart
    given_name: StaffNamePart
    contact: StaffContact | None
    active: bool = True

    def change_profile(
        self, family_name: StaffNamePart, given_name: StaffNamePart, contact: StaffContact | None
    ) -> Staff:
        """所属と対応するアカウントを維持したまま基本情報を更新する。"""
        return replace(self, family_name=family_name, given_name=given_name, contact=contact)

    def deactivate(self) -> Staff:
        """過去記録からの参照を維持したまま利用停止にする。"""
        return replace(self, active=False)
