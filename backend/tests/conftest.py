"""テスト全体で共有する高速化フィクスチャとマーカー制御。"""

import pytest
from hypothesis import settings

from app.infrastructure.security import password_hasher

# 作業ツリーへの .hypothesis/ 生成を防ぎ、決定論的に再現できるようにする。
settings.register_profile("ci", database=None, derandomize=True)
settings.load_profile("ci")

_TEST_SCRYPT_N = 16
_TEST_SCRYPT_R = 1
_TEST_SCRYPT_P = 1
_PROD_SCRYPT_N = password_hasher._SCRYPT_N
_PROD_SCRYPT_R = password_hasher._SCRYPT_R
_PROD_SCRYPT_P = password_hasher._SCRYPT_P


@pytest.fixture(autouse=True)
def _configure_test_scrypt_parameters(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch
) -> None:
    """明示的に real_scrypt が付いたテスト以外では軽量な scrypt パラメータを使う。"""
    if request.node.get_closest_marker("real_scrypt") is not None:
        monkeypatch.setattr(password_hasher, "_SCRYPT_N", _PROD_SCRYPT_N)
        monkeypatch.setattr(password_hasher, "_SCRYPT_R", _PROD_SCRYPT_R)
        monkeypatch.setattr(password_hasher, "_SCRYPT_P", _PROD_SCRYPT_P)
        return

    monkeypatch.setattr(password_hasher, "_SCRYPT_N", _TEST_SCRYPT_N)
    monkeypatch.setattr(password_hasher, "_SCRYPT_R", _TEST_SCRYPT_R)
    monkeypatch.setattr(password_hasher, "_SCRYPT_P", _TEST_SCRYPT_P)
