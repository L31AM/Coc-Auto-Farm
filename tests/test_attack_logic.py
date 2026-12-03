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
