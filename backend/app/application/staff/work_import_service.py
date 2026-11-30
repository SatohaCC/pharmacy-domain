"""共通 CSV の勤怠受け入れと再取込の照合。"""

from csv import Error as CsvError
from csv import reader
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from io import StringIO

from app.application.foundation.audit import AuditMetadata
from app.application.foundation.error_mappers import from_domain_error
from app.application.foundation.errors import (
    ApplicationConflictError,
    ApplicationNotFoundError,
    ApplicationValidationError,
)
from app.application.foundation.ports import Clock, IdGenerator
from app.application.staff.attendance_service import append_work, build_work, work_ownership_stamp
from app.application.staff.contracts import (
    WorkImportInput,
    WorkImportResult,
    WorkRecordInput,
    WorkSpanData,
)
from app.application.staff.ports import WorkImportFactory, WorkImportUnitOfWork
from app.application.staff.service import _require_admin, _require_staff
from app.domain.foundation.exceptions import DomainError
from app.domain.foundation.primitives import AwareDatetime

_COLUMNS = ["record_id", "staff_code", "store_code", "start", "end"]
_MAX_ROWS = 1000


@dataclass(frozen=True, slots=True)
class _Row:
    number: int
    external_id: str
    staff_id: str
    work: WorkRecordInput


def _span(start: str, end: str) -> WorkSpanData:
    return WorkSpanData(datetime.fromisoformat(start), datetime.fromisoformat(end))


def _parse_row(cells: list[str], line: int, has_breaks: bool, data: WorkImportInput) -> _Row:
    expected = len(_COLUMNS) + int(has_breaks)
    if len(cells) != expected:
        raise ApplicationValidationError("CSV の列数が一致しません。", details={"row": line})
    external_id, staff_code, store_code, start, end = [item.strip() for item in cells[:5]]
    if not external_id or len(external_id) > 128 or not external_id.isprintable():
        raise ApplicationValidationError("外部実績 ID が不正です。", details={"row": line})
    staff_id = data.staff_map.get(staff_code)
    store_id = data.store_map.get(store_code)
    if not staff_code or not store_code or not staff_id or not store_id:
        raise ApplicationValidationError(
            "スタッフまたは店舗の対応付けが見つかりません。", details={"row": line}
        )
    if any(len(value) > 128 or not value.isprintable() for value in (staff_id, store_id)):
        raise ApplicationValidationError("対応先 ID が不正です。", details={"row": line})
    try:
        span = _span(start, end)
        breaks: tuple[WorkSpanData, ...] = ()
        if has_breaks and cells[5].strip():
            breaks = tuple(
                _span(*item.strip().split("/", maxsplit=1)) for item in cells[5].split(";")
            )
    except (ValueError, TypeError) as exc:
        raise ApplicationValidationError(
            "勤務・休憩日時の CSV 形式が不正です。", details={"row": line}
        ) from exc
    return _Row(
        line, external_id, staff_id, WorkRecordInput(store_id, "actual", span, breaks, False)
    )


def _rows(data: WorkImportInput) -> tuple[_Row, ...]:
    rows = reader(StringIO(data.csv_text.removeprefix("\ufeff"), newline=""), strict=True)
    result: list[_Row] = []
    try:
        header = next(rows, None)
        if header not in (_COLUMNS, [*_COLUMNS, "breaks"]):
            raise ApplicationValidationError("共通 CSV のヘッダーが不正です。", details={"row": 1})
        has_breaks = header is not None and len(header) > len(_COLUMNS)
        for cells in rows:
            if not cells:
                continue
            if len(result) >= _MAX_ROWS:
                raise ApplicationValidationError("1回の取込は1000件までです。")
            result.append(_parse_row(cells, rows.line_num, has_breaks, data))
    except CsvError as exc:
        raise ApplicationValidationError(
            "CSV を読み取れません。", details={"row": rows.line_num}
        ) from exc
    if not result:
        raise ApplicationValidationError("CSV に取込対象の実績がありません。")
    return tuple(result)


class StaffWorkImportService:
    """実績の外部IDと初回の内容を照合し、一括で確定する。"""

    def __init__(self, uow: WorkImportFactory, clock: Clock, ids: IdGenerator) -> None:
        self._uow = uow
        self._clock = clock
        self._ids = ids

    def _record(
        self,
        uow: WorkImportUnitOfWork,
        tenant_id: str,
        source: str,
        row: _Row,
        audit: AuditMetadata,
        now: AwareDatetime,
    ) -> bool:
        staff, _ = _require_staff(uow, tenant_id, row.staff_id)
        previous_id = uow.work_imports.find(staff.corporation_id, source, row.external_id)
        candidate = build_work(previous_id or self._ids.new_id(), staff, row.work, now)
        if previous_id is not None:
            work_ownership_stamp(uow, staff, candidate)
            original = uow.attendance.history(staff.id, previous_id)
            if original and original[0].aggregate == replace(
                candidate, recorded_at=original[0].aggregate.recorded_at
            ):
                return False
            raise ApplicationConflictError("同じ外部実績 ID の取込内容が一致しません。")
        latest = tuple(row.aggregate for row in uow.attendance.latest(staff.id, None))
        saved = append_work(uow, staff, candidate, latest, audit, self._clock)
        uow.work_imports.append(staff.corporation_id, source, row.external_id, saved)
        return True

    def run(self, actor_id: str, tenant_id: str, data: WorkImportInput) -> WorkImportResult:
        """取込元と外部実績IDが同じ再取込を照合し、実績を未確認で保存する。"""
        rows = _rows(data)
        imported = 0
        with self._uow() as uow:
            now = AwareDatetime(self._clock.now().astimezone(UTC))
            actor = _require_admin(uow, actor_id, tenant_id, now)
            audit = AuditMetadata(recorded_by=actor.id.value)
            for row in rows:
                try:
                    imported += self._record(uow, tenant_id, data.source, row, audit, now)
                except ApplicationConflictError as exc:
                    raise ApplicationConflictError(
                        exc.message, details={**exc.details, "row": row.number}
                    ) from exc
                except ApplicationNotFoundError as exc:
                    raise ApplicationValidationError(
                        "自法人のスタッフへ対応付けてください。", details={"row": row.number}
                    ) from exc
                except ApplicationValidationError as exc:
                    raise ApplicationValidationError(
                        exc.message, details={**exc.details, "row": row.number}
                    ) from exc
                except DomainError as exc:
                    failure = from_domain_error(exc)
                    raise ApplicationValidationError(
                        failure.message, details={**failure.details, "row": row.number}
                    ) from exc
            uow.commit()
        return WorkImportResult(imported, len(rows) - imported)
