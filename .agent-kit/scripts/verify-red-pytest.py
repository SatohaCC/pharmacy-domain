"""承認された pytest の失敗を、実際のテスト結果と照合する。"""

import sys
from collections.abc import Generator
from pathlib import Path

import pytest


class RedResult:
    """承認したケースのアサーション失敗だけを数える。"""

    def __init__(self, nodeid: str, expected: str) -> None:
        self.nodeid = nodeid
        self.expected = expected
        self.expected_failures = 0
        self.unexpected_failures = 0

    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_makereport(
        self, item: pytest.Item, call: pytest.CallInfo[None]
    ) -> Generator[None, pytest.TestReport, pytest.TestReport]:
        report = yield
        if report.failed:
            excinfo = call.excinfo
            if (
                report.when == "call"
                and item.nodeid == self.nodeid
                and excinfo is not None
                and excinfo.type is AssertionError
                and self.expected in str(excinfo.value)
            ):
                self.expected_failures += 1
            else:
                self.unexpected_failures += 1
        return report


def main() -> int:
    """収集・準備・実行エラーや、テストが成功した場合は検証を失敗にする。"""
    nodeid, expected, scope = sys.argv[1:]
    sys.path.insert(0, str(Path.cwd()))
    result = RedResult(nodeid, expected)
    args = ["-n", "0", "-q", "tests" if scope == "suite" else nodeid]
    status = pytest.main(args, plugins=[result])
    if (
        status == pytest.ExitCode.TESTS_FAILED
        and result.expected_failures == 1
        and result.unexpected_failures == 0
    ):
        return 0
    print(f"承認されたアサーション失敗を確認できませんでした: {nodeid}", file=sys.stderr)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
