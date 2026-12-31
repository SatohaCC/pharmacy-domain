"""薬歴のドメイン値オブジェクト。"""

import re
import string
import unicodedata
from bisect import bisect_right
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum
from types import MappingProxyType
from typing import Self

from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import (
    DomainAuthorizationError,
    DomainConflictError,
    DomainValidationError,
)
from app.domain.foundation.primitives import AwareDatetime
from app.domain.medication_history.identifiers import CareEventId
from app.domain.medication_history.primitives import CheckItem, NsipsReceiptVersion
from app.domain.store.identifiers import StoreId


class NsipsChangePolicy(StrEnum):
    """完了後に外部 NSIPS データが変更されたときの方針。"""

    REOPEN = "reopen"
    KEEP_COMPLETED = "keep_completed"


class NsipsOperation(StrEnum):
    """NSIPS ファイル名先頭 1 文字（A/U/D/B）から判定される操作種別。"""

    REGISTER = "register"
    UPDATE = "update"
    DELETE = "delete"
    BULK = "bulk"


class NsipsImportStatus(StrEnum):
    """NSIPS 取込台帳の処理状態。"""

    RECEIVED = "received"
    APPLIED = "applied"
    FAILED = "failed"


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


class AuditCheckStatus(StrEnum):
    """処方監査における相互作用・重複・禁忌の確認結果区分。"""

    NO_ISSUE = "no_issue"
    NEEDS_CAUTION = "needs_caution"
    CONCERN = "concern"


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


def classify_concomitant_note_category(key: str) -> str:
    """薬歴の併用薬欄キーを OTC／併用薬の区分へ判定する。"""
    normalized = unicodedata.normalize("NFKC", key).lower()
    return "otc" if "市販薬" in normalized or "otc" in normalized else "concomitant"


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


FOOTER_KEYS: tuple[str, ...] = (
    "timeline",
    "summary",
    "inquiry",
    "prescription_matrix",
    "medication_usage_history",
    "lab_result",
    "prescription_audit",
    "remaining_medication",
)


@dataclass(frozen=True, slots=True)
class LabItem:
    """検査値マスタの1項目（名称・単位・基準範囲）。"""

    name: str
    unit: str = ""
    low: str = ""
    high: str = ""

    def __post_init__(self) -> None:
        if not self.name.strip() or len(self.name) > 60:
            raise DomainValidationError("検査値項目名は1〜60文字で指定してください。")
        if any(len(value) > 30 for value in (self.unit, self.low, self.high)):
            raise DomainValidationError("検査値の単位・基準値は30文字以内で指定してください。")


def normalize_lab_item_name(name: str) -> str:
    """検査項目名の同一性判定キーへ正規化する（NFKC・空白除去・小文字化）。"""
    return "".join(unicodedata.normalize("NFKC", name).split()).casefold()


@dataclass(frozen=True, slots=True)
class LabMeasuredValue:
    """検査値の測定数値（有限 Decimal・0以上1,000,000以下・小数4桁以内）。"""

    value: Decimal

    def __post_init__(self) -> None:
        if not isinstance(self.value, Decimal):
            raise DomainValidationError("測定値は数値で指定してください。")
        if not self.value.is_finite():
            raise DomainValidationError("測定値は有限の数値で指定してください。")
        if self.value < 0 or self.value > Decimal("1000000"):
            raise DomainValidationError("測定値は0以上1000000以下で指定してください。")
        if self.value.as_tuple().exponent < -4:  # type: ignore[operator]
            raise DomainValidationError("測定値は小数4桁以内で指定してください。")

    def format_canonical(self) -> str:
        """表示・永続化用の固定小数文字列を返す。"""
        return format(self.value, "f")


@dataclass(frozen=True, slots=True)
class StoreMasters:
    """店舗設定のマスタ系（検査値・問診票・今回記載欄）。"""

    lab_items: tuple[LabItem, ...] = ()
    questionnaire_items: tuple[str, ...] = ()
    current_entry_fields: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for label, items in (
            ("問診票マスタ", self.questionnaire_items),
            ("今回記載欄", self.current_entry_fields),
        ):
            if len(items) > 100 or len(items) != len(set(items)):
                raise DomainValidationError(f"{label}は重複なく100件以内で設定してください。")
            if any(not item.strip() or len(item) > 120 for item in items):
                raise DomainValidationError(f"{label}の項目は1〜120文字で指定してください。")
        names = [item.name for item in self.lab_items]
        if len(names) > 100 or len(names) != len(set(names)):
            raise DomainValidationError("検査値設定は重複なく100件以内で設定してください。")


@dataclass(frozen=True, slots=True)
class FooterItem:
    """患者詳細フッターの表示可否。並び順は列挙順で表す。"""

    key: str
    visible: bool

    def __post_init__(self) -> None:
        if self.key not in FOOTER_KEYS:
            raise DomainValidationError("フッター項目が不正です。")


def validate_footer(items: tuple[FooterItem, ...]) -> tuple[FooterItem, ...]:
    """フッター設定の重複・全非表示を拒否する。"""
    keys = [item.key for item in items]
    if len(keys) != len(set(keys)) or not any(item.visible for item in items):
        raise DomainValidationError("フッターは重複なく、少なくとも1項目を表示してください。")
    return items


@dataclass(frozen=True, slots=True)
class CareSettings:
    """設定された項目だけを保持し、未設定項目は上位から継承する。"""

    version: str | None
    checklists: Mapping[str, tuple[CheckItem, ...]]
    nsips_change_policy: NsipsChangePolicy | None
    masters: StoreMasters | None = None
    footer_display: tuple[FooterItem, ...] | None = None

    def __post_init__(self) -> None:
        for items in self.checklists.values():
            if len(items) > 40 or len(items) != len(set(items)):
                raise DomainValidationError(
                    "記載チェック項目は種別ごとに重複なく40件以内で設定してください。"
                )
        if self.footer_display is not None:
            validate_footer(self.footer_display)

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


_TRANSLATION = {
    **{code: code + 0x60 for code in range(0x3041, 0x3097)},
    **str.maketrans(string.ascii_uppercase, string.ascii_lowercase),
}


_TOKENS = re.compile(r'"[^"]*"|[^\s"]+|"')


type _Expression = tuple[tuple[str, ...], ...]


def normalize_text_for_keyword_search(text: str) -> str:
    """照合用に文字種と連続する空白をそろえる。"""
    return " ".join(unicodedata.normalize("NFKC", text).translate(_TRANSLATION).split())


def _invalid_query() -> DomainValidationError:
    return DomainValidationError(
        "本文キーワードは200文字・20トークン以内で、引用符と AND・OR の指定を確認してください。",
        code="INVALID_SEARCH_QUERY",
    )


def _parse_expression(raw: str) -> _Expression:
    tokens = list(_TOKENS.finditer(raw))
    if not 1 <= len(tokens) <= 20:
        raise _invalid_query()

    alternatives: list[tuple[str, ...]] = []
    terms: list[str] = []
    needs_term = True
    previous_end = -1
    for token in tokens:
        value = token.group()
        if value == '"' or token.start() == previous_end:
            raise _invalid_query()
        previous_end = token.end()
        quoted = value.startswith('"')
        term = normalize_text_for_keyword_search(value[1:-1] if quoted else value)
        if not term:
            raise _invalid_query()
        if not quoted and term in ("and", "or"):
            if needs_term:
                raise _invalid_query()
            if term == "or":
                alternatives.append(tuple(terms))
                terms.clear()
            needs_term = True
        else:
            terms.append(term)
            needs_term = False
    if needs_term:
        raise _invalid_query()
    return (*alternatives, tuple(terms))


def _excerpt(original: str, match_at: int, term_length: int, max_length: int) -> str:
    if len(original) <= max_length:
        return original
    if max_length <= 1:
        return "…"[: max(0, max_length)]
    if max_length == 2:
        return original[:1] + "…"

    def normalized_prefix_length(end: int) -> int:
        return len(normalize_text_for_keyword_search(original[:end]))

    # 正規化で文字数が変わるため、先頭からの照合位置を原文の位置へ戻す。
    positions = range(1, len(original) + 1)
    match_start = bisect_right(positions, match_at, key=normalized_prefix_length)
    match_end = bisect_right(positions, match_at + term_length - 1, key=normalized_prefix_length)
    context = max(0, (max_length - 2 - (match_end - match_start + 1)) // 2)
    start = max(0, min(match_start - context, len(original) - max_length + 1))
    prefix = "…" if start else ""
    end = start + max_length - len(prefix)
    suffix = "…" if end < len(original) else ""
    return prefix + original[start : end - len(suffix)] + suffix


@dataclass(frozen=True, slots=True)
class TextSearchQuery:
    """本文の語句・フレーズを AND と OR で組み合わせる検索条件。"""

    raw: str = field(repr=False)
    _expression: _Expression = field(init=False, repr=False)

    def __post_init__(self) -> None:
        if len(self.raw) > 200:
            raise _invalid_query()
        object.__setattr__(self, "_expression", _parse_expression(self.raw))

    @classmethod
    def parse(cls, raw: str) -> Self:
        return cls(raw)

    def _matching_terms(self, texts: tuple[str, ...]) -> tuple[str, ...]:
        return tuple(
            term
            for branch in self._expression
            if all(any(term in text for text in texts) for term in branch)
            for term in branch
        )

    def matches(self, entries: Mapping[str, str]) -> bool:
        """各語句は一項目内で照合し、AND は項目をまたいで評価する。"""
        texts = tuple(normalize_text_for_keyword_search(text) for text in entries.values())
        return bool(self._matching_terms(texts))

    def find_excerpt(self, entries: Mapping[str, str], max_length: int = 120) -> tuple[str, str]:
        """成立した条件の語句を最初に含む項目から原文の抜粋を返す。"""
        texts = tuple(normalize_text_for_keyword_search(text) for text in entries.values())
        terms = self._matching_terms(texts)
        for (item, original), text in zip(entries.items(), texts, strict=True):
            hit = min(
                ((pos, term) for term in terms if (pos := text.find(term)) >= 0),
                default=None,
            )
            if hit is not None:
                pos, term = hit
                return item, _excerpt(original, pos, len(term), max_length)
        return "", ""


class RevisionKind(StrEnum):
    """確定済み薬歴への追記・訂正の別。"""

    ADDENDUM = "addendum"
    CORRECTION = "correction"


def _validate_base_version(base_event_version: int) -> None:
    if isinstance(base_event_version, bool) or not isinstance(base_event_version, int):
        raise DomainValidationError("薬歴の版は整数で指定してください。")
    if base_event_version < 1:
        raise DomainValidationError("薬歴の版は1以上で指定してください。")


@dataclass(frozen=True, slots=True)
class NsipsDifferenceConfirmation:
    """完了後 NSIPS 変更で未完了へ戻したイベントの差分確認再完了レコード。

    記載修正が不要な場合に、確認対象受信版（``receipt_version``）の差分確認
    だけで再完了するための確認者・確認日時・対象版の記録。確定薬歴の記載
    内容そのものは変更しない。
    """

    event_id: CareEventId
    tenant_id: TenantId
    store_id: StoreId
    receipt_version: NsipsReceiptVersion
    confirmed_by: UserId
    confirmed_at: AwareDatetime
    base_event_version: int

    def __post_init__(self) -> None:
        _validate_base_version(self.base_event_version)

    def require_applicable(
        self,
        *,
        actor_store_id: StoreId,
        receipt_version: NsipsReceiptVersion,
        expected_version: int,
    ) -> None:
        """この確認を再完了に適用できる前提条件を検証する。

        記録元店舗以外の操作は認可違反、確認対象版のずれと版競合は競合
        として拒否する。
        """
        if actor_store_id != self.store_id:
            raise DomainAuthorizationError(
                "差分確認による再完了は記録元店舗でのみ行えます。",
                code="NSIPS_RECOMPLETE_OTHER_STORE",
            )
        if receipt_version != self.receipt_version:
            raise DomainConflictError(
                "確認対象の NSIPS 受信版が更新されています。",
                code="NSIPS_RECOMPLETE_VERSION_MISMATCH",
            )
        if expected_version != self.base_event_version:
            raise DomainConflictError(
                "薬歴の版が更新済みです。再読込してから再完了してください。",
                code="NSIPS_RECOMPLETE_CONFLICT",
            )


class CareEventRelationType(StrEnum):
    """イベント間関連の種別。"""

    RELATED = "related"
    FOLLOW_UP_SOURCE = "follow_up_source"
