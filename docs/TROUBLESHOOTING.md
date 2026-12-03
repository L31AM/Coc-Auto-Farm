# Troubleshooting

## "Could not connect to the emulator via ADB"

Check, in order:

1. LDPlayer is running. (ADB port only listens while an instance is up.)
2. **Settings → Others → ADB local connection** is enabled.
3. The host adb binary is findable. Auto-detection covers:
   - `adb` on `PATH` / `platform-tools`,
   - `$ANDROID_HOME\platform-tools\adb.exe`,
   - `C:\LDPlayer\LDPlayer9\adb.exe` (install folder).
   Fix: run `adb connect 127.0.0.1:5555` to see which one fails, or set
   `config.adb_path` explicitly.
4. Your instance really is `5555`. Only the first instance uses 5555; others
   use 5557, 5559… Set `config.adb_port` if you're not on the first instance.
5. `adb devices` shows the serial as **`device`** (not `offline`). If `offline`,
   restart the adb server: `adb kill-server` then connect again.

## "Run calibrate.py first" when pressing Start

`settings.json` has no `controls` entry for one of the required controls. Fix:

```
python calibrate.py
```

Set every required control (heroes are optional), Save, relaunch `main.py`.

## "Could not find [class] after X attempts"

A single scan gave up: YOLO saw no storehouses or gold text within
`max_retries` captures. This is no longer fatal — the bot backs out and restarts
the raid loop from the beginning. On the **first** consecutive *resource*-scan
failure it taps `surr` (the values are often hidden behind a dialog/battle);
after that, and for base-layout failures, it taps the calibrated retry spots
(`retry_btn_1`, `retry_btn_2`, `retry_btn_3`; no attack has started). Each
failure also pushes a notification with a screenshot of the failing screen
(saved under `logs/error_*.jpg`) — the easiest way to see what the bot actually
saw. If this
happens `recovery.scan_restart_limit` times **in a row** (default 3) the bot
stops (the last notification says "stopping"). To make it more tolerant:

- Raise `recovery.scan_restart_limit` in `settings.json`.
- Slow the scans down with `waits.scan_treasures_first`.
- Lower `config.conf` (e.g. 0.4) if boxes exist but are being thresholded out.
- Check `logs/bot.log` for what phase it was in.
- Confirm the model `models/best.pt` includes that class name (see labels in
  `config.py`).

## "No loot read for N raids in a row" (bot stopped)

The bot finished `recovery.scan_restart_limit` raids **in a row** without reading
any post-battle Gold/Elixir/Dark. That almost always means the surrender didn't
take effect (the screen never reached the loot summary), so the raid counted 0
and the bot may be desynced. Check:

- The `surr` / `surr_conf` calibration — re-run `calibrate.py` and use
  **Recapture** while actually in a battle so you click the real buttons.
- `waits.surr` / `waits.surr_conf` — if your quit dialog is slow, raise them.
- A raid where **no troops were actually deployed** also has no loot summary
  (surrendering without attacking goes straight home). If the log shows
  `providers at scan: 0` / `wave 1: sweeping 0 row(s)` the layout scan found no
  storehouse rows to sweep, so the base was never attacked.
- `logs/bot.log`: each raid logs `loot this raid: Gold +… | Elixir +… | Dark +…`,
  and unreadable post-battle reads log `post-battle loot not readable`.

The watchdog exists so this can't run silently all night; raise
`recovery.scan_restart_limit` if you'd rather tolerate more empty raids.

## "Failed to load YOLO model"

- Does `models/best.pt` exist? (Default `config.model_path` is
  `models/best.pt`, relative to the script.)
- Is it a valid Ultralytics `.pt`? First time, Ultralytics downloads any
  boilerplate — an offline/airgapped machine will fail.

## Buttons work but nothing happens in the game

Background ADB taps are injected into the guest, not the desktop, so the
taps are fine even when the window is hidden. If the game state is wrong:

1. Redo calibration with the correct screens visible (see
   [Usage](USAGE.md#calibrate-buttons-calibratepy)).
2. Confirm the guest resolution the bot uses matches what you calibrated on —
   `adb -s 127.0.0.1:5555 shell wm size`. Normalized coords adapt automatically,
   but a *changed* resolution between calibration and farming is fine (that's
   the point); a *calibration done on the wrong screen* is not.

## No stored window / picker is gone

There is no window picker anymore — the emulator is identified purely by its
ADB port (`config.adb_port`, default `127.0.0.1:5555`). If the bot connects to
a port that isn't your emulator (e.g. a leftover from another instance),
`adb devices` will show it; fix by setting `config.adb_port` to that instance's
port (5555, 5557, 5559…).

## High memory usage

YOLO + EasyOCR are heavy. Close other apps, and set `config.gpu = True` if you
have an NVIDIA GPU (or leave `None` to auto-detect CUDA).

## F12 hotkey not registered

If the hotkey fails (permission or locked keyboard on the host), the warning is
logged. The GUI stays visible while farming, so the **Stop Farm** button is
always available as a fallback. To restore F12, try running the terminal as
Administrator so the `keyboard` library can register global hotkeys.
## A hero that is available is reported as "skipped"

The log says `hero_N: not found in the troop bar (match 0.52 < 0.70) ... skipped`
although the hero is ready. The saved icon picture does not match what is in
the bar. Common causes:

- It was calibrated on another screen (army / training screen). Calibrate it
  **in a battle, before deploying anything**.
- It was clicked off-centre, or a new skin / game update changed the icon.
- The emulator resolution changed after calibrating.

Fix: run `calibrate.py`, click the hero's row, start a battle, press
Recapture, click the centre of the icon, Save. The bar the bot saw is saved to
`logs/hero_miss_<name>.png` — compare it with `templates/<name>.png`. If the
match score in the log is close (e.g. 0.6), lower `attack.hero_match` to `0.6`.

## The battle always ends as "ocr_fail" or "stalled" at 0%

The damage box is in the wrong place, so the number can't be read. Use
`python pinpoint.py --button damage_tl` (and `damage_br`) to see where the box
corners are, then recalibrate them tightly around the overall-damage number.

## Troops land in the wrong place / "red zone not seen"

Each raid saves `logs/red_zone.png`: the battle screen with the red no-deploy
zone the bot found painted solid red. Troops are dropped just outside that
shape.

- **The log says `red zone not seen; using the calibrated edge`**: the red tint
  was not caught. Make sure the four `deploy_*` corners surround the base, so
  their middle (the spot tapped to show the zone) is on a building.
- **The painted shape is wrong** (too small, or a different area): set
  `"find_red_edge": false` under `attack` to go back to the calibrated diamond,
  and send the `red_zone.png` so the detection can be tuned.
- **Troops land too far from / too close to the red line**: change
  `attack.red_edge_margin` (default `0.02`).
