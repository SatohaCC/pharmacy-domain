"""薬歴と設定の法人向け API。"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from app.application.auth.contracts import AuthPrincipal
from app.application.foundation.errors import ApplicationAuthorizationError
from app.application.medication_history.contracts import (
    DraftInput,
    EventTypeView,
    EventVersion,
    MedicationHistoryPort,
    NewEventInput,
    NsipsPolicy,
    PatientHistoryView,
    PersonalOrder,
    PersonalSettingsView,
    SettingsInput,
    SettingsView,
)
from app.presentation.dependencies import require_tenant_user, verify_csrf_origin
from app.presentation.dto.error import ErrorResponse


class SettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: str | None
    checklists: dict[str, tuple[str, ...]] = Field(max_length=200)
    nsips_change_policy: NsipsPolicy | None

    def to_input(self) -> SettingsInput:
        return SettingsInput(self.version, self.checklists, self.nsips_change_policy)


class EventTypeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)


class PatientHistoryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: str = Field(min_length=1, max_length=128)


class EventRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    patient_id: str = Field(min_length=1, max_length=128)
    event_type_id: str = Field(min_length=1, max_length=128)
    occurred_at: AwareDatetime


class DraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1, strict=True)
    entries: dict[str, str] = Field(max_length=80, repr=False)
    on_behalf_of_user_id: str | None = Field(default=None, min_length=1, max_length=128)


class ConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: int = Field(ge=1, strict=True)
    acknowledge_missing: bool = False


class PersonalSettingsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    history_order: PersonalOrder


def _service(request: Request) -> MedicationHistoryPort:
    service: MedicationHistoryPort = request.app.state.medication_history_service
    return service


def _identity(actor: AuthPrincipal) -> tuple[str, str]:
    if actor.tenant_id is None:
        raise ApplicationAuthorizationError("所属法人が必要です。")
    return actor.user_id, actor.tenant_id


_Actor = Annotated[AuthPrincipal, Depends(require_tenant_user)]
_Service = Annotated[MedicationHistoryPort, Depends(_service)]
_StoreId = Annotated[str, Field(min_length=1, max_length=128)]
_EventId = Annotated[str, Field(min_length=1, max_length=128)]
_CSRF = [Depends(verify_csrf_origin)]

router = APIRouter(
    prefix="/api/tenant/medication-history",
    tags=["medication-history"],
    responses={code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422)},
)


@router.post("/stores/{store_id}/patient-history", dependencies=_CSRF)
def read_patient(
    store_id: _StoreId,
    body: PatientHistoryRequest,
    actor: _Actor,
    service: _Service,
    response: Response,
) -> PatientHistoryView:
    response.headers["Cache-Control"] = "private, no-store"
    return service.read_patient(*_identity(actor), store_id, body.patient_id)


@router.post("/stores/{store_id}/events", status_code=status.HTTP_201_CREATED, dependencies=_CSRF)
def create_event(
    store_id: _StoreId, body: EventRequest, actor: _Actor, service: _Service
) -> EventVersion:
    return service.create_event(
        *_identity(actor),
        store_id,
        NewEventInput(body.patient_id, body.event_type_id, body.occurred_at),
    )


@router.put("/stores/{store_id}/events/{event_id}/draft", dependencies=_CSRF)
def record_draft(
    store_id: _StoreId, event_id: _EventId, body: DraftRequest, actor: _Actor, service: _Service
) -> EventVersion:
    return service.record_draft(
        *_identity(actor),
        store_id,
        event_id,
        DraftInput(body.version, body.entries, on_behalf_of_user_id=body.on_behalf_of_user_id),
    )


@router.post("/stores/{store_id}/events/{event_id}/confirm", dependencies=_CSRF)
def confirm(
    store_id: _StoreId, event_id: _EventId, body: ConfirmRequest, actor: _Actor, service: _Service
) -> EventVersion:
    return service.confirm(
        *_identity(actor), store_id, event_id, body.version, body.acknowledge_missing
    )


@router.get("/settings/corporation")
def get_corporation_settings(actor: _Actor, service: _Service) -> SettingsView:
    return service.get_settings(*_identity(actor), None)


@router.put("/settings/corporation", dependencies=_CSRF)
def set_corporation_settings(
    body: SettingsRequest, actor: _Actor, service: _Service
) -> SettingsView:
    return service.set_settings(*_identity(actor), None, body.to_input())


@router.get("/settings/stores/{store_id}")
def get_store_settings(store_id: _StoreId, actor: _Actor, service: _Service) -> SettingsView:
    return service.get_settings(*_identity(actor), store_id)


@router.put("/settings/stores/{store_id}", dependencies=_CSRF)
def set_store_settings(
    store_id: _StoreId, body: SettingsRequest, actor: _Actor, service: _Service
) -> SettingsView:
    return service.set_settings(*_identity(actor), store_id, body.to_input())


@router.post("/settings/event-types", status_code=status.HTTP_201_CREATED, dependencies=_CSRF)
def add_event_type(body: EventTypeRequest, actor: _Actor, service: _Service) -> EventTypeView:
    return service.add_event_type(*_identity(actor), body.name)


@router.post(
    "/settings/event-types/{event_type_id}/stop",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=_CSRF,
)
def stop_event_type(event_type_id: _EventId, actor: _Actor, service: _Service) -> None:
    service.stop_event_type(*_identity(actor), event_type_id)


@router.get("/settings/personal")
def get_personal_settings(actor: _Actor, service: _Service) -> PersonalSettingsView:
    return service.get_personal(*_identity(actor))


@router.put("/settings/personal", dependencies=_CSRF)
def set_personal_settings(
    body: PersonalSettingsRequest, actor: _Actor, service: _Service
) -> PersonalSettingsView:
    return service.set_personal(*_identity(actor), body.history_order)
