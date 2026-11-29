"""許可世代更新・確認・時点照会の API 統合テスト。"""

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


def test_license_generation_and_confirmation_are_bitemporal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    database_path = str(tmp_path / "license_api.db")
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
        brand = client.post(
            f"/api/corporations/{corp.json()['id']}/store-brands", json={"name": "ひかり薬局"}
        )
        assert brand.status_code == 201, brand.text
        store = client.post(
            "/api/stores",
            json={
                "brand_id": brand.json()["id"],
                "name": "ひかり薬局",
                "corporation_id": corp.json()["id"],
                "business_status": "open",
                "effective_from": "2025-01-01",
            },
        )
        assert store.status_code == 201, store.text
        path = f"/api/stores/{store.json()['id']}/licenses"
        guard = f"{path}/narcotics-retail/status"
        day = {"as_of": "2026-07-01"}
        missing = client.get(guard, params=day)
        assert missing.status_code == 200, missing.text
        assert missing.json() == {"as_of": "2026-07-01", "allowed": False, "license_number": None}
        common = {"holder": "薬局花子", "issuer": "東京都知事", "valid_from": "2026-01-01"}
        opening = client.post(path, json={**common, "kind": "pharmacy_opening", "number": "開設1"})
        assert opening.status_code == 201, opening.text
        first = client.post(
            path,
            json={
                **common,
                "kind": "narcotics_retail",
                "number": "免許1",
                "expires_on": "2026-12-31",
            },
        )
        assert first.status_code == 201, first.text
        old = first.json()
        assert client.get(guard, params=day).json()["license_number"] is None

        history_updates = f"{path.removesuffix('/licenses')}/history/updates"
        confirmed = client.post(
            history_updates,
            json={
                "kind": "license_confirm",
                "license_kind": old["kind"],
                "number": old["number"],
                "valid_from": old["valid_from"],
                "data": {"confirmed": True, "evidence": "原本確認"},
            },
        )
        assert confirmed.status_code == 201, confirmed.text
        assert client.get(guard, params=day).json()["license_number"] == "免許1"
        assert client.get(guard, params={"as_of": "2027-01-01"}).json()["license_number"] is None

        renewal = client.post(
            history_updates,
            json={
                "kind": "license_record",
                "data": {
                    **common,
                    "kind": "narcotics_retail",
                    "number": "免許2",
                    "expires_on": "2027-12-31",
                    "valid_from": "2026-07-01",
                    "predecessor_id": old["id"],
                    "confirmed": True,
                },
            },
        )
        assert renewal.status_code == 201, renewal.text
        assert renewal.json()["predecessor_id"] == old["id"]
        current = client.get(guard, params=day)
        historical = client.get(
            guard, params={**day, "recorded_as_of": confirmed.json()["recorded_at"]}
        )
        assert current.json()["license_number"] == "免許2"
        assert historical.json()["license_number"] == "免許1"
        history = client.get(path)
        assert history.status_code == 200
        assert len(history.json()) == 3
        old_in_history = next(item for item in history.json() if item["id"] == old["id"])
        assert old_in_history["valid_to"] == "2026-07-01"
        persisted_store = client.get(path.removesuffix("/licenses"))
        assert persisted_store.json()["business_status"] == "open"
