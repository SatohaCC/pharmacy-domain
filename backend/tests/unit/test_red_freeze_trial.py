"""Red 凍結検査の試行で使うテスト。"""

from pathlib import Path


def test_red_freeze_trial_marker() -> None:
    marker = Path(__file__).resolve().parents[2] / "red-freeze-trial-marker.txt"
    value = marker.read_text(encoding="utf-8").strip() if marker.is_file() else ""
    assert value == "ready", "trial marker must contain ready"
