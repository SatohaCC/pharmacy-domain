"""法人更新系（Command）のユースケース実装。"""

from datetime import UTC, date, datetime, timedelta, timezone

from app.application.corporate.contracts import (
    ChangeCorporationStatusInput,
    ChangeCorporationUsageStatusInput,
    CorporationHistoryItem,
    CorporationItem,
    RegisterCorporationInput,
    UpdateCorporationInput,
)
from app.application.corporate.mappers import (
    parse_category,
    parse_status,
    parse_usage_status,
    to_application_error,
    to_corporation_history_item,
    to_corporation_item,
)
from app.application.corporate.ports import CorporationUnitOfWorkFactory, TenantTemplateInitializer
from app.application.foundation.audit import AuditMetadata, normalize_evidence
from app.application.foundation.errors import (
    ApplicationBadRequestError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.domain.corporate.entities import Corporation
from app.domain.corporate.exceptions import (
    CorporationNotFoundError,
    DuplicateCorporateNumberError,
    DuplicateCorporationKeyError,
    InvalidCorporationTransitionError,
)
from app.domain.corporate.history import snapshot_for_revision
from app.domain.corporate.identifiers import CorporationId
from app.domain.corporate.primitives import (
    CorporateAddress,
    CorporateNumber,
    CorporationKey,
    CorporationName,
    RepresentativeName,
    derive_corporation_key,
)
from app.domain.corporate.value_objects import CorporationSnapshot, CorporationStatus
from app.domain.foundation.exceptions import DomainError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import EffectiveDateRange

_JAPAN_TIME = timezone(timedelta(hours=9))
_UPDATE_FIELDS = frozenset(
    {"name", "representative_name", "address", "corporate_number", "valid_to"}
)


def _effective_date(requested: date | None, today: date) -> date:
    if requested is None:
        return today
    if requested > today:
        raise DomainValidationError(
            "将来の効力日は指定できません。", details={"field": "effective_date"}
        )
    return requested


def _audit_metadata(
    evidence: str | None,
    recorded_by: str | None,
    *,
    required: bool = False,
) -> AuditMetadata:
    return AuditMetadata(
        evidence=normalize_evidence(evidence, required=required),
        recorded_by=recorded_by,
    )


def _next_recorded_time(clock_time: AwareDatetime, current: Corporation) -> AwareDatetime:
    previous = current.updated_at.value.astimezone(UTC)
    actual = clock_time.value.astimezone(UTC)
    return AwareDatetime(actual if actual > previous else previous + timedelta(microseconds=1))


class CorporationCommandService:
    """法人登録・基本情報更新・存続状態変更を担う Command サービス。"""

    def __init__(
        self,
        *,
        uow_factory: CorporationUnitOfWorkFactory,
        clock: Clock,
        id_generator: IdGenerator,
        template_initializer: TenantTemplateInitializer | None = None,
    ) -> None:
        self._uow_factory = uow_factory
        self._clock = clock
        self._id_generator = id_generator
        self._template_initializer = template_initializer

    def register_corporation(
        self,
        data: RegisterCorporationInput,
        *,
        corporation_id: str | None = None,
        now: datetime | None = None,
    ) -> CorporationItem:
        """新しい法人（または個人開設者）を登録する。"""
        resolved_now = now or self._clock.now()
        resolved_id = corporation_id if corporation_id is not None else self._id_generator.new_id()
        category = parse_category(data.category)
        usage_status = parse_usage_status(data.usage_status)

        try:
            corporate_number = (
                CorporateNumber.parse(data.corporate_number)
                if data.corporate_number is not None
                else None
            )
            explicit_key = (
                CorporationKey.parse(data.corporation_key)
                if data.corporation_key is not None
                else None
            )
            resolved_timestamp = AwareDatetime(resolved_now)
            today = resolved_now.astimezone(_JAPAN_TIME).date()
            effective_date = _effective_date(data.valid_from, today)
            audit = _audit_metadata(data.evidence, data.recorded_by)
            with self._uow_factory() as uow:
                if corporate_number is not None and uow.corporations.exists_by_corporate_number(
                    corporate_number
                ):
                    raise DuplicateCorporateNumberError()
                if explicit_key is not None:
                    if uow.corporations.exists_by_corporation_key(explicit_key):
                        raise DuplicateCorporationKeyError()
                    resolved_key = explicit_key
                else:
                    attempt = 0
                    while True:
                        seed = resolved_id if attempt == 0 else f"{resolved_id}:{attempt}"
                        candidate = derive_corporation_key(seed)
                        if not uow.corporations.exists_by_corporation_key(candidate):
                            resolved_key = candidate
                            break
                        attempt += 1

                corporation = Corporation.register(
                    id=CorporationId.parse(resolved_id),
                    corporation_key=resolved_key,
                    category=category,
                    name=CorporationName.parse(data.name),
                    representative_name=RepresentativeName.parse(data.representative_name),
                    corporate_number=corporate_number,
                    address=CorporateAddress.parse(data.address),
                    recorded_at=resolved_timestamp,
                    usage_status=usage_status,
                )
                revision = corporation.registration(
                    EffectiveDateRange(effective_date, data.valid_to)
                )
                uow.set_audit(audit)
                current_snapshot = uow.corporations.add(corporation, revision)
                uow.commit()
        except DomainError as exc:
            raise to_application_error(exc) from exc

        if self._template_initializer is not None:
            self._template_initializer.initialize_for_corporation(
                corporation.id.value, resolved_timestamp
            )

        return to_corporation_item(current_snapshot)

    def update_corporation(
        self,
        corporation_id: str,
        data: UpdateCorporationInput,
        *,
        now: datetime | None = None,
    ) -> CorporationItem:
        """既存法人の名称・所在地・法人番号・有効終了日を更新する。"""
        current_snapshot, _latest_record, _audit = self._record_profile_change(
            corporation_id, data.valid_from, data, correction=False, now=now
        )
        return to_corporation_item(current_snapshot)

    def correct_history(
        self, corporation_id: str, as_of: date, data: UpdateCorporationInput
    ) -> CorporationHistoryItem:
        """対象期間の基本情報を訂正し、それ以前の記録を保持する。"""
        _current_snapshot, history_snapshot, audit = self._record_profile_change(
            corporation_id, as_of, data, correction=True, now=None
        )
        return to_corporation_history_item(history_snapshot, audit=audit)

    def _record_profile_change(
        self,
        corporation_id: str,
        effective_date: date | None,
        data: UpdateCorporationInput,
        *,
        correction: bool,
        now: datetime | None,
    ) -> tuple[CorporationSnapshot, CorporationSnapshot, AuditMetadata]:
        allowed_fields = _UPDATE_FIELDS | {"valid_from"} if correction else _UPDATE_FIELDS
        provided = (
            data.provided_fields & allowed_fields if data.provided_fields is not None else None
        )
        clear_corporate_number = False
        if provided is not None:
            if not provided:
                raise ApplicationBadRequestError(
                    "更新する項目を 1 つ以上指定してください", code="EMPTY_UPDATE"
                )
            for field_name in provided:
                if getattr(data, field_name) is None:
                    if field_name == "corporate_number":
                        clear_corporate_number = True
                    elif field_name == "valid_to":
                        continue
                    else:
                        raise ApplicationBadRequestError(
                            f"更新項目 {field_name} に null は指定できません",
                            code="INVALID_UPDATE",
                        )

        try:
            parsed_id = CorporationId.parse(corporation_id)
            audit = _audit_metadata(data.evidence, data.recorded_by, required=correction)
            next_name = CorporationName.parse(data.name) if data.name is not None else None
            next_representative_name = (
                RepresentativeName.parse(data.representative_name)
                if data.representative_name is not None
                else None
            )
            next_address = (
                CorporateAddress.parse(data.address) if data.address is not None else None
            )
            next_corporate_number = (
                CorporateNumber.parse(data.corporate_number)
                if data.corporate_number is not None
                else None
            )
            valid_to_provided = (
                "valid_to" in provided if provided is not None else data.valid_to is not None
            )

            with self._uow_factory() as uow:
                current = uow.corporations.get(parsed_id)
                if current is None:
                    raise CorporationNotFoundError()
                if (
                    next_corporate_number is not None
                    and uow.corporations.exists_by_corporate_number(
                        next_corporate_number, exclude_id=parsed_id
                    )
                ):
                    raise DuplicateCorporateNumberError()
                clock_time = AwareDatetime(now or self._clock.now())
                today = clock_time.value.astimezone(_JAPAN_TIME).date()
                resolved_now = _next_recorded_time(clock_time, current)
                effective = _effective_date(effective_date, today)
                baseline = uow.corporations.get_at(current, effective)
                if correction:
                    revision = current.correct_history(
                        baseline=baseline,
                        recorded_at=resolved_now,
                        name=next_name,
                        representative_name=next_representative_name,
                        address=next_address,
                        corporate_number=next_corporate_number,
                        clear_corporate_number=clear_corporate_number,
                        valid_from=data.valid_from,
                        valid_to=data.valid_to,
                        update_valid_to=valid_to_provided,
                    )
                else:
                    revision = current.update_profile(
                        baseline=baseline,
                        effective_date=effective,
                        recorded_at=resolved_now,
                        name=next_name,
                        representative_name=next_representative_name,
                        address=next_address,
                        corporate_number=next_corporate_number,
                        clear_corporate_number=clear_corporate_number,
                        valid_to=data.valid_to,
                        update_valid_to=valid_to_provided,
                        use_current_usage_status=(effective == today),
                    )
                uow.set_audit(audit)
                current_snapshot = uow.corporations.save(
                    current, as_of_today=today, revision=revision
                )
                uow.commit()
        except DomainError as exc:
            raise to_application_error(exc) from exc

        return current_snapshot, snapshot_for_revision(current, revision), audit

    def change_status(
        self,
        corporation_id: str,
        data: ChangeCorporationStatusInput,
        *,
        now: datetime | None = None,
    ) -> CorporationItem:
        """法人の存続状態を変更する。"""
        next_status = parse_status(data.status)

        try:
            parsed_id = CorporationId.parse(corporation_id)
            surviving_id = (
                CorporationId.parse(data.surviving_corporation_id)
                if data.surviving_corporation_id is not None
                else None
            )
            audit = _audit_metadata(data.evidence, data.recorded_by)
            with self._uow_factory() as uow:
                current = uow.corporations.get(parsed_id)
                if current is None:
                    raise CorporationNotFoundError()
                clock_time = AwareDatetime(now or self._clock.now())
                today = clock_time.value.astimezone(_JAPAN_TIME).date()
                resolved_now = _next_recorded_time(clock_time, current)
                effective_date = _effective_date(data.effective_date, today)
                revision = current.change_status(
                    next_status,
                    baseline=uow.corporations.get_at(current, effective_date),
                    effective_date=effective_date,
                    recorded_at=resolved_now,
                    surviving_corporation_id=surviving_id,
                )
                if surviving_id is not None and audit.evidence is None:
                    raise ApplicationValidationError(
                        "存続法人を指定する合併には根拠が必要です。",
                        details={"field": "evidence"},
                    )
                if surviving_id is not None:
                    surviving = uow.corporations.get(surviving_id)
                    if surviving is None:
                        raise CorporationNotFoundError()
                    surviving_snapshot = uow.corporations.get_at(surviving, effective_date)
                    if surviving.status != CorporationStatus.ACTIVE or (
                        surviving_snapshot is not None
                        and surviving_snapshot.status != CorporationStatus.ACTIVE
                    ):
                        raise InvalidCorporationTransitionError(
                            "合併先の存続法人は存続（active）状態である必要があります。",
                            details={"surviving_corporation_id": surviving_id.value},
                        )
                uow.set_audit(audit)
                current_snapshot = uow.corporations.save(
                    current, as_of_today=today, revision=revision
                )
                uow.commit()
        except DomainError as exc:
            raise to_application_error(exc) from exc

        return to_corporation_item(current_snapshot, include_period=False)

    def change_usage_status(
        self,
        corporation_id: str,
        data: ChangeCorporationUsageStatusInput,
        *,
        now: datetime | None = None,
    ) -> CorporationItem:
        """法人のシステム利用状態を変更し、変更履歴と記録者を保存する。"""
        next_usage_status = parse_usage_status(data.usage_status)

        try:
            parsed_id = CorporationId.parse(corporation_id)
            audit = _audit_metadata(None, data.recorded_by)
            with self._uow_factory() as uow:
                current = uow.corporations.get(parsed_id)
                if current is None:
                    raise CorporationNotFoundError()
                clock_time = AwareDatetime(now or self._clock.now())
                today = clock_time.value.astimezone(_JAPAN_TIME).date()
                resolved_now = _next_recorded_time(clock_time, current)
                effective_date = today
                revision = current.record_usage_status_change(
                    next_usage_status,
                    baseline=uow.corporations.get_at(current, effective_date),
                    effective_date=effective_date,
                    recorded_at=resolved_now,
                )
                uow.set_audit(audit)
                current_snapshot = uow.corporations.save(
                    current, as_of_today=today, revision=revision
                )
                uow.commit()
        except DomainError as exc:
            raise to_application_error(exc) from exc

        return to_corporation_item(current_snapshot, include_period=False)
