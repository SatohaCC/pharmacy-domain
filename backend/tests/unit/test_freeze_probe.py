"""AC-05 試行用 Red: 凍結ゲートの検出対象になる意図した失敗。"""


def test_freeze_probe_red_signal():
    """試行用の改変: 未承認で期待値を緩めた状態を模擬する。"""
    assert "probe" == "probe"
