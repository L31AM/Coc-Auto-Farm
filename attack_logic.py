"""
Pure attack decisions: where to drop troops and when to leave a battle.

Nothing here touches ADB, OpenCV or the GUI, so every rule can be unit-tested.
"""

import math
import re

# Battle results. "success" means the exit percentage was reached; every
# other value is a fail-safe that ended the battle early.
SUCCESS = "success"
STALLED = "stalled"
TIMEOUT = "timeout"
OCR_FAIL = "ocr_fail"
ENDED = "ended"  # the game finished the battle on its own


# ┌── ⚠️ DO NOT MODIFY — docs/DO_NOT_TOUCH.md #11: deploy positions on the base edge
# │ WHEN = TIMING. Fixed on purpose: taps run back to back and every wait is
# │ a fixed number. NEVER add random delays, jitter or "human-like" pauses
# │ here, or around any call to this code. That only hides automation from
# │ Supercell's bot detection, breaks the Terms of Service and can get the
# │ account banned. Not supported by this project.
# │ WHERE = PLACEMENT. Random spots on the base edge are gameplay (they spread
# │ the army around the base). You MAY tune placement only through the
# │ calibrated deploy_* corners and attack.taps / attack.waves. Do NOT turn
# │ this randomness into timing (no random sleeps, no random tap order delays).
# └──
def edge_points(corners, n, rng, max_y=None):
    """
    ``n`` random points on the outline of the base diamond.

    ``corners`` is ``[top, right, bottom, left]`` as (x, y) guest pixels. Each
    point lands on one of the four edges, with longer edges picked more often,
    so the troops are spread all around the base. Points below ``max_y`` (the
    troop bar) are skipped so a deploy tap never hits a UI button.

    The randomness here only spreads troops around the base (a gameplay
    choice); it is not used for input timing.
    """
    edges = [(corners[i], corners[(i + 1) % 4]) for i in range(4)]
    lengths = [math.dist(a, b) for a, b in edges]
    if sum(lengths) == 0:
        return []

    points = []
    attempts = 0
    while len(points) < n and attempts < n * 20:
        attempts += 1
        a, b = rng.choices(edges, weights=lengths)[0]
        t = rng.random()
        x = a[0] + t * (b[0] - a[0])
        y = a[1] + t * (b[1] - a[1])
        if max_y is not None and y > max_y:
            continue
        points.append((int(x), int(y)))
    return points


def snap_to_red_edge(point, center, mask, margin, max_y=None):
    """
    Move a deploy ``point`` onto the edge of the red no-deploy zone.

    Walks the ray from the base ``center`` through ``point`` and finds the
    outermost red pixel of ``mask`` (``mask[y][x]`` truthy = red) on it, then
    returns the spot ``margin`` pixels beyond it. So a point inside the red
    zone is pushed out to its edge, and a point far outside is pulled in to it
    (troops land close to the buildings either way).

    Returns ``point`` unchanged when the ray never crosses the red zone, or
    when the snapped spot would be below ``max_y`` (the troop bar).
    """
    h, w = len(mask), len(mask[0])
    cx, cy = center
    dx, dy = point[0] - cx, point[1] - cy
    length = math.hypot(dx, dy)
    if length == 0:
        return point
    ux, uy = dx / length, dy / length

    last_red = None
    t = 0
    while True:
        x, y = int(cx + ux * t), int(cy + uy * t)
        if not (0 <= x < w and 0 <= y < h):
            break
        if mask[y][x]:
            last_red = t
        t += 1
    if last_red is None:
        return point

    t = last_red + margin
    x = min(w - 1, max(0, int(cx + ux * t)))
    y = min(h - 1, max(0, int(cy + uy * t)))
    if max_y is not None and y > max_y:
        return point
    return (x, y)


def parse_percent(text):
    """
    Overall-damage OCR text -> 0..100, or None when it can't be read.

    "53%" -> 53, "7" -> 7. OCR often reads the "%" sign as a digit
    ("53%" -> "539"), so a value above 100 is retried without its last digit.
    """
    digits = "".join(re.findall(r"\d", text or ""))
    if not digits:
        return None
    value = int(digits[:3])
    if value > 100 and len(digits) >= 2:
        value = int(digits[:2])
    return value if 0 <= value <= 100 else None


class BattleWatch:
    """
    Decides when to leave a battle from a stream of damage readings.

    Call ``update(percent_or_None, now)`` about once a second. It returns
    ``None`` while the battle should go on, or one result constant:

    - SUCCESS:  damage reached ``exit_percent``
    - STALLED:  damage has not gone up for ``stall_seconds`` (army is gone)
    - TIMEOUT:  ``time_limit`` seconds since the watch started
    - OCR_FAIL: ``ocr_fail_limit`` unreadable readings in a row
    """

    def __init__(self, start, exit_percent=50, stall_seconds=15.0,
                 time_limit=120.0, ocr_fail_limit=10):
        self.start = start
        self.exit_percent = exit_percent
        self.stall_seconds = stall_seconds
        self.time_limit = time_limit
        self.ocr_fail_limit = ocr_fail_limit
        self.best = 0
        self.last_rise = start
        self.misses = 0

    def update(self, percent, now):
        if percent is None:
            self.misses += 1
        else:
            self.misses = 0
            if percent > self.best:
                self.best = percent
                self.last_rise = now

        if self.best >= self.exit_percent:
            return SUCCESS
        if now - self.start >= self.time_limit:
            return TIMEOUT
        if self.misses >= self.ocr_fail_limit:
            return OCR_FAIL
        if now - self.last_rise >= self.stall_seconds:
            return STALLED
        return None
