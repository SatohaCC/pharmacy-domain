"""イベント、薬歴下書き、作成時に固定する設定。"""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Self

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainConflictError, DomainValidationError
from app.domain.foundation.identifiers import EntityId
from app.domain.foundation.primitives import AwareDatetime, NonEmptyString
from app.domain.store.identifiers import StoreId

if TYPE_CHECKING:
    from app.domain.medication_history.revisions import NsipsDifferenceConfirmation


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


class PatientListSortOrder(StrEnum):
    """患者一覧の表示順。"""

    RECENT_VISIT_DESC = "recent_visit_desc"
    NAME_ASC = "name_asc"
    PATIENT_ID_ASC = "patient_id_asc"


class PatientSex(StrEnum):
    """患者の性別区分（レセ電コードとの対応を保持する）。"""

    MALE = "male"
    FEMALE = "female"
    UNKNOWN = "unknown"

    @property
    def re_code(self) -> str | None:
        """レセ電 RE レコードの性別区分コードを返す。"""
        if self == PatientSex.MALE:
            return "1"
        if self == PatientSex.FEMALE:
            return "2"
        return None


class DailyProgressStatus(StrEnum):
    """日別患者一覧における各イベントの記載進捗区分。"""

    UNSTARTED = "unstarted"
    DRAFT = "draft"
    CONFIRMED = "confirmed"
    REOPEN_PENDING = "reopen_pending"


class CareStatusFilter(StrEnum):
    """薬歴から対象患者を抽出する業務条件・患者区分。"""

    UNCONFIRMED_TODAY = "unconfirmed_today"
    ONGOING_PRECAUTION = "ongoing_precaution"
    FOLLOW_UP_TODAY = "follow_up_today"
    PRIMARY_PHARMACIST_CONSENT = "primary_pharmacist_consent"
    SPECIFIC_MANAGEMENT_TARGET = "specific_management_target"


class DrugMatchCategory(StrEnum):
    """薬品名横断検索の一致区分。"""

    DISPENSED = "dispensed"
    NOTE_CONCOMITANT_OTC = "note_concomitant_otc"
    PROFILE_CONCOMITANT = "profile_concomitant"


@dataclass(frozen=True, slots=True)
class MedicationEntry:
    """検索対象となる処方・調剤薬または併用薬の 3 属性（販売名・一般名・成分名）。"""

    brand_name: str = ""
    generic_name: str = ""
    ingredient_name: str = ""
    drug_code: str = ""
    dosage: str = ""
    dose_per_time: str = ""
    frequency_per_day: str = ""
    days: str = ""
    dispensed_quantity: str = ""

    def __post_init__(self) -> None:
        values = (self.brand_name, self.generic_name, self.ingredient_name)
        if not any(value.strip() for value in values):
            raise DomainValidationError(
                "販売名・一般名・成分名のいずれかを1つ以上指定してください。"
            )
        if any(len(value) > 120 for value in values):
            raise DomainValidationError("薬品名の各項目は120文字以内で指定してください。")
        details = (
            self.drug_code,
            self.dosage,
            self.dose_per_time,
            self.frequency_per_day,
            self.days,
            self.dispensed_quantity,
        )
        if any(len(value) > 120 for value in details):
            raise DomainValidationError("薬品の明細項目は120文字以内で指定してください。")

    @property
    def display_name(self) -> str:
        """表示用の代表薬品名を返す。"""
        for value in (self.brand_name, self.generic_name, self.ingredient_name):
            stripped = value.strip()
            if stripped:
                return stripped
        return ""

    def matches_normalized(self, query_norm: str) -> bool:
        """正規化済み検索語が販売名・一般名・成分名のいずれかに部分一致するかを返す。"""
        return any(
            query_norm in normalize_patient_name_for_search(value)
            for value in (self.brand_name, self.generic_name, self.ingredient_name)
            if value
        )


def is_concomitant_note_key(key: str) -> bool:
    """薬歴記載項目のキーが併用薬・OTC・市販薬の記載区分かを判定する。"""
    normalized = unicodedata.normalize("NFKC", key).lower()
    return "併用薬" in normalized or "市販薬" in normalized or "otc" in normalized


def is_remaining_medication_note_key(key: str) -> bool:
    """薬歴記載項目のキーが残薬メモの記載区分かを判定する。"""
    return "残薬" in unicodedata.normalize("NFKC", key)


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


_PATIENT_PUBLIC_REF_RE = re.compile(r"^pat_[0-9a-f]{12}$")


def _validate_measure(
    value: Decimal | None, *, upper: Decimal, label: str, field_name: str, owner: object
) -> None:
    """身長・体重が有限値で範囲内かつ小数1桁までかを検証し、整数は Decimal へ揃える。"""
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, (Decimal, int)):
        raise DomainValidationError(f"{label}は数値で指定してください。")
    decimal_value = value if isinstance(value, Decimal) else Decimal(value)
    if not isinstance(value, Decimal):
        object.__setattr__(owner, field_name, decimal_value)
    if not decimal_value.is_finite():
        raise DomainValidationError(f"{label}は有限の数値で指定してください。")
    if decimal_value <= 0 or decimal_value > upper:
        raise DomainValidationError(f"{label}は0より大きく{upper}以下で指定してください。")
    if decimal_value != decimal_value.quantize(Decimal("0.1")):
        raise DomainValidationError(f"{label}は小数1桁までで指定してください。")


def _validate_clinical_profile_detail(profile: ClinicalProfile) -> None:
    """患者詳細で扱う公開参照キー・身長体重・住所電話・版番号の不変条件を検証する。"""
    if not isinstance(profile.public_ref, str) or (
        profile.public_ref != "" and _PATIENT_PUBLIC_REF_RE.match(profile.public_ref) is None
    ):
        raise DomainValidationError("患者公開参照キーの形式が不正です。")
    _validate_measure(
        profile.height_cm,
        upper=Decimal("300.0"),
        label="身長",
        field_name="height_cm",
        owner=profile,
    )
    _validate_measure(
        profile.weight_kg,
        upper=Decimal("500.0"),
        label="体重",
        field_name="weight_kg",
        owner=profile,
    )
    if not isinstance(profile.address, str) or len(profile.address) > 200:
        raise DomainValidationError("住所は200文字以内で指定してください。")
    if not isinstance(profile.phone, str) or len(profile.phone) > 30:
        raise DomainValidationError("電話番号は30文字以内で指定してください。")
    if (
        isinstance(profile.version, bool)
        or not isinstance(profile.version, int)
        or profile.version < 1
    ):
        raise DomainValidationError("版番号は1以上の整数で指定してください。")


@dataclass(frozen=True, slots=True)
class ClinicalProfile:
    """テナント共通の患者頭書きおよび基本識別属性。"""

    allergies: tuple[str, ...] = field(repr=False)
    adverse_reactions: tuple[str, ...] = field(repr=False)
    full_name: str = ""
    full_name_kana: str = ""
    birth_date: date | None = None
    sex: PatientSex = PatientSex.UNKNOWN
    has_ongoing_precaution: bool = False
    updated_at: AwareDatetime | None = None
    concomitant_medications: tuple[MedicationEntry, ...] = field(default=(), repr=False)

    primary_pharmacist_consent_store_id: StoreId | None = None
    primary_pharmacist_consent_from: date | None = None
    primary_pharmacist_consent_to: date | None = None
    specific_management_target: bool = False
    specific_management_valid_from: date | None = None
    specific_management_valid_to: date | None = None
    public_ref: str = ""
    height_cm: Decimal | None = None
    weight_kg: Decimal | None = None
    address: str = ""
    phone: str = ""
    version: int = 1

    def __post_init__(self) -> None:
        """頭書きに記録する期間の開始日と終了日の順序を検証する。"""
        _validate_clinical_profile_detail(self)
        if (
            self.primary_pharmacist_consent_from is not None
            and self.primary_pharmacist_consent_to is not None
            and self.primary_pharmacist_consent_from > self.primary_pharmacist_consent_to
        ):
            raise DomainValidationError("かかりつけ同意の開始日は終了日以前にしてください。")
        if (
            self.specific_management_valid_from is not None
            and self.specific_management_valid_to is not None
            and self.specific_management_valid_from > self.specific_management_valid_to
        ):
            raise DomainValidationError("特定管理指導の有効開始日は終了日以前にしてください。")

    def care_statuses_on(
        self, today: date, target_stores: tuple[StoreId, ...]
    ) -> set[CareStatusFilter]:
        """頭書きから基準日に該当する区分を返す。"""
        statuses: set[CareStatusFilter] = set()
        if self.has_ongoing_precaution:
            statuses.add(CareStatusFilter.ONGOING_PRECAUTION)
        if (
            self.primary_pharmacist_consent_store_id in target_stores
            and self.primary_pharmacist_consent_from is not None
            and self.primary_pharmacist_consent_from <= today
            and (
                self.primary_pharmacist_consent_to is None
                or today <= self.primary_pharmacist_consent_to
            )
        ):
            statuses.add(CareStatusFilter.PRIMARY_PHARMACIST_CONSENT)
        if (
            self.specific_management_target
            and (
                self.specific_management_valid_from is None
                or self.specific_management_valid_from <= today
            )
            and (
                self.specific_management_valid_to is None
                or today <= self.specific_management_valid_to
            )
        ):
            statuses.add(CareStatusFilter.SPECIFIC_MANAGEMENT_TARGET)
        return statuses

    def age_on(self, target_date: date) -> int | None:
        """基準日における満年齢を返す。未設定または基準日より後の生年月日は None。"""
        if self.birth_date is None or self.birth_date > target_date:
            return None
        years = target_date.year - self.birth_date.year
        before_birthday = (target_date.month, target_date.day) < (
            self.birth_date.month,
            self.birth_date.day,
        )
        return years - 1 if before_birthday else years


def normalize_patient_name_for_search(text: str) -> str:
    """患者氏名検索用の正規化文字列（NFKC・空白除去・カナ統一・小文字化）を返す。"""
    nfkc = unicodedata.normalize("NFKC", text)
    chars: list[str] = []
    for ch in nfkc:
        if ch.isspace():
            continue
        code = ord(ch)
        if 0x3041 <= code <= 0x3096:
            chars.append(chr(code + 0x60))
        else:
            chars.append(ch)
    return "".join(chars).lower()


def matches_patient_list_query(profile: ClinicalProfile, raw_query: str) -> bool:
    """患者一覧の検索語が氏名または生年月日に一致するかを判定する。"""
    query = normalize_patient_name_for_search(raw_query)
    if not query:
        return True
    if any(
        query in normalize_patient_name_for_search(name)
        for name in (profile.full_name, profile.full_name_kana)
    ):
        return True
    if profile.birth_date is None:
        return False
    birth_date = profile.birth_date.isoformat()
    return query in (birth_date, birth_date.replace("-", "/"), birth_date.replace("-", ""))


@dataclass(frozen=True, slots=True)
class PatientNameQuery:
    """患者氏名検索の入力語（正規化後 2〜100 文字）。"""

    raw: str = field(repr=False)
    normalized: str = field(repr=False)

    @classmethod
    def parse(cls, value: str) -> Self:
        normalized = normalize_patient_name_for_search(value)
        if len(normalized) < 2:
            raise DomainValidationError(
                "患者氏名は空白を除いて2文字以上で入力してください。",
                code="SEARCH_QUERY_TOO_SHORT",
            )
        if len(normalized) > 100:
            raise DomainValidationError("患者氏名は100文字以内で入力してください。")
        return cls(raw=value, normalized=normalized)

    def matches(self, profile: ClinicalProfile) -> bool:
        """漢字氏名またはカナ氏名の正規化文字列に部分一致するかを返す。"""
        full_name = normalize_patient_name_for_search(profile.full_name)
        full_name_kana = normalize_patient_name_for_search(profile.full_name_kana)
        return self.normalized in full_name or self.normalized in full_name_kana


@dataclass(frozen=True, slots=True)
class DrugNameQuery:
    """薬品名横断検索の入力語（正規化後 2〜100 文字）。"""

    raw: str = field(repr=False)
    normalized: str = field(repr=False)

    @classmethod
    def parse(cls, value: str) -> Self:
        normalized = normalize_patient_name_for_search(value)
        if len(normalized) < 2:
            raise DomainValidationError(
                "薬品名は空白を除いて2文字以上で入力してください。",
                code="SEARCH_QUERY_TOO_SHORT",
            )
        if len(normalized) > 100:
            raise DomainValidationError("薬品名は100文字以内で入力してください。")
        return cls(raw=value, normalized=normalized)

    def matches_entry(self, entry: MedicationEntry) -> bool:
        """構造化薬品エントリのいずれかの属性に部分一致するかを返す。"""
        return entry.matches_normalized(self.normalized)

    def matches_text(self, text: str) -> bool:
        """薬歴記載テキストの正規化文字列に部分一致するかを返す。"""
        return self.normalized in normalize_patient_name_for_search(text)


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


@dataclass(frozen=True, slots=True, kw_only=True)
class ClinicalProfileSnapshot:
    """薬歴確定時点の患者頭書きを保持する不変の値。"""

    allergies: tuple[str, ...] = field(repr=False)
    adverse_reactions: tuple[str, ...] = field(repr=False)
    concomitant_medications: tuple[MedicationEntry, ...] = field(default=(), repr=False)
    has_ongoing_precaution: bool = False
    captured_at: AwareDatetime

    @classmethod
    def from_profile(cls, profile: ClinicalProfile, *, captured_at: AwareDatetime) -> Self:
        return cls(
            allergies=profile.allergies,
            adverse_reactions=profile.adverse_reactions,
            concomitant_medications=profile.concomitant_medications,
            has_ongoing_precaution=profile.has_ongoing_precaution,
            captured_at=captured_at,
        )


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
    nsips_receipt_version: int | None = None
    reopen_pending: bool = False
    nsips_change_visible: bool = False
    scheduled_at: AwareDatetime | None = None
    is_scheduled_only: bool = False
    dispensed_medications: tuple[MedicationEntry, ...] = field(default=(), repr=False)
    clinical_profile_snapshot: ClinicalProfileSnapshot | None = field(default=None, repr=False)
    public_ref: str = ""
    source_content_hash: str | None = None

    def __post_init__(self) -> None:
        if self.is_scheduled_only and self.scheduled_at is None:
            raise DomainValidationError("未実施予定イベントには予定日時が必須です。")
        if self.is_scheduled_only and (self.draft is not None or self.confirmed_at is not None):
            raise DomainValidationError("未実施予定イベントは下書き・確定状態を持てません。")
        if self.confirmed_at is None and self.clinical_profile_snapshot is not None:
            raise DomainValidationError(
                "未確定イベントは指導当時の頭書きスナップショットを持てません。"
            )

    @property
    def is_unexecuted_schedule(self) -> bool:
        """予定単独で登録された未実施の予定イベントかどうかを返す。"""
        return self.is_scheduled_only

    @property
    def reference_at(self) -> AwareDatetime:
        """日別一覧における基準時刻（受付・相談は発生時刻、未実施予定は予定時刻）を返す。"""
        if self.is_scheduled_only and self.scheduled_at is not None:
            return self.scheduled_at
        return self.occurred_at

    @property
    def progress_status(self) -> DailyProgressStatus:
        """日別一覧で表示する記載進捗を返す。"""
        if self.confirmed_at is not None:
            return (
                DailyProgressStatus.REOPEN_PENDING
                if self.reopen_pending
                else DailyProgressStatus.CONFIRMED
            )
        if self.draft is not None:
            return DailyProgressStatus.DRAFT
        return DailyProgressStatus.UNSTARTED

    def is_future_scheduled(self, now: AwareDatetime) -> bool:
        """現在時点より未来の未実施予定イベントかどうかを返す。"""
        return (
            self.is_scheduled_only
            and self.scheduled_at is not None
            and self.scheduled_at.value > now.value
        )

    def _reject_if_future(self, now: AwareDatetime, action: str) -> None:
        if self.is_future_scheduled(now) or self.occurred_at.value > now.value:
            raise DomainValidationError(
                f"未来日時の予定・実績イベントは{action}できません。",
                code="FUTURE_DATETIME_NOT_ALLOWED",
            )

    def _require_pending_version(self, version: int) -> None:
        if self.version != version or self.confirmed_at is not None:
            raise DomainConflictError("薬歴の版が更新済み、または確定済みです。")

    @property
    def is_completed(self) -> bool:
        """完了として扱うかどうかを返す。差分確認待ちの再オープンは未完了扱いとする。"""
        return self.confirmed_at is not None and not self.reopen_pending

    def record_draft(
        self,
        draft: MedicationDraft,
        version: int,
        *,
        now: AwareDatetime | None = None,
        occurred_at: AwareDatetime | None = None,
    ) -> CareEvent:
        self._require_pending_version(version)
        if now is not None:
            self._reject_if_future(now, "下書き登録")
        if self.is_scheduled_only:
            # 予定単独イベントの実施時は scheduled_at を保持し occurred_at に実施日時を保存する。
            actual_at = (
                occurred_at
                if occurred_at is not None
                else (now if now is not None else self.occurred_at)
            )
            if now is not None and actual_at.value > now.value:
                raise DomainValidationError(
                    "未来日時の実施日時は指定できません。",
                    code="FUTURE_DATETIME_NOT_ALLOWED",
                )
            return replace(
                self,
                draft=draft,
                occurred_at=actual_at,
                is_scheduled_only=False,
                version=self.version + 1,
            )
        if occurred_at is not None:
            raise DomainValidationError("実績イベントの発生日時は下書き保存で変更できません。")
        return replace(self, draft=draft, version=self.version + 1)

    def confirm(
        self,
        actor_id: UserId,
        at: AwareDatetime,
        version: int,
        acknowledge_missing: bool,
        *,
        clinical_profile_snapshot: ClinicalProfileSnapshot | None = None,
    ) -> CareEvent:
        self._require_pending_version(version)
        self._reject_if_future(at, "確定")
        if self.draft is None:
            raise DomainConflictError("下書きが作成されていません。")
        if not acknowledge_missing and any(
            not self.draft.entries.get(item, "").strip() for item in self.settings.checklist
        ):
            raise DomainConflictError(
                "不足している記載チェック項目を確認してください。",
                code="CARE_CHECK_ITEMS_MISSING",
            )
        return replace(
            self,
            confirmed_by=actor_id,
            confirmed_at=at,
            version=self.version + 1,
            clinical_profile_snapshot=clinical_profile_snapshot,
        )

    def apply_nsips_change(self, receipt_version: int, version: int) -> CareEvent:
        """NSIPS 再受信を反映し、完了後の変更時は設定方針に従い状態を遷移させる。

        未確定イベントでは受信版の記録のみ行う。確定済みイベントでは、
        ``REOPEN`` 方針なら差分確認待ち（未完了扱い）へ戻し、
        ``KEEP_COMPLETED`` 方針なら完了を維持したまま変更表示を残す。
        薬剤師の記載・確定情報は上書きしない。版のずれは競合として拒否する。
        """
        if not isinstance(receipt_version, bool) and isinstance(receipt_version, int):
            valid_receipt = receipt_version >= 1
        else:
            valid_receipt = False
        if not valid_receipt:
            raise DomainValidationError("NSIPS 受信版は1以上で指定してください。")
        if self.version != version:
            raise DomainConflictError("薬歴の版が更新済みです。再読込してから反映してください。")
        if self.nsips_receipt_version is not None and receipt_version <= self.nsips_receipt_version:
            raise DomainConflictError("NSIPS 受信版は最新の受信版より新しい版を指定してください。")
        if self.confirmed_at is None:
            return replace(self, nsips_receipt_version=receipt_version, version=self.version + 1)
        if self.settings.nsips_change_policy == NsipsChangePolicy.KEEP_COMPLETED:
            return replace(
                self,
                nsips_receipt_version=receipt_version,
                nsips_change_visible=True,
                version=self.version + 1,
            )
        return replace(
            self,
            nsips_receipt_version=receipt_version,
            reopen_pending=True,
            version=self.version + 1,
        )

    def apply_csv_overwrite(
        self,
        *,
        occurred_at: AwareDatetime,
        dispensed_medications: tuple[MedicationEntry, ...],
        source_content_hash: str,
        nsips_receipt_version: int,
    ) -> CareEvent:
        """CSV再送による上書きを反映した新しいイベントを返す。

        未確定イベントでは内容を置き換える。確定済みイベントでは再完了フローに
        従い差分確認待ち（未完了扱い）へ戻す。受信版を通番で進め、再完了の照合に使う。
        版の競合は永続化時の版ガードで拒否する。
        """
        return replace(
            self,
            occurred_at=occurred_at,
            dispensed_medications=dispensed_medications,
            source_content_hash=source_content_hash,
            nsips_receipt_version=nsips_receipt_version,
            reopen_pending=True if self.confirmed_at is not None else self.reopen_pending,
            version=self.version + 1,
        )

    def reconfirm_nsips_difference(
        self, confirmation: NsipsDifferenceConfirmation, version: int
    ) -> CareEvent:
        """差分確認による再完了を反映し、未完了扱いを解消する新しいイベントを返す。

        記載修正が不要な場合に、確認対象受信版の差分確認だけで再完了する。
        記載内容自体は変更しない。対象外の状態・版のずれは拒否する。
        """
        if self.confirmed_at is None or not self.reopen_pending:
            raise DomainConflictError(
                "差分確認による再完了は未完了へ戻された確定済みイベントでのみ行えます。",
                code="NSIPS_RECOMPLETE_NOT_PENDING",
            )
        if confirmation.event_id != self.id or confirmation.tenant_id != self.tenant_id:
            raise DomainConflictError(
                "差分確認の対象イベントが一致しません。",
                code="NSIPS_RECOMPLETE_EVENT_MISMATCH",
            )
        if (
            confirmation.receipt_version.value != self.nsips_receipt_version
            or self.nsips_receipt_version is None
        ):
            raise DomainConflictError(
                "確認対象の NSIPS 受信版が更新されています。",
                code="NSIPS_RECOMPLETE_VERSION_MISMATCH",
            )
        if version != self.version:
            raise DomainConflictError("薬歴の版が更新済みです。再読込してから再完了してください。")
        if confirmation.base_event_version != self.version:
            raise DomainConflictError(
                "差分確認の基準版が薬歴の版と一致しません。",
                code="NSIPS_RECOMPLETE_CONFLICT",
            )
        return replace(self, reopen_pending=False, version=self.version + 1)
