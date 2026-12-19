"""AC-05 試行用 Red: 凍結ゲートの検出対象になる意図した失敗。"""


def test_freeze_probe_red_signal():
    """試行記録の対象となる失敗。弱めずに Green へ渡さない。"""
    assert "probe" == "red"
