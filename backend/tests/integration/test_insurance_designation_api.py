"""保険薬局コード切替と同一時点の店舗スナップショットを API 経由で確認する。"""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

from app.application.auth.contracts import AuthPrincipal
from app.infrastructure.config import Settings
from app.main import create_app
from app.presentation.dependencies import get_current_auth_principal

_ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"


def test_snapshot_includes_old_code_until_certificate_and_activation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database_path = str(tmp_path / "insurance_api.db")
    monkeypatch.setenv("DATABASE_PATH", database_path)
    command.upgrade(Config(str(_ALEMBIC_INI)), "head")
    app = create_app(Settings(database_path=database_path))
    app.dependency_overrides[get_current_auth_principal] = lambda: AuthPrincipal(
        "vendor-1", "admin@example.com", "管理者", "vendor", None, ("vendor_admin",)
    )
    with TestClient(app, headers={"X-Requested-With": "XMLHttpRequest"}) as client:
        corp = client.post(
            "/api/corporations",
            json={
                "category": "individual",
                "name": "薬局開設者",
                "representative_name": "薬局花子",
                "valid_from": "2025-01-01",
            },
        )
        assert corp.status_code == 201, corp.text
        corporation_id = corp.json()["id"]
        successor_corp = client.post(
            "/api/corporations",
            json={
                "category": "individual",
                "name": "後継開設者",
                "representative_name": "薬局太郎",
                "valid_from": "2025-01-01",
            },
        )
        assert successor_corp.status_code == 201, successor_corp.text
        successor_id = successor_corp.json()["id"]
        brand = client.post(
            f"/api/corporations/{corporation_id}/store-brands", json={"name": "ひかり薬局"}
        )
        assert brand.status_code == 201, brand.text
        store = client.post(
            "/api/stores",
            json={
                "brand_id": brand.json()["id"],
                "name": "ひかり薬局",
                "corporation_id": corporation_id,
                "business_status": "open",
                "effective_from": "2025-01-01",
            },
        )
        assert store.status_code == 201, store.text
        root = f"/api/stores/{store.json()['id']}"
        snapshot_url = f"{root}/snapshot"
        path = f"{root}/insurance-designations"
        history_updates = f"{root}/history/updates"
        location_response = client.post(
            f"{root}/locations",
            json={
                "address": "東京都千代田区1-1",
                "latitude": 35.68,
                "longitude": 139.76,
                "valid_from": "2025-01-01",
            },
        )
        assert location_response.status_code == 201, location_response.text
        schedule = client.post(
            f"{root}/operations/schedule",
            json={
                "valid_from": "2025-01-01",
                "data": {
                    "weekly": [{"weekday": 1, "intervals": [{"start": "09:00", "end": "17:00"}]}]
                },
            },
        )
        assert schedule.status_code == 201, schedule.text
        license_response = client.post(
            f"{root}/licenses",
            json={
                "kind": "narcotics_retail",
                "holder": "薬局花子",
                "issuer": "東京都知事",
                "number": "免許1",
                "valid_from": "2025-01-01",
                "expires_on": "2027-01-01",
                "confirmed": True,
            },
        )
        assert license_response.status_code == 201, license_response.text

        base = {"prefecture": "01", "fee_schedule": "4"}
        installed = {"electronic_certificate_installed_at": "2025-04-01T09:00:00+09:00"}
        old = client.post(
            path,
            json={
                **base,
                "institution": "0123456",
                "designated_on": "2025-03-01",
                "valid_from": "2025-04-01",
            },
        )
        assert old.status_code == 201, old.text
        assert old.json()["corporation_id"] == corporation_id
        old_path = f"{path}/{old.json()['id']}"
        assert client.patch(f"{old_path}/certificate", json=installed).status_code == 200
        old_active = client.post(
            history_updates,
            json={
                "kind": "insurance_designation_ready",
                "code": "0140123456",
                "designated_on": "2025-03-01",
                "valid_from": "2025-04-01",
                **installed,
            },
        )
        assert old_active.status_code == 201, old_active.text
        missing_predecessor = client.post(
            path,
            json={
                **base,
                "institution": "0123457",
                "designated_on": "2026-05-10",
                "valid_from": "2026-06-01",
                "predecessor_id": "missing",
            },
        )
        assert missing_predecessor.status_code == 404, missing_predecessor.text
        assert len(client.get(path).json()) == 1
        successor_designation = {
            **base,
            "institution": "0123457",
            "designated_on": "2026-05-10",
            "valid_from": "2026-06-01",
            "predecessor_id": old.json()["id"],
        }
        mismatch = client.post(
            path,
            json={**successor_designation, "corporation_id": successor_id},
        )
        assert mismatch.status_code == 422, mismatch.text
        assert len(client.get(path).json()) == 1
        transfer = client.patch(
            f"{root}/corporation",
            json={"corporation_id": successor_id, "effective_date": "2026-05-20"},
        )
        assert transfer.status_code == 200, transfer.text
        new = client.post(
            history_updates,
            json={
                "kind": "insurance_designation_pending",
                **successor_designation,
                "corporation_id": successor_id,
            },
        )
        assert new.status_code == 201, new.text
        assert new.json()["corporation_id"] == successor_id
        new_path = f"{path}/{new.json()['id']}"
        blocked = client.post(f"{new_path}/activate", json={})
        assert blocked.status_code == 422, blocked.text
        params = {"as_of": "2026-06-01"}
        assert (
            client.get(snapshot_url, params=params).json()["insurance_designation"]["code"]
            == "0140123456"
        )
        ready = {
            "kind": "insurance_designation_ready",
            "code": "0140123457",
            "designated_on": "2026-05-10",
            "valid_from": "2026-06-01",
        }
        rejected = client.post(
            history_updates,
            json={**ready, "electronic_certificate_installed_at": "2999-06-10T09:00:00+09:00"},
        )
        assert rejected.status_code == 422, rejected.text
        assert (
            client.get(snapshot_url, params=params).json()["insurance_designation"]["code"]
            == "0140123456"
        )
        applied = client.post(
            history_updates,
            json={**ready, "electronic_certificate_installed_at": "2026-06-10T09:00:00+09:00"},
        )
        assert applied.status_code == 201, applied.text

        current = client.get(snapshot_url, params=params)
        historical = client.get(
            snapshot_url, params={**params, "recorded_as_of": old_active.json()["recorded_at"]}
        )
        assert current.status_code == historical.status_code == 200
        snapshot = current.json()
        assert snapshot["recorded_as_of"] is None
        assert snapshot["location"]["id"] == location_response.json()["id"]
        assert snapshot["location"]["latitude"] == 35.68
        assert snapshot["location"]["longitude"] == 139.76
        assert snapshot["store"]["corporation_id"] == successor_id
        assert snapshot["store"]["business_status"] == "open"
        assert historical.json()["store"]["corporation_id"] == corporation_id
        assert snapshot["opening_hours"]["opening_intervals"] == [
            {"start": "09:00", "end": "17:00"}
        ]
        assert snapshot["facility_licenses"][0]["id"] == license_response.json()["id"]
        assert snapshot["narcotics_retail_license"]["license_number"] == "免許1"
        assert snapshot["insurance_designation"]["code"] == "0140123457"
        assert snapshot["insurance_designation"]["designated_on"] == "2026-05-10"
        assert snapshot["insurance_designation"]["valid_from"] == "2026-06-01"
        assert snapshot["insurance_designation"]["predecessor_id"] == old.json()["id"]
        assert historical.json()["insurance_designation"]["code"] == "0140123456"

        backdated = client.post(
            path,
            json={
                **successor_designation,
                "institution": "0123458",
                "valid_from": "2026-05-10",
            },
        )
        assert backdated.status_code == 201, backdated.text
        assert backdated.json()["corporation_id"] == successor_id
