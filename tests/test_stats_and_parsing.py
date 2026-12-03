import csv

from attack_logic import STALLED, SUCCESS
from bot import _iou
from stats import SessionStats, append_raid_csv
from vision import parse_loot_number


def test_parse_loot_number():
    assert parse_loot_number("1,234,567") == "1234567"
    assert parse_loot_number("1.234.567") == "1234567"
    assert parse_loot_number("+650K") == "650000"
    assert parse_loot_number("1.2M") == "1200000"
    assert parse_loot_number("Gold") == "0"
    assert parse_loot_number("") == "0"


def test_parse_loot_number_rejects_ocr_slips():
    # a trailing "8" read as "B" would otherwise be 12 trillion
    assert parse_loot_number("12345B") == "0"


def test_iou():
    assert _iou((0, 0, 10, 10), (0, 0, 10, 10)) == 1.0
    assert _iou((0, 0, 10, 10), (20, 20, 30, 30)) == 0.0
    assert abs(_iou((0, 0, 10, 10), (5, 0, 15, 10)) - 1 / 3) < 1e-9


def test_stats_summary():
    s = SessionStats(start=0)
    s.record_raid(SUCCESS, 55, 300_000, 200_000, 1_000, 40)
    s.record_raid(STALLED, 30, 100_000, 100_000, 0, 50)
    out = s.summary(now=1800)  # half an hour
    assert out["raids"] == 2
    assert out["success"] == 1
    assert out["failed"] == 1
    assert out["avg_damage"] == 42  # round(42.5) -> banker's rounding
    assert out["gold"] == 400_000
    assert out["gold_h"] == 800_000
    assert out["elapsed_min"] == 30


def test_stats_summary_empty():
    out = SessionStats(start=100).summary(now=100)
    assert out["raids"] == 0
    assert out["avg_damage"] == 0
    assert out["gold_h"] == 0


def test_raids_csv_writes_header_once(tmp_path):
    path = tmp_path / "raids.csv"
    s = SessionStats(start=0)
    append_raid_csv(path, s.record_raid(SUCCESS, 51, 1, 2, 3, 10))
    append_raid_csv(path, s.record_raid(STALLED, 20, 4, 5, 6, 11))
    with open(path, encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert [r["result"] for r in rows] == [SUCCESS, STALLED]
    assert rows[1]["gold"] == "4"


def test_find_icon_finds_and_rejects():
    import numpy as np

    from vision import find_icon

    rng = np.random.default_rng(0)
    frame = rng.integers(0, 255, (400, 600), dtype=np.uint8)
    icon = frame[330:370, 200:240].copy()  # a 40x40 patch inside the bar area
    pos, score = find_icon(frame, icon, y_from=300)
    assert pos == (220, 350) and score > 0.99
    # a picture that is not on screen: no position, low score reported
    other = rng.integers(0, 255, (40, 40), dtype=np.uint8)
    pos, score = find_icon(frame, other, y_from=300)
    assert pos is None and score < 0.7


def test_red_zone_mask_finds_the_tinted_region():
    import numpy as np

    from vision import red_zone_mask

    rng = np.random.default_rng(1)
    before = rng.integers(40, 120, (300, 400, 3), dtype=np.uint8)
    after = before.copy()
    after[100:200, 150:300, 2] += 80          # zone tinted red
    after[10:13, 10:13, 2] += 80              # tiny speck (animation) ignored
    mask = red_zone_mask(before, after)
    assert mask is not None
    assert mask[150, 200] and not mask[11, 11] and not mask[250, 50]


def test_red_zone_mask_none_when_nothing_changed():
    import numpy as np

    from vision import red_zone_mask

    frame = np.full((100, 100, 3), 80, dtype=np.uint8)
    assert red_zone_mask(frame, frame.copy()) is None
