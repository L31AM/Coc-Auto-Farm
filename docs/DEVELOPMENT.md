# Development

## Full API reference

### `config.py` — `AppConfig`

Dataclass of tuning knobs.

| Member | Type | Default |
|--------|------|---------|
| `model_path` | `str` | `"models/best.pt"` |
| `conf` | `float` | `0.5` |
| `gpu` | `bool | None` | `None` |
| `max_retries` | `int` | `4` |
| `adb_host` | `str` | `"127.0.0.1"` |
| `adb_port` | `int` | `5555` |
| `adb_path` | `str` | `""` |
| control / label constants (`ATTACK_BTN_HOME`, `FIND_BTN`, `NXT_BTN`, `ATTACK_BTN`, `TROOP`, `SURR_BTN`, `SURR_CONF`, `RETURN_HOME`, `RETRY_BTN_1..3`, `GOLD`, `ELIXIR`, `D_ELIXIR`, `POST_GOLD`, `POST_ELIXIR`, `POST_D_ELIXIR`) | `str` | control / class-name strings |

Module level: `CONTROLS` (name, description, required) — the one list of
calibrated controls; `REQUIRED_CONTROLS`; `DEPLOY_CORNERS`, `DAMAGE_BOX`, `HEROES`.

### `adb.py`

```python
find_adb() -> str | None
# Any usable adb.exe: PATH -> platform-tools -> LDPlayer folder.

class EmulatorAdb:
    def __init__(self, host="127.0.0.1", port=5555, adb_path="", auto_scan=True)
    connected: bool            # property
    last_error: str
    def connect(self, timeout=15.0) -> bool   # connects + reads resolution
    def resolution(self) -> tuple[int, int]   # (width, height) guest pixels
    def screencap(self) -> np.ndarray | None  # BGR frame, None on failure
    def tap(self, x: int, y: int) -> bool     # guest pixel tap
```

Internals: `_run(args, timeout)` (subprocess, `CREATE_NO_WINDOW`),
`_is_device(serial)`, `_refresh_resolution()`.

### `window_manager.py` — `WindowManager`

```python
def __init__(self, adb)      # EmulatorAdb required; ADB-only (no desktop mode)
def get_rect(self)           # fills win_left/top/width/height from guest resolution
def capture_window(self) -> np.ndarray  # BGR frame via adb.screencap()
```

Attributes: `win_left`, `win_top`, `win_width`, `win_height`, `.adb`.

### `automation.py` — `AutomationController`

```python
def __init__(self, adb)      # EmulatorAdb required; ADB-only
def click(self, x, y=None)   # adb.tap(); single (x, y) tuple OK
```

### `vision.py` — `VisionManager`

```python
def __init__(self, config)
def load(self)                     # lazy YOLO + EasyOCR
def detect_with_details(self, frame, class_names, conf=None) -> dict[str, list[dict]]
    # items: {"center": (cx, cy), "bbox": (x1, y1, x2, y2)}
def read_number(self, frame, bbox) -> str
    # preprocess (upscale + grayscale) the bbox crop, OCR it, then return the
    # value as a plain integer string: separators stripped ("1,234,567" ->
    # "1234567") and K/M/B abbreviations expanded ("1.2M" -> "1200000");
    # "0" if nothing readable. Raw OCR text is logged at DEBUG.
def read_text(self, frame, bbox, allowlist) -> str   # raw OCR text of a region
def parse_loot_number(text) -> str   # module-level: the parsing above; reads > 100M -> "0"
def find_icon(frame, template, y_from, threshold=0.8) -> (x, y) | None
    # module-level: template-match a hero icon below y_from (the troop bar)
```

All coordinates are frame-relative (guest pixels in ADB mode).

### `bot.py` — `CocBot`

```python
class ScanFailed(RuntimeError)   # raised when a scan can't read its labels
class TreasureScanFailed(ScanFailed)   # subclass raised by _scan_treasures only
def __init__(self, config, window_manager, vision_manager,
             automation_controller, msg_queue, controls=None, waits=None,
             notifier=None, recovery=None, attack=None)
def start(self, targets, goals, max_minutes=90)   # refuses if REQUIRED_CONTROLS missing
def stop(self)                    # sets _stop_event (F12 points here)
def is_running(self) -> bool
# internals:
def _capture_screenshot() -> str | None     # saves downscaled logs/error_<ts>.jpg, best-effort
def _notify(title, message, success=False)  # push via notifier (skips capture if unconfigured)
def _press_button(self, name, wait_after=None)   # None -> self.waits[name]
def _button_coords(self, name) -> (x, y)   # normalized * guest resolution
def _scan_treasures(self) -> dict[str, str]
def _scan_post_game(self) -> dict[str, str]
def _dump_post_frame(self, frame, poll)   # diagnostic only; needs COC_POST_DEBUG
def _deploy_army(self) -> int             # troop slot + edge taps in waves
def _load_hero_templates(self) -> dict    # {hero: (icon image, calib height)}
def _deploy_heroes(self, templates) -> list   # [(hero, icon_xy)] actually deployed
def _use_abilities(self, deployed)        # tap each deployed hero's icon again
def _watch_battle(self, deployed, heroes_at) -> (result, best_damage)
def _raid(self, templates) -> (result, damage, ended_by_game)
def _farm_loop(self, targets, goals, max_minutes)
```

### `attack_logic.py` (pure, unit-tested)

```python
edge_points(corners, n, rng, max_y=None) -> list[(x, y)]   # random spots on the diamond
parse_percent(text) -> int | None                          # "53%" -> 53, "539" -> 53
class BattleWatch: update(percent_or_None, now) -> None | SUCCESS | STALLED | TIMEOUT | OCR_FAIL
```

### `stats.py`

```python
class SessionStats: record_skip(), record_raid(result, damage, gold, elixir, dark, seconds),
                    totals, summary(now) -> dict for the dashboard
append_raid_csv(path, row)   # logs/raids.csv, header on first write
```

`msg_queue` receives `{"type": "log"|"alert"|"status"|"stats", ...}` dicts.
`controls` maps button name → `{"x": fraction, "y": fraction}`.
`waits` overrides `DEFAULT_WAITS` (module-level dict) — merge is
`{**DEFAULT_WAITS, **waits}` with each value clamped to `>= 0`, so unknown or
missing keys fall back to code defaults. Keys are the button names plus
`scan_treasures_first/retry`, plus
`scan_post_interval` and `scan_post_timeout` for the data-driven post-battle
read: `_scan_post_game` polls every interval at a slightly reduced confidence
(a missed Dark Elixir box is common), keeps the max value per resource, ignores
boxes that overlap a row already read (`_iou`), and returns early once all three
are non-zero — or once the summary's `return_home` button is visible and any
value is readable (a genuinely empty resource shouldn't force the whole
timeout). At the timeout it returns the best partial, or `{}` so the raid counts
as 0. Point the `COC_POST_DEBUG` environment variable at a directory to make
`_scan_post_game` save every poll frame there as a full-res PNG (diagnostic
only; off by default).

`attack` overrides `DEFAULT_ATTACK` (module-level dict) like `recovery`; see
`docs/CONFIGURATION.md` for every key. The battle exit rules live in
`attack_logic.BattleWatch` so they can be tested without an emulator; the bot
only feeds it one OCR reading per `attack.watch_interval`. A battle the game
ends by itself is detected by the YOLO `return_home` label, and then the
surrender taps are skipped.

`_farm_loop` keeps a `SessionStats`; every raid whose loot read finished is
recorded and appended to `logs/raids.csv`, and a `{"type": "stats"}` message
updates the GUI dashboard after each raid and each skipped base. The `finally`
block logs the session summary on goals-met, time limit, error **and** manual
stop.

`recovery` overrides `DEFAULT_RECOVERY` (module-level dict) the same way, with
the single key `scan_restart_limit` (default 3). `_scan_treasures` raises
`TreasureScanFailed` (a `ScanFailed` subclass) when it exhausts its retries. `_farm_loop` warms up the models
(`vision.load()`) before the first raid, then wraps the scan call in
`except ScanFailed`. Every failure first calls `_notify` with a screenshot of the
failing screen (`_capture_screenshot` runs before the recovery taps below, so the
image is the pre-recovery screen); the terminal one adds " (stopping)". The
**first** consecutive failure, if it was the resource scan
(`isinstance(e, TreasureScanFailed) and scan_streak == 1`), taps `surr`; every
other failure taps `retry_btn_1`, `retry_btn_2`, then `retry_btn_3` (the attack
has not started, so no `surr_conf` or `return_home`) — both then restart the
outer loop. The count resets on any successful scan; on the
`scan_restart_limit`-th consecutive failure it stops (the notification already
said "stopping").

A separate `zero_loot_streak` watchdog counts raids whose post-battle Gold,
Elixir and Dark are all 0 (a missed surrender / unreadable end screen); any raid
with loot resets it, and at the same `scan_restart_limit` it notifies and stops.
A plain `RuntimeError("Bot stopped")` from a stopped scan is still treated as a
clean stop, not a failure.

### `notify.py` - `Notifier`

```python
notifier = Notifier(settings.get("notifications"))   # off unless enabled + topic set
notifier.is_configured          # True only when enabled and a topic is present
notifier.notify(title, message, image_path=None, *, blocking=False,
                priority=None, tags=None)            # -> bool (True if attempted)
```

Push notifications over [ntfy.sh](https://ntfy.sh), standard library only
(`urllib`). A text message is a `POST` to `{server}/{topic}`; when `image_path`
is given the file is uploaded with `PUT` (ntfy shows it inline). If the capture
is missing, over `attachment_max_bytes` (default 1.8 MB), or the upload fails
(e.g. ntfy.sh's 2 MB limit → HTTP 413), it **falls back to the text-only
message** so the alert still arrives. Calls run on a daemon thread by default so
a slow/down server never blocks the caller (`blocking=True` is used at startup,
right before `sys.exit`). **Best-effort: every error is caught, logged at
WARNING, and never raised.** `CocBot` builds its messages in `_notify(...)`,
attaching the downscaled JPEG from `_capture_screenshot()`; if a channel is not
configured it skips the capture entirely.

### `settings.py`

```python
SETTINGS_PATH: str
load_settings() -> dict
save_settings(data) -> bool
```

### `logger.py`

```python
setup_logging(level=logging.INFO)   # file (logs/bot.log) + console
```

Level routing: console handler shows `level` (default INFO) and up; the file
handler keeps DEBUG and up. Sweep taps log via `logger.debug` (file-only audit)
while fixed buttons and per-row sweep summaries use `bot._log` (GUI + file).
Scan-grace waits (`waited N.Ns (target N.Ns) for <step>`) are also DEBUG-only.
Button taps log `tap <name> at (x, y) [fx, fy] wait N.Ns`, where the wait is the
value from `settings["waits"]` (or the code default).

### `gui.py` — `BotGUI`

```python
def __init__(self, root: tk.Tk, bot, msg_queue: queue.Queue)
# Builds the control panel; _poll_queue() drains msg_queue on an after() timer.
```

### `calibrate.py`

```python
BUTTONS: list[tuple[str, str]]           # (control name, description)
def main()
class Calibrator:
    def __init__(self, root, adb, settings)
    def select(self, name)   # jump to a button (single-button edit mode)
    def on_canvas_click(self, event)
    def recapture(self)      # grab the screen again (keeps selection/undo)
    def undo(self); def clear_selected(self); def clear_all(self); def save(self)
```

Saves `settings["controls"] = {name: {"x", "y"}}` normalized to 5 decimals; hero rows also get `"tpl"` (picture saved under `templates/`) and `"h"` (screen height).

### `main.py`

```python
def main()
```

Startup order that matters: logging → model-path resolve → `adb.connect()`
→ ADB error gate (`sys.exit(1)` with a dialog if it fails) → build
`WindowManager(adb)` + `AutomationController(adb)` → settings/controls/waits →
`CocBot` → `BotGUI` → F12 hotkey → `mainloop()`. There is no window picking
and no pre-`tk.Tk()` enumeration stage.

## Extending the bot

- **New strategy**: add a method next to `_raid` / `_deploy_army` and call it
  from `_farm_loop`.
- **New calibrated control**: add one line to `config.CONTROLS` (the calibration
  UI and the bot's required-controls check both read it); call
  `_press_button(name)` or `_button_coords(name)`.
- **Input timing**: tap timing and button waits are fixed on purpose and are
  not an extension point — see [DO_NOT_TOUCH.md](DO_NOT_TOUCH.md).
- **Different emulator**: point `adb_host`/`adb_port` at its ADB server (works
  with any emulator exposing an ADB port — no desktop window involved).
- **New game screen to read**: add a `_scan_*` helper around
  `window.capture_window()` + `vision.detect_with_details()`.

## Testing

Unit tests (pytest) cover the pure logic: `attack_logic`, `stats`, loot
parsing and `_iou`. They need only `numpy`, `opencv-python-headless`, `pytest`;
GitHub Actions (`.github/workflows/ci.yml`) runs `ruff check .` and `pytest`
on every push.

```bash
pip install pytest ruff
ruff check .
pytest -q
```

Manual checks that need the emulator:

```bash
python -m py_compile *.py                       # syntax check all modules
python calibrate.py                             # UI + round-trip to settings.json

# ADB smoke (read-only):
python -c "from adb import EmulatorAdb; a=EmulatorAdb(); print(a.connect(), a.resolution(), a.screencap().shape)"

```

Run `main.py` and watch `logs/bot.log` for a full manual test.