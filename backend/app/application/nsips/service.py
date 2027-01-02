"""NSIPS 取込・台帳閲覧・再処理のユースケース。"""

import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC
from typing import Literal, NoReturn, cast

from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationAuthorizationError,
    ApplicationConflictError,
    ApplicationError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.nsips.contracts import (
    NsipsCsvImportView,
    NsipsCsvReceiptResult,
    NsipsImportFileView,
    NsipsImportStatusLiteral,
    NsipsIngestResponse,
    NsipsOperationLiteral,
    nsips_import_file_id_context,
)
from app.application.nsips.ports import (
    NsipsActorContext,
    NsipsAppliedEventSummary,
    NsipsImportFileRepository,
    NsipsUnitOfWork,
    NsipsUnitOfWorkFactory,
)
from app.application.nsips.reception import (
    CsvRowError,
    NsipsCsvParser,
    NsipsCsvValidationError,
    NsipsFileNameParser,
    ParsedNsipsCsv,
    ParsedNsipsFileName,
    ReceptionParser,
)
from app.application.tenant_access.contracts import (
    TenantOperationLiteral,
    is_tenant_operation_allowed_in_store_mode,
)
from app.domain.auth.identifiers import TenantId, UserId
from app.domain.foundation.exceptions import DomainError, DomainValidationError
from app.domain.foundation.primitives import AwareDatetime
from app.domain.foundation.value_objects import JAPAN_TIME
from app.domain.medication_history.identifiers import CareEventId, CarePatientId
from app.domain.nsips.entities import NsipsImportFile
from app.domain.nsips.identifiers import NsipsImportFileId
from app.domain.nsips.primitives import NsipsFailureReason, NsipsFileId, NsipsFileName
from app.domain.nsips.value_objects import NsipsImportStatus, NsipsOperation
from app.domain.store.identifiers import StoreId


def _canonical_json_equal(left: str, right: str) -> bool:
    """空白やキー順の差を無視して 2 つの JSON 文字列が論理的に同一か判定する。"""
    if left == right:
        return True
    try:
        return bool(json.loads(left) == json.loads(right))
    except ValueError:
        return False


def _deny() -> ApplicationAuthorizationError:
    return ApplicationAuthorizationError("指定された操作を行う権限がありません。")


class _NsipsTargetNotFoundError(Exception):
    """内部制御例外: 更新・削除の対象となる適用済み登録を特定できない。"""


_NSIPS_TARGET_NOT_FOUND_MESSAGE = "更新対象の適用済み登録が見つかりません。"


def _nsips_target_not_found(import_file_id: str) -> ApplicationNotFoundError:
    return ApplicationNotFoundError(
        _NSIPS_TARGET_NOT_FOUND_MESSAGE,
        code="NSIPS_TARGET_RECEPTION_NOT_FOUND",
        details={"import_file_id": import_file_id},
    )


_NSIPS_SAFE_CONFLICT_MESSAGES = frozenset(
    {
        "同じ受付番号で異なる受付データが登録済みです。",
        "同じ保険証情報が別の患者に紐付いています。",
        "同じレセコン患者番号が別の患者に紐付いています。",
        "患者頭書きが見つかりません。",
    }
)


def _nsips_failure_reason(exc: ApplicationError) -> str:
    """失敗台帳へ残す安全な失敗理由（生データ・患者識別子を含めない固定文）。"""
    if exc.code == "NSIPS_TARGET_RECEPTION_NOT_FOUND":
        return _NSIPS_TARGET_NOT_FOUND_MESSAGE
    if isinstance(exc, ApplicationConflictError):
        if exc.message in _NSIPS_SAFE_CONFLICT_MESSAGES:
            return exc.message
        return "受付データの競合が発生しました。"
    if exc.code == "NSIPS_CSV_UNSUPPORTED_COLUMNS":
        return "CSVの列数が未登録のバージョンです。"
    if isinstance(exc, NsipsCsvValidationError):
        return "CSVの検証に失敗しました。"
    return "受付データの形式が正しくありません。"


def _nsips_failure_kind(exc: ApplicationError) -> Literal["validation", "conflict", "not_found"]:
    """失敗の再送可否を決める種別を返す（競合のみ再処理し他は保存結果を返す）。"""
    if isinstance(exc, ApplicationNotFoundError):
        return "not_found"
    if isinstance(exc, ApplicationConflictError):
        return "conflict"
    return "validation"


def _with_import_file_id(
    exc: NsipsCsvValidationError, import_file_id: str
) -> NsipsCsvValidationError:
    details = dict(exc.details)
    details["import_file_id"] = import_file_id
    return NsipsCsvValidationError(
        exc.message, code=exc.code, row_errors=exc.row_errors, details=details
    )


def _resolve_actor(
    uow: NsipsUnitOfWork,
    actor_id: str,
    tenant_id: str,
    now: AwareDatetime,
) -> NsipsActorContext:
    """NSIPS Port の宣言契約だけから法人主体を解決する。"""
    parsed_tenant = TenantId.parse(tenant_id)
    actor = uow.users.get_by_id(UserId.parse(actor_id))

    def _scope_matches(scope_type: str, scope_tenant_id: TenantId | None) -> bool:
        return scope_type == "tenant" and scope_tenant_id == parsed_tenant

    if (
        actor is None
        or not actor.is_active_at(now)
        or not _scope_matches(actor.affiliation.scope_type, actor.affiliation.tenant_id)
    ):
        raise ApplicationAuthorizationError(
            "有効な法人アカウントが必要です。",
            code="INSUFFICIENT_PERMISSION_SCOPE",
        )
    return NsipsActorContext(user=actor, tenant_id=parsed_tenant)


def _require_store(
    uow: NsipsUnitOfWork,
    ctx: NsipsActorContext,
    store: StoreId,
    operation: TenantOperationLiteral,
    now: AwareDatetime,
) -> None:
    record = uow.tenant_access.get_store_access_record(store)
    if (
        record is None
        or record.tenant_id != ctx.tenant_id
        or not is_tenant_operation_allowed_in_store_mode(
            operation, uow.tenant_access.store_access_mode(record)
        )
    ):
        raise _deny()
    _require_permission(uow, ctx, operation, store, now)


def _require_permission(
    uow: NsipsUnitOfWork,
    ctx: NsipsActorContext,
    operation: TenantOperationLiteral,
    store: StoreId | None,
    now: AwareDatetime,
) -> None:
    perm = uow.tenant_access.get_active_permission(ctx.tenant_id, ctx.user.id, operation, store)
    if perm is None or not perm.is_active_at(now):
        raise _deny()


class NsipsImportService:
    """NSIPS 受信ファイルの取込と台帳管理を扱う。"""

    def __init__(
        self,
        uow: NsipsUnitOfWorkFactory,
        clock: Clock,
        ids: IdGenerator,
        parser: ReceptionParser,
        csv_parser: NsipsCsvParser,
        file_name_parser: NsipsFileNameParser,
    ) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids
        self._parser = parser
        self._csv_parser = csv_parser
        self._file_name_parser = file_name_parser

    @contextmanager
    def _operation(
        self, actor_id: str, tenant_id: str
    ) -> Iterator[tuple[NsipsUnitOfWork, NsipsActorContext, AwareDatetime]]:
        try:
            with self._uow() as uow:
                now = AwareDatetime(self._clock.now().astimezone(UTC))
                ctx = _resolve_actor(uow, actor_id, tenant_id, now)
                yield uow, ctx, now
        except DomainError as exc:
            raise from_domain_error(exc) from exc

    def import_reception(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        file_name: str,
        raw_payload: str,
    ) -> NsipsIngestResponse:
        try:
            return self._import_reception_once(
                actor_id, tenant_id, store_id, file_name, raw_payload
            )
        except ApplicationConflictError as exc:
            if exc.code != "NSIPS_IMPORT_CONFLICT":
                raise
            return self._replay_reception_after_conflict(
                actor_id, tenant_id, store_id, file_name, raw_payload, cause=exc
            )

    def _import_reception_once(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        file_name: str,
        raw_payload: str,
    ) -> NsipsIngestResponse:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            parsed_name = self._file_name_parser.parse(file_name)
            repo = uow.nsips_import_files
            effective_operation, existing_ledger = self._resolve_ledger_operation_and_existing(
                repo, ctx.tenant_id, store, parsed_name
            )
            op_literal = cast(NsipsOperationLiteral, effective_operation.value)
            if existing_ledger is not None and existing_ledger.status is NsipsImportStatus.APPLIED:
                event = self._applied_ledger_event(uow, ctx, store, existing_ledger)
                if _canonical_json_equal(existing_ledger.raw_payload, raw_payload):
                    nsips_import_file_id_context.set(existing_ledger.id.value)
                    return NsipsIngestResponse(
                        file_id=parsed_name.file_id,
                        operation=op_literal,
                        status="applied",
                        reception_id=event.event_id.value if event is not None else None,
                        patient_id=event.patient_id.value if event is not None else None,
                        already_applied=True,
                    )
                # 適用済み台帳の原本証跡（INV-E1）を上書きせず競合として拒否する。
                raise ApplicationConflictError(
                    "適用済みの同一ファイルID・操作に対して異なる内容が再送されました。",
                    code="NSIPS_ALREADY_APPLIED_CONFLICT",
                    details={"import_file_id": existing_ledger.id.value},
                )
            if existing_ledger is not None and existing_ledger.status is NsipsImportStatus.FAILED:
                # 失敗済み台帳への再送は原本不変で再処理しない（CSV 側方針に統一、#1078 / #1079）。
                nsips_import_file_id_context.set(existing_ledger.id.value)
                reason = (
                    existing_ledger.failure_reason.value
                    if existing_ledger.failure_reason is not None
                    else "受付データの検証に失敗しました。"
                )
                return NsipsIngestResponse(
                    file_id=parsed_name.file_id,
                    operation=op_literal,
                    status="failed",
                    error_text=reason,
                )
            ledger = self._new_import_ledger(
                uow,
                ctx,
                now,
                store,
                parsed_name,
                raw_payload,
                operation=effective_operation,
                payload_format="json",
            )
            return self._execute_json_ledger(
                uow,
                ctx,
                now,
                store,
                parsed_name,
                ledger,
                raw_payload,
            )

    def _execute_json_ledger(
        self,
        uow: NsipsUnitOfWork,
        ctx: NsipsActorContext,
        now: AwareDatetime,
        store: StoreId,
        parsed_name: ParsedNsipsFileName,
        ledger: NsipsImportFile,
        raw_payload: str,
    ) -> NsipsIngestResponse:
        repo = uow.nsips_import_files
        op_literal = cast(NsipsOperationLiteral, ledger.operation.value)
        try:
            with uow.nested_transaction():
                event, target_ids, result_pairs = self._apply_json_operation(
                    uow, ctx, now, store, parsed_name.file_id, raw_payload, ledger
                )
        except _NsipsTargetNotFoundError:
            reason = _NSIPS_TARGET_NOT_FOUND_MESSAGE
            self._record_import_failure(
                uow,
                ledger,
                reason,
                now,
                code="NSIPS_TARGET_RECEPTION_NOT_FOUND",
                kind="not_found",
            )
            uow.commit()
            nsips_import_file_id_context.set(ledger.id.value)
            return NsipsIngestResponse(
                file_id=parsed_name.file_id,
                operation=op_literal,
                status="failed",
                error_text=reason,
            )
        except (
            ApplicationValidationError,
            ApplicationConflictError,
            ApplicationNotFoundError,
            DomainError,
        ) as exc:
            app_exc = from_domain_error(exc) if isinstance(exc, DomainError) else exc
            if not isinstance(
                app_exc,
                (ApplicationValidationError, ApplicationConflictError, ApplicationNotFoundError),
            ):
                raise app_exc from exc
            if (
                isinstance(app_exc, ApplicationConflictError)
                and app_exc.code == "NSIPS_IMPORT_CONFLICT"
            ):
                raise app_exc from exc
            reason = (
                app_exc.message
                if isinstance(app_exc, ApplicationValidationError)
                else _nsips_failure_reason(app_exc)
            )
            self._record_import_failure(
                uow,
                ledger,
                reason[:500],
                now,
                code=app_exc.code,
                kind=_nsips_failure_kind(app_exc),
            )
            uow.commit()
            nsips_import_file_id_context.set(ledger.id.value)
            return NsipsIngestResponse(
                file_id=parsed_name.file_id,
                operation=op_literal,
                status="failed",
                error_text=reason,
            )
        updated_ledger = ledger.mark_applied(
            processed_at=now,
            target_event_id=event.event_id,
            target_event_ids=target_ids,
            result_receipts=result_pairs,
        )
        repo.update_nsips_import_file(updated_ledger)
        uow.commit()
        nsips_import_file_id_context.set(ledger.id.value)
        return NsipsIngestResponse(
            file_id=parsed_name.file_id,
            operation=op_literal,
            status="applied",
            reception_id=event.event_id.value,
            patient_id=event.patient_id.value,
            already_applied=False,
        )

    def _replay_reception_after_conflict(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        file_name: str,
        raw_payload: str,
        *,
        cause: ApplicationConflictError,
    ) -> NsipsIngestResponse:
        with self._operation(actor_id, tenant_id) as (uow, ctx, _now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", _now)
            parsed_name = self._file_name_parser.parse(file_name)
            _, ledger = self._resolve_ledger_operation_and_existing(
                uow.nsips_import_files, ctx.tenant_id, store, parsed_name
            )
            if ledger is None or ledger.status is not NsipsImportStatus.APPLIED:
                raise cause
            event = self._applied_ledger_event(uow, ctx, store, ledger)
            if not _canonical_json_equal(ledger.raw_payload, raw_payload):
                raise ApplicationConflictError(
                    "適用済みの同一ファイルID・操作に対して異なる内容が再送されました。",
                    code="NSIPS_ALREADY_APPLIED_CONFLICT",
                    details={"import_file_id": ledger.id.value},
                )
            nsips_import_file_id_context.set(ledger.id.value)
            return NsipsIngestResponse(
                file_id=parsed_name.file_id,
                operation=cast(NsipsOperationLiteral, ledger.operation.value),
                status="applied",
                reception_id=event.event_id.value if event is not None else None,
                patient_id=event.patient_id.value if event is not None else None,
                already_applied=True,
            )

    def _apply_json_operation(
        self,
        uow: NsipsUnitOfWork,
        ctx: NsipsActorContext,
        now: AwareDatetime,
        store: StoreId,
        file_id: str,
        payload: str,
        ledger: NsipsImportFile,
    ) -> tuple[NsipsAppliedEventSummary, tuple[CareEventId, ...], tuple[tuple[str, str], ...]]:
        """構造化 JSON の操作を適用し、代表イベント・対象集合・受付別結果を返す。"""
        as_of = now.value.astimezone(JAPAN_TIME).date()
        parsed = self._parser.parse(payload, as_of=as_of)
        gateway = uow.care_receptions
        operation = ledger.operation
        if operation is NsipsOperation.DELETE:
            summary = gateway.find_reception_by_file_id(ctx.tenant_id, store, file_id)
            if summary is None:
                raise _NsipsTargetNotFoundError
            newer_event_id = uow.nsips_import_files.find_newer_applied_target(
                ctx.tenant_id,
                store,
                file_id,
                as_of,
                summary.patient_id,
                received_at=ledger.received_at,
                ledger_id=ledger.id,
            )
            if newer_event_id is not None:
                newer_summary = gateway.get_event_summary(ctx.tenant_id, store, newer_event_id)
                if newer_summary is not None:
                    return (
                        newer_summary,
                        (newer_summary.event_id,),
                        ((file_id, newer_summary.event_id.value),),
                    )
            unlinked = gateway.unlink_json_registration_targets(
                tenant_id=ctx.tenant_id,
                store_id=store,
                actor_user_id=ctx.user.id,
                now=now,
                ids=self._ids,
                target_ids=(summary.event_id,),
                fallback_receipt_id=file_id,
            )
            if unlinked is None:
                raise _NsipsTargetNotFoundError
            return unlinked
        if parsed.patient is None or parsed.prescription is None:
            raise ApplicationValidationError("patient と prescription は必須です。")
        if parsed.prescription.dispensing_date > as_of:
            raise ApplicationValidationError("未来の調剤年月日は指定できません。")
        if operation is NsipsOperation.UPDATE:
            summary = gateway.find_reception_by_file_id(ctx.tenant_id, store, file_id)
            if summary is None:
                raise _NsipsTargetNotFoundError
            reception_date = parsed.prescription.dispensing_date
            newer_event_id = uow.nsips_import_files.find_newer_applied_target(
                ctx.tenant_id,
                store,
                file_id,
                reception_date,
                summary.patient_id,
                received_at=ledger.received_at,
                ledger_id=ledger.id,
            )
            if newer_event_id is not None:
                newer_summary = gateway.get_event_summary(ctx.tenant_id, store, newer_event_id)
                if newer_summary is not None:
                    return (
                        newer_summary,
                        (newer_summary.event_id,),
                        ((file_id, newer_summary.event_id.value),),
                    )
            updated = gateway.update_json_reception(
                tenant_id=ctx.tenant_id,
                store_id=store,
                actor_user_id=ctx.user.id,
                now=now,
                ids=self._ids,
                event_id=summary.event_id,
                file_id=file_id,
                payload=parsed,
            )
            return updated, (updated.event_id,), ((file_id, updated.event_id.value),)
        existing = gateway.find_reception_by_file_id(ctx.tenant_id, store, file_id)
        if existing is not None:
            # B_ 先着適用後の新規 A_ は received_at が新しくても上書きしない（#1078 AC-04）。
            if not ledger.is_bulk and self._has_applied_bulk_ledger(
                uow.nsips_import_files, ctx.tenant_id, store, ledger.file_id
            ):
                return (
                    existing,
                    (existing.event_id,),
                    ((file_id, existing.event_id.value),),
                )
            newer_event_id = uow.nsips_import_files.find_newer_applied_target(
                ctx.tenant_id,
                store,
                file_id,
                parsed.prescription.dispensing_date,
                existing.patient_id,
                received_at=ledger.received_at,
                ledger_id=ledger.id,
            )
            if newer_event_id is not None:
                newer_summary = gateway.get_event_summary(ctx.tenant_id, store, newer_event_id)
                if newer_summary is not None:
                    return (
                        newer_summary,
                        (newer_summary.event_id,),
                        ((file_id, newer_summary.event_id.value),),
                    )
        created = gateway.register_json_reception(
            tenant_id=ctx.tenant_id,
            store_id=store,
            actor_user_id=ctx.user.id,
            now=now,
            ids=self._ids,
            file_id=file_id,
            payload=parsed,
        )
        return created, (created.event_id,), ((file_id, created.event_id.value),)

    def import_csv_reception(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        payload: str,
        *,
        file_name: str | None = None,
    ) -> NsipsCsvImportView:
        """NSIPSのCSV全文を台帳経路で取り込む（ファイル名で操作・冪等を判定する）。"""
        try:
            return self._import_csv_once(
                actor_id, tenant_id, store_id, payload, file_name=file_name
            )
        except ApplicationConflictError as exc:
            if exc.code != "NSIPS_IMPORT_CONFLICT":
                raise
            return self._replay_csv_after_conflict(
                actor_id, tenant_id, store_id, payload, file_name=file_name, cause=exc
            )

    def _import_csv_once(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        payload: str,
        *,
        file_name: str | None,
    ) -> NsipsCsvImportView:
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            parsed_name, named = self._resolve_import_file_name(file_name, "csv")
            repo = uow.nsips_import_files
            existing_ledger = None
            effective_operation = NsipsOperation(parsed_name.operation)
            if named:
                effective_operation, existing_ledger = self._resolve_ledger_operation_and_existing(
                    repo, ctx.tenant_id, store, parsed_name
                )
            if existing_ledger is not None and existing_ledger.status is NsipsImportStatus.APPLIED:
                results = self._csv_replay_results(uow, ctx, store, existing_ledger)
                nsips_import_file_id_context.set(existing_ledger.id.value)
                return NsipsCsvImportView(results=tuple(results))
            if (
                existing_ledger is not None
                and existing_ledger.status is NsipsImportStatus.FAILED
                and existing_ledger.failure_kind != "conflict"
            ):
                self._raise_existing_csv_failure(existing_ledger)
            if existing_ledger is None:
                ledger = self._new_import_ledger(
                    uow,
                    ctx,
                    now,
                    store,
                    parsed_name,
                    payload,
                    operation=effective_operation,
                    payload_format="csv",
                )
            elif existing_ledger.status is NsipsImportStatus.FAILED:
                # 競合失敗の再送は今回の本文で再処理し、同じ台帳へ上書きする。
                ledger = replace(existing_ledger, raw_payload=payload)
            else:
                ledger = existing_ledger
            try:
                with uow.nested_transaction():
                    parsed_csv = self._parse_csv_payload(ledger.raw_payload, now)
                    results, target_ids = self._apply_csv_operation(
                        uow, ctx, now, store, parsed_csv, ledger
                    )
            except NsipsCsvValidationError as exc:
                self._record_exception_failure(uow, ledger, exc, now)
                uow.commit()
                raise _with_import_file_id(exc, ledger.id.value) from exc
            except ApplicationConflictError as exc:
                if exc.code == "NSIPS_IMPORT_CONFLICT":
                    raise
                self._record_exception_failure(uow, ledger, exc, now)
                uow.commit()
                conflict_details = dict(exc.details)
                conflict_details["import_file_id"] = ledger.id.value
                raise ApplicationConflictError(
                    exc.message,
                    code=exc.code,
                    details=conflict_details,
                    state_impact=exc.state_impact,
                ) from exc
            except _NsipsTargetNotFoundError:
                not_found = _nsips_target_not_found(ledger.id.value)
                self._record_exception_failure(uow, ledger, not_found, now)
                uow.commit()
                raise not_found from None
            except DomainError as exc:
                self._record_and_raise_domain_failure(uow, ledger, exc, now)
            applied = ledger.mark_applied(
                processed_at=now,
                target_event_id=target_ids[0] if target_ids else None,
                target_event_ids=tuple(target_ids),
                result_receipts=tuple((result.receipt_id, result.event_id) for result in results),
            )
            repo.update_nsips_import_file(applied)
            uow.commit()
            nsips_import_file_id_context.set(ledger.id.value)
            return NsipsCsvImportView(results=tuple(results))

    def _replay_csv_after_conflict(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        payload: str,
        *,
        file_name: str | None,
        cause: ApplicationConflictError,
    ) -> NsipsCsvImportView:
        if file_name is None:
            raise cause
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            parsed_name = self._file_name_parser.parse(file_name)
            _, ledger = self._resolve_ledger_operation_and_existing(
                uow.nsips_import_files, ctx.tenant_id, store, parsed_name
            )
            if ledger is None or ledger.status is not NsipsImportStatus.APPLIED:
                raise cause
            results = self._csv_replay_results(uow, ctx, store, ledger)
            nsips_import_file_id_context.set(ledger.id.value)
            return NsipsCsvImportView(results=tuple(results))

    def _parse_csv_payload(self, payload: str, now: AwareDatetime) -> ParsedNsipsCsv:
        parsed = self._csv_parser.parse(payload)
        future_errors = [
            CsvRowError(
                row=receipt.first_row,
                column="received_at",
                reason="受付日時は未来日時を指定できません。",
            )
            for receipt in parsed.receipts
            if receipt.received_at > now.value
        ]
        if future_errors:
            raise NsipsCsvValidationError(
                "CSVの検証に失敗しました。", row_errors=tuple(future_errors)
            )
        return parsed

    def _apply_csv_operation(
        self,
        uow: NsipsUnitOfWork,
        ctx: NsipsActorContext,
        now: AwareDatetime,
        store: StoreId,
        parsed_csv: ParsedNsipsCsv,
        ledger: NsipsImportFile,
    ) -> tuple[list[NsipsCsvReceiptResult], list[CareEventId]]:
        operation = ledger.operation
        gateway = uow.care_receptions
        repo = uow.nsips_import_files
        results: list[NsipsCsvReceiptResult] = []
        # 既存のロックとネストしたトランザクション内で、先行受付による患者紐付け変更を
        # 後続受付の照合・受信順判定へ反映するため、受付ごとに順次処理する。
        for receipt in parsed_csv.receipts:
            patient_id = gateway.lookup_csv_patient(ctx.tenant_id, store, receipt)
            reception_date = receipt.received_at.astimezone(JAPAN_TIME).date()
            # 有効な同番号の紐付けとの衝突（409）を受信順ガードより先に判定する。
            summary = gateway.find_reception(
                ctx.tenant_id, store, receipt.receipt_id, reception_date, patient_id
            )
            newer_event_id: CareEventId | None = None
            if patient_id is not None:
                newer_event_id = repo.find_newer_applied_target(
                    ctx.tenant_id,
                    store,
                    receipt.receipt_id,
                    reception_date,
                    patient_id,
                    received_at=ledger.received_at,
                    ledger_id=ledger.id,
                )
            if newer_event_id is not None:
                event_summary = gateway.get_event_summary(ctx.tenant_id, store, newer_event_id)
                if event_summary is not None:
                    results.append(
                        NsipsCsvReceiptResult(
                            receipt_id=receipt.receipt_id,
                            event_id=event_summary.event_id.value,
                            version=event_summary.version,
                            public_ref=event_summary.public_ref,
                            patient_id=event_summary.patient_id.value,
                            created_patient=False,
                            applied="skipped",
                        )
                    )
                    continue
            if operation is NsipsOperation.DELETE:
                if summary is None:
                    raise _NsipsTargetNotFoundError
                results.extend(
                    gateway.unlink_csv_registration_targets(
                        tenant_id=ctx.tenant_id,
                        store_id=store,
                        actor_user_id=ctx.user.id,
                        now=now,
                        ids=self._ids,
                        target_ids=(summary.event_id,),
                        receipt_ids=(receipt.receipt_id,),
                    )
                )
                continue
            results.append(
                gateway.apply_csv_receipt(
                    tenant_id=ctx.tenant_id,
                    store_id=store,
                    actor_user_id=ctx.user.id,
                    now=now,
                    ids=self._ids,
                    receipt=receipt,
                )
            )
        return results, [CareEventId(result.event_id) for result in results]

    def _csv_replay_results(
        self,
        uow: NsipsUnitOfWork,
        ctx: NsipsActorContext,
        store: StoreId,
        ledger: NsipsImportFile,
    ) -> list[NsipsCsvReceiptResult]:
        """適用済み台帳の保存結果から再送応答を組み立てる（再送本文には依存しない）。"""
        pairs = ledger.result_receipts
        if not pairs:
            # 受付別結果の未保持行は保存本文と対象集合の順序で組み立てる。
            try:
                parsed_csv = self._csv_parser.parse(ledger.raw_payload)
                receipt_ids = [receipt.receipt_id for receipt in parsed_csv.receipts]
            except NsipsCsvValidationError:
                receipt_ids = []
            pairs = tuple(
                (
                    receipt_ids[index] if index < len(receipt_ids) else "",
                    target_id.value,
                )
                for index, target_id in enumerate(self._registration_targets(ledger))
            )
        results: list[NsipsCsvReceiptResult] = []
        for receipt_id, event_id in pairs:
            summary = uow.care_receptions.get_event_summary(
                ctx.tenant_id, store, CareEventId(event_id)
            )
            if summary is None:
                continue
            results.append(
                NsipsCsvReceiptResult(
                    receipt_id=receipt_id,
                    event_id=summary.event_id.value,
                    version=summary.version,
                    public_ref=summary.public_ref,
                    patient_id=summary.patient_id.value,
                    created_patient=False,
                    applied="skipped",
                )
            )
        return results

    @staticmethod
    def _has_applied_bulk_ledger(
        repo: NsipsImportFileRepository,
        tenant_id: TenantId,
        store: StoreId,
        file_id: NsipsFileId,
    ) -> bool:
        """同一 file_id に対して適用済みの B_（is_bulk=True）台帳が存在するか判定する。"""
        for bulk_op in (NsipsOperation.CREATE, NsipsOperation.UPDATE):
            found = repo.get_nsips_import_file_by_key(
                tenant_id, store, file_id, bulk_op, is_bulk=True
            )
            if found is not None and found.status is NsipsImportStatus.APPLIED:
                return True
        return False

    @staticmethod
    def _legacy_file_id_from_name(parsed_name: ParsedNsipsFileName) -> NsipsFileId | None:
        """旧パーサが先頭区切りを含めて保存していた file_id（例: _123 / -123）を返す。"""
        separator = parsed_name.file_name[1:2]
        if separator not in {"_", "-"} or "." in parsed_name.file_id:
            return None
        try:
            return NsipsFileId.from_persisted(f"{separator}{parsed_name.file_id}")
        except DomainValidationError:
            return None

    def _find_ledger_by_key_with_legacy(
        self,
        repo: NsipsImportFileRepository,
        tenant_id: TenantId,
        store: StoreId,
        parsed_name: ParsedNsipsFileName,
        operation: NsipsOperation,
        *,
        is_bulk: bool,
    ) -> NsipsImportFile | None:
        """新 file_id で照合し、未ヒット時のみ旧規約 file_id（先頭 _ / -）を照合する。"""
        found = repo.get_nsips_import_file_by_key(
            tenant_id, store, NsipsFileId(parsed_name.file_id), operation, is_bulk=is_bulk
        )
        if found is not None:
            return found
        legacy_file_id = self._legacy_file_id_from_name(parsed_name)
        if legacy_file_id is None:
            return None
        return repo.get_nsips_import_file_by_key(
            tenant_id, store, legacy_file_id, operation, is_bulk=is_bulk
        )

    def _resolve_ledger_operation_and_existing(
        self,
        repo: NsipsImportFileRepository,
        tenant_id: TenantId,
        store: StoreId,
        parsed_name: ParsedNsipsFileName,
    ) -> tuple[NsipsOperation, NsipsImportFile | None]:
        """一括（B_）の実効操作種別と既存台帳レコードを解決する。

        一意キー (tenant_id, store_id, file_id, operation, is_bulk) により
        同一 file_id の A_/U_/B_ を衝突させず独立に管理する。
        初回 B_ は適用済み A_ 登録があれば UPDATE、無ければ CREATE を選択する。
        """
        if not parsed_name.is_bulk:
            operation = NsipsOperation(parsed_name.operation)
            return operation, self._find_ledger_by_key_with_legacy(
                repo, tenant_id, store, parsed_name, operation, is_bulk=False
            )
        existing_bulk_create = self._find_ledger_by_key_with_legacy(
            repo, tenant_id, store, parsed_name, NsipsOperation.CREATE, is_bulk=True
        )
        if existing_bulk_create is not None:
            return NsipsOperation.CREATE, existing_bulk_create
        existing_bulk_update = self._find_ledger_by_key_with_legacy(
            repo, tenant_id, store, parsed_name, NsipsOperation.UPDATE, is_bulk=True
        )
        if existing_bulk_update is not None:
            return NsipsOperation.UPDATE, existing_bulk_update
        existing_a_create = self._find_ledger_by_key_with_legacy(
            repo, tenant_id, store, parsed_name, NsipsOperation.CREATE, is_bulk=False
        )
        if existing_a_create is not None and existing_a_create.status is NsipsImportStatus.APPLIED:
            return NsipsOperation.UPDATE, None
        return NsipsOperation.CREATE, None

    def _resolve_import_file_name(
        self, file_name: str | None, extension: str
    ) -> tuple[ParsedNsipsFileName, bool]:
        if file_name is not None:
            return self._file_name_parser.parse(file_name), True
        raw_id = self._ids.new_id()
        sanitized = "".join(
            char if char.isascii() and (char.isalnum() or char in "-_.") else "-" for char in raw_id
        ).lstrip("-_.")[:100]
        file_id = sanitized or "legacy"
        return (
            ParsedNsipsFileName(
                file_name=f"A_{file_id}.{extension}",
                operation="create",
                file_id=file_id,
                is_bulk=False,
            ),
            False,
        )

    def _new_import_ledger(
        self,
        uow: NsipsUnitOfWork,
        ctx: NsipsActorContext,
        now: AwareDatetime,
        store: StoreId,
        parsed_name: ParsedNsipsFileName,
        payload: str,
        *,
        operation: NsipsOperation,
        payload_format: Literal["json", "csv"],
        patient_id: CarePatientId | None = None,
    ) -> NsipsImportFile:
        ledger = NsipsImportFile.receive(
            id=NsipsImportFileId(self._ids.new_id()),
            tenant_id=ctx.tenant_id,
            store_id=store,
            file_name=NsipsFileName(parsed_name.file_name),
            file_id=NsipsFileId(parsed_name.file_id),
            operation=operation,
            received_at=now,
            raw_payload=payload,
            recorded_by=ctx.user.id,
            is_bulk=parsed_name.is_bulk,
            payload_format=payload_format,
            patient_id=patient_id,
        )
        uow.nsips_import_files.add_nsips_import_file(ledger)
        return ledger

    def _raise_existing_csv_failure(self, ledger: NsipsImportFile) -> NoReturn:
        """失敗済み台帳の保存失敗を再送へ返却する（時刻・本文に依存せず再処理しない）。"""
        nsips_import_file_id_context.set(ledger.id.value)
        reason = (
            ledger.failure_reason.value
            if ledger.failure_reason is not None
            else "CSVの検証に失敗しました。"
        )
        if ledger.failure_kind == "not_found" or (
            ledger.failure_kind is None and reason == _NSIPS_TARGET_NOT_FOUND_MESSAGE
        ):
            raise _nsips_target_not_found(ledger.id.value)
        if ledger.failure_kind == "conflict":
            raise ApplicationConflictError(
                reason,
                code=ledger.failure_code,
                details={"import_file_id": ledger.id.value},
            )
        row_errors = tuple(
            CsvRowError(row=row, column=column, reason=row_reason)
            for row, column, row_reason in ledger.failure_row_errors
        )
        details: dict[str, str | int | float | bool | None] = {
            "import_file_id": ledger.id.value,
            "error_count": len(row_errors),
        }
        if ledger.failure_column_count is not None:
            details["column_count"] = ledger.failure_column_count
        raise NsipsCsvValidationError(
            reason,
            code=ledger.failure_code,
            row_errors=row_errors,
            details=details,
        )

    @staticmethod
    def _can_read_import_ledger(
        uow: NsipsUnitOfWork,
        ctx: NsipsActorContext,
        store: StoreId,
        now: AwareDatetime,
    ) -> bool:
        """台帳の生データ閲覧権限（店舗別閲覧権限）を持つかどうかを判定する。"""
        record = uow.tenant_access.get_store_access_record(store)
        if record is None or record.tenant_id != ctx.tenant_id:
            return False
        if not is_tenant_operation_allowed_in_store_mode(
            "medication_history_read", uow.tenant_access.store_access_mode(record)
        ):
            return False
        perm = uow.tenant_access.get_active_permission(
            ctx.tenant_id, ctx.user.id, "medication_history_read", store
        )
        return perm is not None and perm.is_active_at(now)

    def _record_import_failure(
        self,
        uow: NsipsUnitOfWork,
        ledger: NsipsImportFile,
        reason: str,
        now: AwareDatetime,
        *,
        code: str | None = None,
        kind: Literal["validation", "conflict", "not_found"] | None = None,
        row_errors: tuple[CsvRowError, ...] = (),
        column_count: int | None = None,
    ) -> None:
        failed = ledger.mark_failed(
            failure_reason=NsipsFailureReason(reason),
            processed_at=now,
            failure_code=code,
            failure_kind=kind,
            failure_row_errors=tuple(
                (entry.row, entry.column, entry.reason) for entry in row_errors
            ),
            failure_column_count=column_count,
        )
        uow.nsips_import_files.update_nsips_import_file(failed)

    def _record_exception_failure(
        self,
        uow: NsipsUnitOfWork,
        ledger: NsipsImportFile,
        exc: ApplicationError,
        now: AwareDatetime,
    ) -> None:
        """例外から失敗コード・種別・安全詳細を取り出して失敗台帳へ記録する。"""
        row_errors: tuple[CsvRowError, ...] = (
            exc.row_errors if isinstance(exc, NsipsCsvValidationError) else ()
        )
        column_count_raw = exc.details.get("column_count")
        self._record_import_failure(
            uow,
            ledger,
            _nsips_failure_reason(exc),
            now,
            code=exc.code,
            kind=_nsips_failure_kind(exc),
            row_errors=row_errors,
            column_count=column_count_raw if type(column_count_raw) is int else None,
        )

    def _record_and_raise_domain_failure(
        self,
        uow: NsipsUnitOfWork,
        ledger: NsipsImportFile,
        exc: DomainError,
        now: AwareDatetime,
    ) -> NoReturn:
        """DomainError をアプリケーション例外へ変換し、台帳へ失敗記録してから送出する。"""
        app_exc = from_domain_error(exc)
        if isinstance(app_exc, ApplicationValidationError):
            self._record_exception_failure(uow, ledger, app_exc, now)
            uow.commit()
            details = dict(app_exc.details)
            details["import_file_id"] = ledger.id.value
            raise ApplicationValidationError(
                app_exc.message, code=app_exc.code, details=details
            ) from exc
        if isinstance(app_exc, ApplicationConflictError):
            self._record_exception_failure(uow, ledger, app_exc, now)
            uow.commit()
            conflict_details = dict(app_exc.details)
            conflict_details["import_file_id"] = ledger.id.value
            raise ApplicationConflictError(
                app_exc.message,
                code=app_exc.code,
                details=conflict_details,
                state_impact=app_exc.state_impact,
            ) from exc
        if isinstance(app_exc, ApplicationNotFoundError):
            self._record_exception_failure(uow, ledger, app_exc, now)
            uow.commit()
            not_found_details = dict(app_exc.details)
            not_found_details["import_file_id"] = ledger.id.value
            raise ApplicationNotFoundError(
                app_exc.message,
                code=app_exc.code,
                details=not_found_details,
                state_impact=app_exc.state_impact,
            ) from exc
        raise app_exc from exc

    @staticmethod
    def _registration_targets(record: NsipsImportFile) -> tuple[CareEventId, ...]:
        if record.target_event_ids:
            return record.target_event_ids
        return (record.target_event_id,) if record.target_event_id is not None else ()

    def _applied_ledger_event(
        self,
        uow: NsipsUnitOfWork,
        ctx: NsipsActorContext,
        store: StoreId,
        ledger: NsipsImportFile,
    ) -> NsipsAppliedEventSummary | None:
        target = ledger.target_event_id
        if target is None and ledger.target_event_ids:
            target = ledger.target_event_ids[0]
        if target is None:
            return None
        return uow.care_receptions.get_event_summary(ctx.tenant_id, store, target)

    def _require_import_ledger(
        self,
        uow: NsipsUnitOfWork,
        ctx: NsipsActorContext,
        store: StoreId,
        import_file_id: str,
    ) -> NsipsImportFile:
        try:
            ledger_id = NsipsImportFileId.parse(import_file_id)
        except DomainValidationError:
            raise ApplicationNotFoundError("対象のNSIPS取込台帳が見つかりません。") from None
        ledger = uow.nsips_import_files.get_nsips_import_file(ctx.tenant_id, store, ledger_id)
        if ledger is None:
            raise ApplicationNotFoundError("対象のNSIPS取込台帳が見つかりません。")
        return ledger

    def _ledger_view(
        self, record: NsipsImportFile, *, include_raw_payload: bool = True
    ) -> NsipsImportFileView:
        return NsipsImportFileView(
            id=record.id.value,
            store_id=record.store_id.value,
            file_name=record.file_name.value,
            file_id=record.file_id.value,
            operation=cast(NsipsOperationLiteral, record.operation.value),
            status=cast(NsipsImportStatusLiteral, record.status.value),
            is_bulk=record.is_bulk,
            received_at=record.received_at.value,
            raw_payload=record.raw_payload if include_raw_payload else "",
            target_event_id=record.target_event_id.value if record.target_event_id else None,
            target_event_ids=tuple(target.value for target in record.target_event_ids),
            processed_at=record.processed_at.value if record.processed_at else None,
            failure_reason=record.failure_reason.value if record.failure_reason else None,
            retention_until=record.retention_until.value if record.retention_until else None,
        )

    def get_nsips_import_file(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        import_file_id: str,
    ) -> NsipsImportFileView:
        """NSIPS 取込台帳の単件詳細を取得する（他法人・別店舗は隠蔽404、権限なしは403）。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            access = uow.tenant_access.get_store_access_record(store)
            if access is None or access.tenant_id != ctx.tenant_id:
                raise ApplicationNotFoundError("対象のNSIPS取込台帳が見つかりません。")
            _require_store(uow, ctx, store, "medication_history_read", now)
            ledger = self._require_import_ledger(uow, ctx, store, import_file_id)
            return self._ledger_view(ledger)

    def reprocess_nsips_import_file(
        self,
        actor_id: str,
        tenant_id: str,
        store_id: str,
        import_file_id: str,
        *,
        patient_id: str | None = None,
    ) -> NsipsImportFileView:
        """失敗した NSIPS 取込台帳を保持した生データから再処理する。"""
        with self._operation(actor_id, tenant_id) as (uow, ctx, now):
            store = StoreId.parse(store_id)
            _require_store(uow, ctx, store, "medication_history_write", now)
            ledger = self._require_import_ledger(uow, ctx, store, import_file_id)
            if ledger.status is NsipsImportStatus.APPLIED:
                raise ApplicationConflictError("適用済みのNSIPS取込は再処理できません。")
            repo = uow.nsips_import_files
            payload_format = ledger.payload_format or (
                "csv" if ledger.file_name.value.lower().endswith(".csv") else "json"
            )
            include_raw = self._can_read_import_ledger(uow, ctx, store, now)
            if payload_format == "csv":
                try:
                    with uow.nested_transaction():
                        parsed_csv = self._parse_csv_payload(ledger.raw_payload, now)
                        results, csv_target_ids = self._apply_csv_operation(
                            uow, ctx, now, store, parsed_csv, ledger
                        )
                except NsipsCsvValidationError as exc:
                    self._record_exception_failure(uow, ledger, exc, now)
                    uow.commit()
                    raise _with_import_file_id(exc, ledger.id.value) from exc
                except ApplicationConflictError as exc:
                    if exc.code == "NSIPS_IMPORT_CONFLICT":
                        raise
                    self._record_exception_failure(uow, ledger, exc, now)
                    uow.commit()
                    conflict_details = dict(exc.details)
                    conflict_details["import_file_id"] = ledger.id.value
                    raise ApplicationConflictError(
                        exc.message,
                        code=exc.code,
                        details=conflict_details,
                        state_impact=exc.state_impact,
                    ) from exc
                except _NsipsTargetNotFoundError:
                    not_found = _nsips_target_not_found(ledger.id.value)
                    self._record_exception_failure(uow, ledger, not_found, now)
                    uow.commit()
                    raise not_found from None
                except DomainError as exc:
                    self._record_and_raise_domain_failure(uow, ledger, exc, now)
                applied = ledger.mark_applied(
                    processed_at=now,
                    target_event_id=csv_target_ids[0] if csv_target_ids else None,
                    target_event_ids=tuple(csv_target_ids),
                    result_receipts=tuple(
                        (result.receipt_id, result.event_id) for result in results
                    ),
                )
                repo.update_nsips_import_file(applied)
                uow.commit()
                return self._ledger_view(applied, include_raw_payload=include_raw)
            try:
                with uow.nested_transaction():
                    event, target_ids, result_pairs = self._apply_json_operation(
                        uow, ctx, now, store, ledger.file_id.value, ledger.raw_payload, ledger
                    )
            except ApplicationValidationError as exc:
                self._record_exception_failure(uow, ledger, exc, now)
                uow.commit()
                details = dict(exc.details)
                details["import_file_id"] = ledger.id.value
                raise ApplicationValidationError(
                    exc.message, code=exc.code, details=details
                ) from exc
            except ApplicationConflictError as exc:
                if exc.code == "NSIPS_IMPORT_CONFLICT":
                    raise
                self._record_exception_failure(uow, ledger, exc, now)
                uow.commit()
                conflict_details = dict(exc.details)
                conflict_details["import_file_id"] = ledger.id.value
                raise ApplicationConflictError(
                    exc.message,
                    code=exc.code,
                    details=conflict_details,
                    state_impact=exc.state_impact,
                ) from exc
            except _NsipsTargetNotFoundError:
                not_found = _nsips_target_not_found(ledger.id.value)
                self._record_exception_failure(uow, ledger, not_found, now)
                uow.commit()
                raise not_found from None
            except DomainError as exc:
                self._record_and_raise_domain_failure(uow, ledger, exc, now)
            applied = ledger.mark_applied(
                processed_at=now,
                target_event_id=event.event_id,
                target_event_ids=target_ids,
                result_receipts=result_pairs,
            )
            repo.update_nsips_import_file(applied)
            uow.commit()
            return self._ledger_view(applied, include_raw_payload=include_raw)
