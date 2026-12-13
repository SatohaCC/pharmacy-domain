"""イベント、薬歴下書き、作成時に固定する設定。"""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from types import MappingProxyType

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.identifiers import EntityId
from app.domain.foundation.primitives import AwareDatetime, NonEmptyString
from app.domain.store.identifiers import StoreId


@dataclass(frozen=True, slots=True)
class CarePatientId(EntityId):
    """患者情報を法人内で参照するための ID。"""


@dataclass(frozen=True, slots=True)
class CareEventId(EntityId):
    """薬歴記載が属するイベント ID。"""


class NsipsChangePolicy(StrEnum):
    """完了後に外部 NSIPS データが変更されたときの方針。"""

    REOPEN = "reopen"
    KEEP_COMPLETED = "keep_completed"


class HistoryOrder(StrEnum):
    """本人の薬歴一覧表示順。"""

    NEWEST_FIRST = "newest_first"
    OLDEST_FIRST = "oldest_first"


COMMON_EVENT_TYPES: Mapping[str, str] = MappingProxyType(
    {
        "prescription": "処方箋受付",
        "in_person": "来局相談",
        "phone": "電話相談",
        "otc": "OTC相談",
        "follow_up": "フォローアップ",
        "home_visit": "在宅訪問",
    }
)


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


@dataclass(frozen=True, slots=True)
class CareSettings:
    """設定された項目だけを保持し、未設定項目は上位から継承する。"""

    version: str | None
    checklists: Mapping[str, tuple[CheckItem, ...]]
    nsips_change_policy: NsipsChangePolicy | None

    def __post_init__(self) -> None:
        for items in self.checklists.values():
            if len(items) > 40 or len(items) != len(set(items)):
                raise DomainValidationError(
                    "記載チェック項目は種別ごとに重複なく40件以内で設定してください。"
                )

    def resolve(self, override: CareSettings, event_type_id: str) -> ResolvedCareSettings:
        return ResolvedCareSettings(
            self.version,
            override.version,
            override.checklists.get(event_type_id, self.checklists.get(event_type_id, ())),
            override.nsips_change_policy or self.nsips_change_policy or NsipsChangePolicy.REOPEN,
        )


@dataclass(frozen=True, slots=True)
class ResolvedCareSettings:
    """イベント作成時点の版と適用値。"""

    corporation_version: str | None
    store_version: str | None
    checklist: tuple[CheckItem, ...]
    nsips_change_policy: NsipsChangePolicy


@dataclass(frozen=True, slots=True)
class CustomEventType:
    """法人内のイベント種別。利用停止後も既存イベントが参照する。"""

    id: str
    name: EventTypeName
    active: bool


@dataclass(frozen=True, slots=True)
class ClinicalProfile:
    """テナント共通の患者頭書き。"""

    allergies: tuple[str, ...] = field(repr=False)
    adverse_reactions: tuple[str, ...] = field(repr=False)


@dataclass(frozen=True, slots=True)
class MedicationDraft:
    """イベントに一件だけ存在する薬歴記載。"""

    author_id: UserId
    entries: Mapping[CheckItem, str] = field(repr=False)
    on_behalf_of_user_id: UserId | None = None

    def __post_init__(self) -> None:
        if len(self.entries) > 80 or any(len(value) > 8000 for value in self.entries.values()):
            raise DomainValidationError(
                "記載は80項目以内、各項目は8000文字以内で入力してください。"
            )
        if self.on_behalf_of_user_id is not None and self.on_behalf_of_user_id == self.author_id:
            raise DomainValidationError("代行入力の対象者には入力者本人以外を指定してください。")


@dataclass(frozen=True, slots=True)
class CareEvent:
    """イベントと薬歴記載の確定を一緒に管理する。"""

    id: CareEventId
    tenant_id: TenantId
    patient_id: CarePatientId
    store_id: StoreId
    event_type_id: str
    event_type_name: str
    occurred_at: AwareDatetime
    created_at: AwareDatetime
    created_by: UserId
    settings: ResolvedCareSettings
    version: int = 1
    draft: MedicationDraft | None = field(default=None, repr=False)
    confirmed_by: UserId | None = None
    confirmed_at: AwareDatetime | None = None

    def _require_pending_version(self, version: int) -> None:
        if self.version != version or self.confirmed_at is not None:
            raise DomainConflictError("薬歴の版が更新済み、または確定済みです。")

    def record_draft(self, draft: MedicationDraft, version: int) -> CareEvent:
        self._require_pending_version(version)
        return replace(self, draft=draft, version=self.version + 1)

    def confirm(
        self, actor_id: UserId, at: AwareDatetime, version: int, acknowledge_missing: bool
    ) -> CareEvent:
        self._require_pending_version(version)
        if self.draft is None:
            raise DomainConflictError("下書きが作成されていません。")
        if not acknowledge_missing and any(
            not self.draft.entries.get(item, "").strip() for item in self.settings.checklist
        ):
            raise DomainConflictError(
                "不足している記載チェック項目を確認してください。",
                code="CARE_CHECK_ITEMS_MISSING",
            )
        return replace(self, confirmed_by=actor_id, confirmed_at=at, version=self.version + 1)
