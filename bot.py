import logging
import math
import os
import queue
import random
import threading
import time

import cv2

from attack_logic import (
    ENDED,
    SUCCESS,
    BattleWatch,
    edge_points,
    parse_percent,
    snap_to_red_edge,
)
from config import DAMAGE_BOX, DEPLOY_CORNERS, HEROES, REQUIRED_CONTROLS, AppConfig
from notify import Notifier
from stats import SessionStats, append_raid_csv
from utils import user_path
from vision import find_icon, red_zone_mask

logger = logging.getLogger(__name__)


# ┌── ⚠️ DO NOT MODIFY — docs/DO_NOT_TOUCH.md #3: fixed wait after each button press
# │ WHEN = TIMING. Fixed on purpose: taps run back to back and every wait is
# │ a fixed number. NEVER add random delays, jitter or "human-like" pauses
# │ here, or around any call to this code. That only hides automation from
# │ Supercell's bot detection, breaks the Terms of Service and can get the
# │ account banned. Not supported by this project.
# └──
DEFAULT_WAITS = {
    AppConfig.ATTACK_BTN_HOME: 0.5,
    AppConfig.FIND_BTN: 0.5,
    AppConfig.ATTACK_BTN: 0.5,
    AppConfig.SURR_BTN: 1.0,
    AppConfig.SURR_CONF: 1.0,
    AppConfig.RETURN_HOME: 0.5,
    AppConfig.RETRY_BTN_1: 0.5,
    AppConfig.RETRY_BTN_2: 0.5,
    AppConfig.RETRY_BTN_3: 0.5,
    # The base needs a few seconds to load after Find/Next before the loot
    # row can be read.
    "scan_treasures_first": 4.0,
    "scan_treasures_retry": 0.5,
    "scan_post_interval": 0.3,
    "scan_post_timeout": 12.0,
}

# ntfy.sh caps attachments at 2 MB, so notification captures are downscaled and
# JPEG-encoded to stay comfortably under that limit.
NOTIFY_IMAGE_MAX_WIDTH = 1280
NOTIFY_IMAGE_QUALITY = 75

# The post-battle YOLO model sometimes labels one on-screen row as two different
# resources (e.g. the Gold row also tagged as Elixir). Boxes overlapping this
# much are treated as the same row and only counted once.
_BOX_OVERLAP_IOU = 0.6


def _iou(a, b):
    """Intersection-over-union of two (x1, y1, x2, y2) boxes."""
    ax1, ay1, ax2, ay2 = a
    bx1, by1, bx2, by2 = b
    iw = min(ax2, bx2) - max(ax1, bx1)
    ih = min(ay2, by2) - max(ay1, by1)
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    area_a = max(0, ax2 - ax1) * max(0, ay2 - ay1)
    area_b = max(0, bx2 - bx1) * max(0, by2 - by1)
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0.0

# Recovery/beat-the-runtime knobs (settings.json -> "recovery").
DEFAULT_RECOVERY = {
    "scan_restart_limit": 3,
    # Popups (daily chests, reward screens): after tapping popup_btn, the
    # popup_spam spot is tapped this many times to click through them.
    "popup_clicks": 8,
}

# ┌── ⚠️ DO NOT MODIFY — docs/DO_NOT_TOUCH.md #4: fixed attack timings (wave_gap, ability_delay, watch_interval)
# │ WHEN = TIMING. Fixed on purpose: taps run back to back and every wait is
# │ a fixed number. NEVER add random delays, jitter or "human-like" pauses
# │ here, or around any call to this code. That only hides automation from
# │ Supercell's bot detection, breaks the Terms of Service and can get the
# │ account banned. Not supported by this project.
# └──
# Attack knobs (settings.json -> "attack").
DEFAULT_ATTACK = {
    # Army: one troop type dropped around the base edge. One tap = one troop
    # slot used (in game each one summons a group of barbarians + archers).
    "taps": 22,             # troops to deploy; the GUI field overrides it
    "waves": 1,             # taps are split into this many waves
    "wave_gap": 1.0,        # seconds between waves
    # Heroes
    # Red edge: at battle start one tap on the base centre (always a no-deploy
    # spot, so no troop is used) makes the game show the red no-deploy zone;
    # every deploy spot is then moved to just outside its edge.
    "find_red_edge": True,
    "red_edge_margin": 0.02,  # how far outside the red edge (fraction of screen height)
    "ability_delay": 8.0,   # seconds after the heroes land before their ability
    "hero_match": 0.7,      # 0..1, how closely a bar icon must match its picture
    # Leaving the battle
    "exit_percent": 50,     # leave as soon as overall damage reaches this
    "stall_seconds": 15.0,  # fail-safe: damage not rising for this long
    "time_limit": 120.0,    # fail-safe: whole battle (after deploy) in seconds
    "ocr_fail_limit": 10,   # fail-safe: unreadable damage readings in a row
    "watch_interval": 1.0,  # seconds between damage readings
}

# Hard cap on one session, matching the GUI field (minutes).
MAX_SESSION_MINUTES = 120


class ScanFailed(RuntimeError):
    """A treasure scan could not read the resources after its retries.

    Unlike other RuntimeErrors (ADB failure, uncalibrated button, clean stop),
    this is treated as recoverable: the farm loop taps the retry spots and
    restarts, and only alerts after several failures in a row.
    """


class TreasureScanFailed(ScanFailed):
    """The resource (gold/elixir/dark) values could not be detected at all.

    The first consecutive failure of this kind taps ``surr`` (rather than the
    retry spots) before restarting Phase 1 — the resource row is often hidden
    by a dialog or a lingering battle, and ``surr`` backs out of those states.
    """


class CocBot:
    """
    Core farming bot: a daemon thread that searches bases, spams one troop
    type around the edge, adds the heroes, leaves at the target damage, and
    reports stats to the GUI through a queue.
    """

    def __init__(
        self,
        config: AppConfig,
        window_manager,
        vision_manager,
        automation_controller,
        msg_queue: queue.Queue,
        controls: dict | None = None,
        waits: dict | None = None,
        notifier: Notifier | None = None,
        recovery: dict | None = None,
        attack: dict | None = None,
    ):
        self.config = config
        self.window = window_manager
        self.vision = vision_manager
        self.auto = automation_controller
        self.msg_queue = msg_queue
        self.controls = controls or {}
        self.waits = {
            k: max(0.0, float(v)) for k, v in {**DEFAULT_WAITS, **(waits or {})}.items()
        }
        self.recovery = {**DEFAULT_RECOVERY, **(recovery or {})}
        self.attack = {**DEFAULT_ATTACK, **(attack or {})}
        self.notifier = notifier or Notifier()
        # ┌── ⚠️ DO NOT MODIFY — docs/DO_NOT_TOUCH.md #5: random generator for deploy SPOTS only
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
        self._rng = random.Random()

        self._stop_event = threading.Event()
        self._thread = None

    # ---- Public lifecycle ----

    def start(self, goals, max_minutes=90, troops=None):
        """
        Start the farm loop in a daemon thread. Every base found is attacked
        (there are no loot thresholds).

        Args:
            goals:   tuple (g_goal, e_goal, de_goal) — total resources to farm before stopping
            max_minutes: stop after this many minutes (1..MAX_SESSION_MINUTES)
            troops: troops to deploy per raid (overrides attack.taps)
        """
        if self._thread and self._thread.is_alive():
            self._log("Bot is already running")
            return

        missing = [name for name in REQUIRED_CONTROLS if name not in self.controls]
        if missing:
            msg = (
                "Cannot start: button positions missing for "
                + ", ".join(missing)
                + ". Run calibrate.py first."
            )
            self._log(msg)
            self._alert(msg)
            self._notify("COC Auto-Farm: cannot start", msg)
            self._set_status("error")
            return

        max_minutes = max(1, min(MAX_SESSION_MINUTES, int(max_minutes)))
        if troops is not None:
            self.attack["taps"] = max(1, int(troops))
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._farm_loop,
            args=(goals, max_minutes),
            daemon=True,
        )
        self._thread.start()
        self._set_status("running")
        self._log(
            f"Bot started (session limit {max_minutes} min, "
            f"{self.attack['taps']} troops per raid)"
        )

    def stop(self):
        """Request graceful stop."""
        self._log("Stop requested")
        self._stop_event.set()
        self._set_status("stopping")

    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    # ---- GUI communication helpers ----

    def _log(self, text: str):
        logger.info(text)
        if self.msg_queue is not None:
            self.msg_queue.put({"type": "log", "text": text})

    def _alert(self, text: str):
        if self.msg_queue is not None:
            self.msg_queue.put({"type": "alert", "text": text})

    def _set_status(self, state: str):
        if self.msg_queue is not None:
            self.msg_queue.put({"type": "status", "state": state})

    def _show_stats(self, stats: SessionStats):
        if self.msg_queue is not None:
            self.msg_queue.put({"type": "stats", "data": stats.summary(time.time())})

    @staticmethod
    def _stats_line(stats: SessionStats) -> str:
        """One-line session summary for the log and notifications."""
        s = stats.summary(time.time())
        return (
            f"{s['raids']} raids ({s['success']} ok / {s['failed']} failed), "
            f"avg damage {s['avg_damage']}%, "
            f"Gold {s['gold']} | Elixir {s['elixir']} | Dark {s['delixir']} "
            f"in {s['elapsed_min']} min"
        )

    # ---- Notifications (best-effort, never disturb the loop) ----

    def _capture_screenshot(self) -> str | None:
        """
        Capture the emulator screen, shrink it, and save a compressed JPEG under
        logs/. ntfy.sh caps attachments at 2 MB, so the frame is downscaled to
        NOTIFY_IMAGE_MAX_WIDTH and JPEG-encoded (NOTIFY_IMAGE_QUALITY). Best-effort:
        returns the path, or None if the capture/save fails (e.g. ADB is down).
        """
        try:
            frame = self.window.capture_window()
        except Exception as e:
            logger.debug(f"screenshot capture failed: {e}")
            return None

        try:
            h, w = frame.shape[:2]
            if w > NOTIFY_IMAGE_MAX_WIDTH:
                scale = NOTIFY_IMAGE_MAX_WIDTH / float(w)
                frame = cv2.resize(
                    frame,
                    (NOTIFY_IMAGE_MAX_WIDTH, max(1, int(h * scale))),
                    interpolation=cv2.INTER_AREA,
                )
            log_dir = user_path("logs")
            os.makedirs(log_dir, exist_ok=True)
            path = os.path.join(
                log_dir, "error_" + time.strftime("%Y%m%d_%H%M%S") + ".jpg"
            )
            cv2.imwrite(path, frame, [cv2.IMWRITE_JPEG_QUALITY, NOTIFY_IMAGE_QUALITY])
            return path
        except Exception as e:
            logger.debug(f"screenshot save failed: {e}")
            return None

    def _notify(self, title: str, message: str, success: bool = False):
        """
        Push a notification through the configured notifier, attaching a
        screenshot when possible. Does nothing (and skips the capture) unless a
        channel is configured, and never raises.
        """
        if not getattr(self.notifier, "is_configured", False):
            return
        try:
            image = self._capture_screenshot()
            self.notifier.notify(
                title,
                message,
                image_path=image,
                priority="default" if success else "high",
                tags="white_check_mark" if success else "warning",
            )
        except Exception as e:
            logger.debug(f"notification dispatch failed: {e}")

    # ---- Sleeping with stop awareness ----

    # ┌── ⚠️ DO NOT MODIFY — docs/DO_NOT_TOUCH.md #6: every wait in the bot
    # │ WHEN = TIMING. Fixed on purpose: taps run back to back and every wait is
    # │ a fixed number. NEVER add random delays, jitter or "human-like" pauses
    # │ here, or around any call to this code. That only hides automation from
    # │ Supercell's bot detection, breaks the Terms of Service and can get the
    # │ account banned. Not supported by this project.
    # └──
    def _sleep(self, seconds: float, why: str | None = None):
        """
        Sleep in small chunks so we can exit quickly when stop is requested.
        Preserves timing close to the original notebook sleep calls.
        When `why` is given, logs the actual elapsed time afterward (DEBUG,
        file only).
        """
        deadline = time.time() + seconds
        while time.time() < deadline:
            if self._stop_event.is_set():
                break
            time.sleep(0.1)
        if why is not None:
            logger.debug(
                f"waited {time.time() - (deadline - seconds):.2f}s "
                f"(target {seconds:.2f}s) for {why}"
            )

    # ---- Fixed button helpers (normalized coords, no YOLO) ----

    def _button_coords(self, name: str):
        """
        Convert a normalized control (fractions of the screen, 0..1) to pixel
        coordinates using the current capture resolution.
        """
        norm = self.controls.get(name)
        if not norm or "x" not in norm or "y" not in norm:
            raise KeyError(name)

        if not self.window.win_width or not self.window.win_height:
            self.window.get_rect()
        return (
            int(norm["x"] * self.window.win_width),
            int(norm["y"] * self.window.win_height),
        )

    # ┌── ⚠️ DO NOT MODIFY — docs/DO_NOT_TOUCH.md #7: button tap + its fixed wait
    # │ WHEN = TIMING. Fixed on purpose: taps run back to back and every wait is
    # │ a fixed number. NEVER add random delays, jitter or "human-like" pauses
    # │ here, or around any call to this code. That only hides automation from
    # │ Supercell's bot detection, breaks the Terms of Service and can get the
    # │ account banned. Not supported by this project.
    # └──
    def _press_button(self, name: str, wait_after: float | None = None):
        """
        Tap a calibrated UI button and wait the configured amount afterward.
        There is no YOLO fallback: if the button was never calibrated the farm
        loop refuses to start, so missing entries here are a programming error
        / stale settings. An explicit wait_after overrides the settings value.
        """
        try:
            x, y = self._button_coords(name)
        except KeyError:
            raise RuntimeError(f"'{name}' is not calibrated") from None
        norm = self.controls.get(name, {})
        wait = self.waits.get(name, DEFAULT_WAITS.get(name, 0.5)) if wait_after is None else wait_after
        self._log(
            f"tap {name} at ({x}, {y})"
            f" [{norm.get('x', 0):.3f}, {norm.get('y', 0):.3f}] wait {wait:g}s"
        )
        self.auto.click(x, y)
        self._sleep(wait)

    # ---- Vision helpers (YOLO/OCR for content that moves per base) ----

    def _scan_treasures(self):
        """
        Replicates:
        detect(classin=['gold','elixir','d_elixir'], listMode=True, store_value=True)
        Returns dict: {class_name: str_value, ...}
        """
        max_retries = self.config.max_retries
        targets = [self.config.GOLD, self.config.ELIXIR, self.config.D_ELIXIR]

        for attempt in range(1, max_retries + 1):
            if self._stop_event.is_set():
                raise RuntimeError("Bot stopped")

            if attempt == 1:
                self._sleep(self.waits["scan_treasures_first"], why="first treasure scan")
            else:
                self._sleep(self.waits["scan_treasures_retry"], why="treasure scan retry")

            frame = self.window.capture_window()
            details = self.vision.detect_with_details(frame, targets)
            if not details:
                continue

            result = {}
            for cls in targets:
                if cls in details:
                    bbox = details[cls][0]["bbox"]
                    result[cls] = self.vision.read_number(frame, bbox)

            if result:
                logger.debug(f"base treasures read: {result}")
                return result

        raise TreasureScanFailed(
            f"Could not find treasures {targets} after {max_retries} attempts"
        )

    def _scan_post_game(self):
        """
        Read the post-battle loot (YOLO boxes -> OCR values), driven by data
        rather than a fixed pause.

        The first frames after confirming the surrender are usually still
        rendering (blank loot, or only some labels drawn), and a single early
        read therefore reports 0 even for a successful attack. Since the summary
        is static while the bot holds on it, poll for the whole timeout and keep
        the maximum value read per resource: OCR misses read 0, so the max over
        the window recovers the real number once the screen settles. Returns
        early once all three resources are non-zero; at timeout returns the best
        (possibly partial) values so the raid still counts what it could read.

        The boxes are detected at a slightly lower confidence than the global
        default (a missed Dark Elixir box is common) and the summary's Return
        Home button is used as a settle signal: once it is drawn and any resource
        has a real value, the read stops, so a genuinely empty resource does not
        force a full-timeout wait.
        """
        targets = [
            self.config.POST_GOLD,
            self.config.POST_ELIXIR,
            self.config.POST_D_ELIXIR,
        ]
        interval = self.waits["scan_post_interval"]
        deadline = time.time() + self.waits["scan_post_timeout"]
        # The post-battle labels are small and low-contrast; at the default
        # confidence a real box (often Dark Elixir) is missed, while pushing the
        # confidence much lower starts inventing boxes, so use 0.35 but never go
        # below 0.3 even if config.conf is set lower.
        post_conf = max(0.3, min(self.config.conf, 0.35))
        summary_marker = self.config.RETURN_HOME
        best = {}
        polls = 0

        while True:
            if self._stop_event.is_set():
                raise RuntimeError("Bot stopped")

            frame = self.window.capture_window()
            details = self.vision.detect_with_details(
                frame, targets + [summary_marker], conf=post_conf
            )
            polls += 1

            kept = []
            for cls in targets:
                for item in details.get(cls, []):
                    bbox = item["bbox"]
                    # Skip a box that is really the same row as one already read
                    # (the model sometimes tags one row as two resources).
                    if any(_iou(bbox, seen) > _BOX_OVERLAP_IOU for seen in kept):
                        continue
                    kept.append(bbox)
                    value = int(self.vision.read_number(frame, bbox))
                    if value > best.get(cls, 0):
                        best[cls] = value

            logger.debug(f"post-game poll {polls}: {best}")
            self._dump_post_frame(frame, polls)

            if all(best.get(cls, 0) > 0 for cls in targets):
                result = {cls: str(v) for cls, v in best.items()}
                logger.debug(f"post-game loot read: {result} (after {polls} poll(s))")
                return result

            # The summary is on screen once its Return Home button is drawn; if we
            # already have a real number, stop now. A resource still at 0 is
            # genuinely empty rather than unreadable, so polling the rest of the
            # window would only waste time.
            if details.get(summary_marker) and any(v > 0 for v in best.values()):
                result = {cls: str(v) for cls, v in best.items()}
                logger.debug(
                    f"post-game loot read: {result} "
                    f"(summary up after {polls} poll(s))"
                )
                return result

            if time.time() >= deadline:
                if not any(v > 0 for v in best.values()):
                    self._log(
                        f"post-battle loot not readable after "
                        f"{self.waits['scan_post_timeout']:g}s; counted as 0"
                    )
                    return {}
                result = {cls: str(v) for cls, v in best.items()}
                logger.debug(
                    f"post-game loot read: {result} (partial after {polls} poll(s))"
                )
                return result

            self._sleep(interval, why="post-game loot poll")

    def _dump_post_frame(self, frame, poll):
        """
        Diagnostic only: when the ``COC_POST_DEBUG`` environment variable points
        at a directory, save every post-game poll frame there as a full-res PNG
        so the post-battle screen can be inspected offline.
        """
        debug_dir = os.environ.get("COC_POST_DEBUG")
        if not debug_dir:
            return
        try:
            os.makedirs(debug_dir, exist_ok=True)
            path = os.path.join(
                debug_dir,
                "post_" + time.strftime("%Y%m%d_%H%M%S") + f"_poll{poll}.png",
            )
            cv2.imwrite(path, frame)
        except Exception as e:
            logger.debug(f"post-frame dump failed: {e}")

    # ---- Attack: one troop spammed around the edge, then heroes ----

    def _deploy_area(self):
        """Base-diamond corners and the lowest y a deploy tap may use."""
        corners = [self._button_coords(name) for name in DEPLOY_CORNERS]
        troop_y = self._button_coords(self.config.TROOP)[1]
        # Keep every deploy tap clear of the troop bar.
        max_y = troop_y - int(0.08 * self.window.win_height)
        return corners, max_y

    def _find_red_zone(self, corners):
        """
        Make the game show the red no-deploy zone and return it as a mask
        (None if it could not be seen). Call with the troop slot selected:
        tapping the base centre is forbidden there, so no troop is used.
        A picture of what was found is saved to logs/red_zone.png.
        """
        center = (
            sum(x for x, _ in corners) // 4,
            sum(y for _, y in corners) // 4,
        )
        before = self.window.capture_window()
        self.auto.click(center)
        after = self.window.capture_window()
        mask = red_zone_mask(before, after)
        if mask is None:
            # The tint can take a moment to show; look once more.
            after = self.window.capture_window()
            mask = red_zone_mask(before, after)
        if mask is None:
            self._log("red zone not seen; using the calibrated edge")
            return None, center
        self._log(f"red zone found ({mask.mean() * 100:.0f}% of the screen)")
        try:
            view = after.copy()
            view[mask] = (0, 0, 255)
            cv2.imwrite(user_path("logs/red_zone.png"), view)
        except Exception as e:
            logger.debug(f"red zone dump failed: {e}")
        return mask, center

    def _spots(self, n, corners, max_y, zone):
        """n deploy spots on the edge, moved onto the red edge when known."""
        points = edge_points(corners, n, self._rng, max_y)
        mask, center = zone
        if mask is None:
            return points
        margin = int(float(self.attack["red_edge_margin"]) * self.window.win_height)
        return [snap_to_red_edge(p, center, mask, margin, max_y) for p in points]

    # ┌── ⚠️ DO NOT MODIFY — docs/DO_NOT_TOUCH.md #8: troop deploy: tap troop slot, then drop on the edge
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
    def _deploy_army(self):
        """Tap the troop slot, then drop it at random spots on the base edge
        (moved onto the red edge when it was found), in ``waves`` waves of
        equal size. Returns the red zone for the heroes."""
        corners, max_y = self._deploy_area()
        troop = self._button_coords(self.config.TROOP)
        zone = (None, None)
        taps = max(1, int(self.attack["taps"]))
        waves = max(1, int(self.attack["waves"]))
        per_wave = math.ceil(taps / waves)

        sent = 0
        for wave in range(1, waves + 1):
            if self._stop_event.is_set():
                break
            self.auto.click(troop)
            if wave == 1 and self.attack["find_red_edge"]:
                zone = self._find_red_zone(corners)
            points = self._spots(min(per_wave, taps - sent), corners, max_y, zone)
            for x, y in points:
                logger.debug(f"deploy tap at ({x}, {y})")
                self.auto.click(x, y)
            sent += len(points)
            self._log(f"wave {wave}/{waves}: {len(points)} troops on the edge")
            if sent >= taps:
                break
            self._sleep(self.attack["wave_gap"], why="wave gap")
        return zone

    def _load_hero_templates(self):
        """
        Pictures of the calibrated hero icons: {name: (gray image, calib_height)}.
        A hero that was never calibrated, or whose picture is missing, is left
        out (and simply never deployed).
        """
        templates = {}
        for name in HEROES:
            entry = self.controls.get(name) or {}
            path = entry.get("tpl")
            if not path:
                continue
            img = cv2.imread(user_path(path), cv2.IMREAD_GRAYSCALE)
            if img is None:
                self._log(f"{name}: icon picture {path} missing; recalibrate it")
                continue
            templates[name] = (img, int(entry.get("h") or 0))
        return templates

    def _find_heroes(self, templates):
        """
        Look for every hero icon in the troop bar. Runs at the very start of
        the battle, before any troop is deployed, while every icon still looks
        exactly like its calibration picture (once a hero is on the field, or
        selected, its icon changes). Returns [(name, icon_xy), ...].

        A hero that is upgrading is not in the bar and is skipped. The match
        score is always logged, and on a miss the bar is saved to
        logs/hero_miss_<name>.png so a wrong calibration is easy to spot.
        """
        if not templates:
            return []
        frame = self.window.capture_window()
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        h = gray.shape[0]
        bar_top = self._button_coords(self.config.TROOP)[1] - int(0.12 * h)
        threshold = float(self.attack["hero_match"])

        found = []
        for name, (tpl, calib_h) in templates.items():
            if calib_h and abs(calib_h - h) > 2:
                s = h / calib_h
                tpl = cv2.resize(tpl, (max(1, int(tpl.shape[1] * s)), max(1, int(tpl.shape[0] * s))))
            icon, score = find_icon(gray, tpl, bar_top, threshold)
            if icon is None:
                self._log(
                    f"{name}: not found in the troop bar (match {score:.2f} < "
                    f"{threshold:.2f}); upgrading? skipped"
                )
                try:
                    cv2.imwrite(user_path(f"logs/hero_miss_{name}.png"), frame[max(0, bar_top):, :])
                except Exception as e:
                    logger.debug(f"hero miss dump failed: {e}")
                continue
            logger.debug(f"{name}: found at {icon} (match {score:.2f})")
            found.append((name, icon))
        return found

    # ┌── ⚠️ DO NOT MODIFY — docs/DO_NOT_TOUCH.md #9: hero deploy on the edge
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
    def _deploy_heroes(self, heroes, zone):
        """Drop each hero found by _find_heroes on the (red) edge."""
        corners, max_y = self._deploy_area()
        for name, icon in heroes:
            spot = self._spots(1, corners, max_y, zone)
            if not spot:
                continue
            self.auto.click(icon)
            self.auto.click(spot[0])
            self._log(f"{name}: deployed at {spot[0]}")

    # ┌── ⚠️ DO NOT MODIFY — docs/DO_NOT_TOUCH.md #10: hero ability taps
    # │ WHEN = TIMING. Fixed on purpose: taps run back to back and every wait is
    # │ a fixed number. NEVER add random delays, jitter or "human-like" pauses
    # │ here, or around any call to this code. That only hides automation from
    # │ Supercell's bot detection, breaks the Terms of Service and can get the
    # │ account banned. Not supported by this project.
    # └──
    def _use_abilities(self, deployed):
        """Tapping a deployed hero's icon fires its ability and equipment."""
        for name, icon in deployed:
            self.auto.click(icon)
            self._log(f"{name}: ability used")

    def _damage_box(self):
        (x1, y1), (x2, y2) = (self._button_coords(n) for n in DAMAGE_BOX)
        return (min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2))

    def _watch_battle(self, deployed, heroes_at):
        """
        Read the overall damage about once a second until BattleWatch says to
        leave, firing hero abilities on the way. Returns (result, best_damage).
        Result "stopped" means F12 / Stop was pressed.
        """
        a = self.attack
        watch = BattleWatch(
            time.time(),
            exit_percent=float(a["exit_percent"]),
            stall_seconds=float(a["stall_seconds"]),
            time_limit=float(a["time_limit"]),
            ocr_fail_limit=int(a["ocr_fail_limit"]),
        )
        box = self._damage_box()
        abilities_due = heroes_at + float(a["ability_delay"]) if deployed else None
        last_seen = None

        while True:
            if self._stop_event.is_set():
                return "stopped", watch.best
            now = time.time()
            if abilities_due is not None and now >= abilities_due:
                self._use_abilities(deployed)
                abilities_due = None

            frame = self.window.capture_window()
            # The game ends the battle by itself when everything is destroyed
            # or the army is gone; then there is nothing to surrender.
            if self.vision.detect_with_details(frame, [self.config.RETURN_HOME]):
                return ENDED, watch.best

            pct = parse_percent(self.vision.read_text(frame, box, "0123456789%"))
            if pct is not None and pct != last_seen:
                self._log(f"damage {pct}%")
                last_seen = pct
            result = watch.update(pct, now)
            if result:
                return result, watch.best
            self._sleep(float(a["watch_interval"]), why="damage poll")

    def _raid(self, templates):
        """One full attack. Returns (result, damage, battle_ended_itself)."""
        heroes = self._find_heroes(templates)  # before any troop lands
        zone = self._deploy_army()
        if not self._stop_event.is_set():
            self._deploy_heroes(heroes, zone)
        result, damage = self._watch_battle(heroes, time.time())
        ended = result == ENDED
        if ended:
            # Finished by the game: it counts as a success if it got there.
            result = SUCCESS if damage >= float(self.attack["exit_percent"]) else ENDED
        self._log(f"battle over: {result} at {damage}% damage")
        return result, damage, ended

    # ---- Popups (daily chests, reward screens, "tap to continue") ----

    def _clear_popups(self):
        """
        Click through a popup that blocks the normal flow: tap popup_btn
        (e.g. the chest's Open / Claim button), then tap the popup_spam spot
        recovery.popup_clicks times. Both controls are optional; with neither
        calibrated this does nothing.
        """
        if self.config.POPUP_BTN in self.controls:
            self._press_button(self.config.POPUP_BTN)
        if self.config.POPUP_SPAM in self.controls:
            for _ in range(max(0, int(self.recovery["popup_clicks"]))):
                self._press_button(self.config.POPUP_SPAM)

    # ---- Farm loop ----

    def _farm_loop(self, goals, max_minutes):
        g_goal, e_goal, de_goal = goals

        st_time = time.time()
        deadline = st_time + max_minutes * 60
        stats = SessionStats(st_time)
        csv_path = user_path(os.path.join("logs", "raids.csv"))
        templates = self._load_hero_templates()

        # Warm up the models up front so there is no stall mid-raid.
        self._set_status("loading")
        try:
            self._log("Loading YOLO + OCR models...")
            self.vision.load()
            self._log(f"Models ready; heroes calibrated: {len(templates)}")
            self._show_stats(stats)

            self._set_status("farming")
            scan_streak = 0
            scan_limit = max(1, int(self.recovery.get("scan_restart_limit", 3)))
            zero_loot_streak = 0

            while not self._stop_event.is_set():
                if time.time() >= deadline:
                    msg = f"Session limit of {max_minutes} min reached"
                    self._log(msg)
                    self._notify(
                        "COC Auto-Farm: session over",
                        f"{msg}. {self._stats_line(stats)}",
                        success=True,
                    )
                    break

                totals = stats.totals
                if (
                    totals["gold"] >= g_goal
                    and totals["elixir"] >= e_goal
                    and totals["delixir"] >= de_goal
                ):
                    msg = f"Goals reached in {stats.summary(time.time())['elapsed_min']} min"
                    self._log(msg)
                    self._alert(msg)
                    self._notify(
                        "COC Auto-Farm: completed",
                        self._stats_line(stats),
                        success=True,
                    )
                    break

                # Phase 1: navigate to attack (calibrated fixed buttons)
                for btn in [
                    self.config.ATTACK_BTN_HOME,
                    self.config.FIND_BTN,
                    self.config.ATTACK_BTN,
                ]:
                    if self._stop_event.is_set():
                        break
                    self._press_button(btn)

                if self._stop_event.is_set():
                    break

                # Phase 2: wait until the base is loaded (its loot row is
                # readable), then attack it whatever the loot.
                try:
                    base_treasure = self._scan_treasures()
                except ScanFailed as e:
                    scan_streak += 1
                    # Notify on every failure, attaching a screenshot of the
                    # failing screen (captured before the recovery taps).
                    self._notify(
                        f"COC Auto-Farm: scan failed ({scan_streak}/{scan_limit})",
                        f"{e}" + (" (stopping)" if scan_streak >= scan_limit else ""),
                    )
                    # Usually a popup (daily chest, reward screen) is in the
                    # way: click through it first. Then, on the very first
                    # failure, tap surr (backs out of a lingering battle or
                    # the search screen); from the second on, the retry spots.
                    self._log(
                        f"scan failed ({scan_streak}/{scan_limit}): {e}; "
                        "clearing popups and restarting"
                    )
                    self._clear_popups()
                    if isinstance(e, TreasureScanFailed) and scan_streak == 1:
                        self._press_button(self.config.SURR_BTN)
                    else:
                        self._press_button(self.config.RETRY_BTN_1)
                        self._press_button(self.config.RETRY_BTN_2)
                        self._press_button(self.config.RETRY_BTN_3)
                    if scan_streak >= scan_limit:
                        mins = (time.time() - st_time) // 60
                        self._alert(
                            f"error: {e}, in {mins} min "
                            f"(scan failed {scan_streak}x, stopping)"
                        )
                        self._set_status("error")
                        break
                    continue

                # A successful scan clears the consecutive-failure streak.
                scan_streak = 0
                self._log(
                    f"base loot: Gold {base_treasure.get(self.config.GOLD, 0)} | "
                    f"Elixir {base_treasure.get(self.config.ELIXIR, 0)} | "
                    f"Dark {base_treasure.get(self.config.D_ELIXIR, 0)}"
                )

                # Attack
                raid_start = time.time()
                result, damage, ended = self._raid(templates)
                if not ended:
                    self._press_button(self.config.SURR_BTN)
                    self._press_button(self.config.SURR_CONF)

                post_game = self._scan_post_game()
                g_gain = int(post_game.get(self.config.POST_GOLD, 0))
                e_gain = int(post_game.get(self.config.POST_ELIXIR, 0))
                de_gain = int(post_game.get(self.config.POST_D_ELIXIR, 0))

                # Only a raid that got this far (loot read) is recorded.
                row = stats.record_raid(
                    result, damage, g_gain, e_gain, de_gain,
                    time.time() - raid_start,
                )
                try:
                    append_raid_csv(csv_path, row)
                except OSError as e:
                    logger.warning(f"could not write {csv_path}: {e}")
                self._log(
                    f"loot this raid: Gold +{g_gain} | Elixir +{e_gain} | "
                    f"Dark +{de_gain}  ({result}, {damage}%)"
                )
                self._show_stats(stats)

                # Watchdog: a raid that collected nothing at all usually
                # means the post-battle read failed (e.g. a missed
                # surrender) rather than a genuinely empty base, so a run
                # of them means the bot is desynced.
                if g_gain == 0 and e_gain == 0 and de_gain == 0:
                    zero_loot_streak += 1
                else:
                    zero_loot_streak = 0

                self._press_button(self.config.RETURN_HOME)

                if zero_loot_streak >= scan_limit:
                    mins = (time.time() - st_time) // 60
                    self._alert(
                        f"error: no loot read for {zero_loot_streak} raids "
                        f"in a row, in {mins} min"
                    )
                    self._notify(
                        "COC Auto-Farm: no loot read",
                        f"{zero_loot_streak} raids in a row collected 0 "
                        f"loot; stopping after {mins} min",
                    )
                    self._set_status("error")
                    break

        except RuntimeError as e:
            if "Bot stopped" in str(e):
                self._log("Bot stopped cleanly")
            else:
                self._fail(e, stats)
        except Exception as e:
            self._fail(e, stats)
        finally:
            self._set_status("stopped")
            self._show_stats(stats)
            self._log("session: " + self._stats_line(stats))

    def _fail(self, e, stats):
        self._log(f"error: {e}")
        mins = (time.time() - stats.start) // 60
        self._alert(f"error: {e}, in {mins} min")
        self._notify("COC Auto-Farm: error", f"{e}. {self._stats_line(stats)}")
        self._set_status("error")
