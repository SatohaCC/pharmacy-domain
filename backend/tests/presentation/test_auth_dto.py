"""認証 API のリクエスト DTO が秘密値を保護することを確認する。"""

import pytest

from app.presentation.dto.auth import AuthLoginRequest, CreateVendorUserV2Request


@pytest.mark.parametrize("dto", [AuthLoginRequest, CreateVendorUserV2Request])
def test_password_is_masked_in_auth_requests(
    dto: type[AuthLoginRequest | CreateVendorUserV2Request],
) -> None:
    password = "SyntheticPasswordForTests!"
    data = {"email": "user@example.invalid", "password": password}
    if dto is CreateVendorUserV2Request:
        data["display_name"] = "テスト利用者"
    request = dto.model_validate(data)

    assert password not in str(request)
    assert password not in repr(request)
    assert password not in repr(request.model_dump())
    assert password not in request.model_dump_json()
