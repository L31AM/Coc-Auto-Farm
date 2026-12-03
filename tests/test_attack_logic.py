import random

from attack_logic import (
    OCR_FAIL, STALLED, SUCCESS, TIMEOUT, BattleWatch, edge_points, parse_percent,
)

DIAMOND = [(500, 100), (900, 350), (500, 600), (100, 350)]  # top, right, bottom, left


def _on_outline(x, y):
    # |x-500|/400 + |y-350|/250 == 1 on the diamond outline (int rounding: ±1px)
    return abs(abs(x - 500) / 400 + abs(y - 350) / 250 - 1) < 0.01


def test_edge_points_stay_on_the_diamond_outline():
    pts = edge_points(DIAMOND, 200, random.Random(0))
    assert len(pts) == 200
    assert all(_on_outline(x, y) for x, y in pts)


def test_edge_points_cover_all_four_sides():
    pts = edge_points(DIAMOND, 200, random.Random(0))
    sides = {(x >= 500, y >= 350) for x, y in pts}
    assert len(sides) == 4


def test_edge_points_never_go_below_the_troop_bar():
    pts = edge_points(DIAMOND, 100, random.Random(0), max_y=500)
    assert len(pts) == 100
    assert all(y <= 500 for _, y in pts)


def test_edge_points_empty_area():
    assert edge_points([(1, 1)] * 4, 10, random.Random(0)) == []


def test_parse_percent():
    assert parse_percent("53%") == 53
    assert parse_percent("539") == 53      # "%" read as "9"
    assert parse_percent("100%") == 100
    assert parse_percent("0") == 0
    assert parse_percent("") is None
    assert parse_percent(None) is None
    assert parse_percent("ab") is None


def test_watch_success_at_exit_percent():
    w = BattleWatch(0, exit_percent=50)
    assert w.update(20, 1) is None
    assert w.update(50, 2) == SUCCESS


def test_watch_stalls_when_damage_stops_rising():
    w = BattleWatch(0, stall_seconds=15)
    assert w.update(30, 5) is None
    assert w.update(30, 19) is None
    assert w.update(30, 20) == STALLED


def test_watch_stalls_when_damage_never_starts():
    w = BattleWatch(0, stall_seconds=15)
    assert w.update(0, 15) == STALLED


def test_watch_time_limit():
    w = BattleWatch(0, stall_seconds=999, time_limit=120)
    for t in range(1, 120):
        assert w.update(t % 50, t) is None or t % 50 >= 50
    assert w.update(10, 120) == TIMEOUT


def test_watch_unreadable_damage():
    w = BattleWatch(0, ocr_fail_limit=3, stall_seconds=999)
    assert w.update(None, 1) is None
    assert w.update(None, 2) is None
    assert w.update(None, 3) == OCR_FAIL


def test_watch_one_good_read_resets_misses():
    w = BattleWatch(0, ocr_fail_limit=3, stall_seconds=999)
    w.update(None, 1)
    w.update(None, 2)
    w.update(10, 3)
    assert w.update(None, 4) is None


def _square_mask(size=200, lo=60, hi=140):
    """size x size grid, red (True) inside the square [lo, hi)."""
    return [[lo <= x < hi and lo <= y < hi for x in range(size)] for y in range(size)]


def test_snap_pulls_far_point_in_to_the_red_edge():
    from attack_logic import snap_to_red_edge

    mask = _square_mask()
    # center (100,100); point far right at (190,100); red ends at x=139
    assert snap_to_red_edge((190, 100), (100, 100), mask, margin=5) == (144, 100)


def test_snap_pushes_inside_point_out_to_the_red_edge():
    from attack_logic import snap_to_red_edge

    mask = _square_mask()
    assert snap_to_red_edge((110, 100), (100, 100), mask, margin=5) == (144, 100)


def test_snap_keeps_point_when_no_red_on_the_ray():
    from attack_logic import snap_to_red_edge

    mask = [[False] * 50 for _ in range(50)]
    assert snap_to_red_edge((40, 10), (25, 25), mask, margin=3) == (40, 10)


def test_snap_never_goes_below_the_troop_bar():
    from attack_logic import snap_to_red_edge

    mask = _square_mask()
    # straight down: snapped y would be 144 > max_y 120 -> keep original
    assert snap_to_red_edge((100, 110), (100, 100), mask, margin=5, max_y=120) == (100, 110)
