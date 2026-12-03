# Configuration

There are two configuration layers:

- **`config.py`** — code-level `AppConfig` dataclass (model, ADB, class labels).
- **`settings.json`** — user data written at runtime (the calibrated button map).

## `AppConfig` (`config.py`)

| Field | Type | Default | Meaning |
|-------|------|---------|---------|
| `model_path` | `str` | `"models/best.pt"` | Path to the YOLO model used for layout / treasures / loot |
| `conf` | `float` | `0.5` | YOLO confidence threshold |
| `gpu` | `bool | None` | `None` | `None` = auto (CUDA when available); force `True`/`False` |
| `max_retries` | `int` | `4` | Attempts per vision scan before giving up |
| `adb_host` | `str` | `"127.0.0.1"` | Host the emulator ADB server listens on |
| `adb_port` | `int` | `5555` | First LDPlayer instance. Instance #2 = 5557, #3 = 5559, ... |
| `adb_path` | `str` | `""` | Explicit adb.exe. Empty = auto-detect (PATH → platform-tools → LDPlayer folder) |

### Class labels

YOLO class-name strings consumed by `bot.py` / `vision.py`. Change these only
if your model was trained with different names:

- Top-bar resources: `gold`, `elixir`, `d_elixir`
- Post-battle labels: `post_gold`, `post_elixir`, `post_d_elixir`, and
  `return_home` (used to tell that a battle has ended)

The calibrated controls are listed once, in `config.CONTROLS`
(name, description, required); `calibrate.py` and the bot both read it.

## `settings.json`

Created next to the app. Example:

```json
{
  "controls": {
    "attack_btn_home": { "x": 0.50, "y": 0.85 },
    "find_btn":       { "x": 0.50, "y": 0.75 },
    "attack_btn":     { "x": 0.50, "y": 0.62 },
    "troop":          { "x": 0.10, "y": 0.92 },
    "deploy_top":     { "x": 0.50, "y": 0.08 },
    "deploy_right":   { "x": 0.90, "y": 0.45 },
    "deploy_bottom":  { "x": 0.50, "y": 0.80 },
    "deploy_left":    { "x": 0.10, "y": 0.45 },
    "damage_tl":      { "x": 0.88, "y": 0.70 },
    "damage_br":      { "x": 0.97, "y": 0.75 },
    "hero_1":         { "x": 0.30, "y": 0.92, "tpl": "templates/hero_1.png", "h": 1080 },
    "surr":           { "x": 0.50, "y": 0.80 },
    "surr_conf":      { "x": 0.50, "y": 0.70 },
    "return_home":    { "x": 0.50, "y": 0.90 }
  },
  "waits": {
    "surr_conf": 2.5
  }
}
```

| Key | Purpose |
|-----|---------|
| `controls` | Normalized `(x, y)` fractions for every control in `config.CONTROLS`; written by `calibrate.py`. Missing required entries block farming. Hero entries also hold `tpl` (the icon picture) and `h` (screen height when it was taken) |
| `attack` | Optional attack tuning (below) |
| `waits` | Optional per-step pause/grace times in seconds. Only the keys you list are overridden; everything else uses the code defaults below |

`waits` keys (defaults in parentheses). **Button waits** are the pause after a
tap: `attack_btn_home` (0.5), `find_btn` (0.5), `attack_btn`
(0.5), `surr` (1.0), `surr_conf` (1.0), `return_home` (0.5), `retry_btn_1`
(0.5), `retry_btn_2` (0.5), `retry_btn_3` (0.5).
**Scan graces** are the settle time before a scan tries again:
`scan_treasures_first` (4.0, gives the base time to load after Find/Next),
`scan_treasures_retry` (0.5).
**Post-battle loot** is data-driven instead of fixed: the bot re-reads the
screen every `scan_post_interval` (default 0.3s), keeps the highest value seen
per resource (dropping boxes the model tags twice for one row), and stops once
Gold, Elixir and Dark are all non-zero — or earlier when the summary's Return
Home button is visible and a value is readable. It gives up after
`scan_post_timeout` (12.0)s, keeping whatever it read (a totally empty read is
counted as 0 with a warning).

For example, to let the post-battle loot screen take longer before giving up:

```json
{ "waits": { "scan_post_timeout": 20 } }
```

### `attack`

Only list the keys you want to change.

| Key | Default | Purpose |
| --- | --- | --- |
| `taps` | `22` | Troops to deploy per raid (one tap = one troop). The GUI's *Troops to deploy* field overrides it |
| `waves` | `1` | The taps are split into this many waves |
| `wave_gap` | `1.0` | Seconds between waves |
| `find_red_edge` | `true` | At battle start, tap the base centre once (a no-deploy spot, so no troop is used) to make the game show the red no-deploy zone, then move every deploy spot to just outside its edge. `false` = use the calibrated diamond as is |
| `red_edge_margin` | `0.02` | How far outside the red edge to deploy, as a fraction of the screen height |
| `ability_delay` | `8.0` | Seconds after the heroes land before their ability / equipment is fired |
| `hero_match` | `0.7` | 0–1: how closely a troop-bar icon must match its saved picture. Lower it if a hero that is available is reported as skipped |
| `exit_percent` | `50` | Leave the battle as soon as overall damage reaches this |
| `stall_seconds` | `15.0` | Fail-safe: leave if damage has not gone up for this long |
| `time_limit` | `120.0` | Fail-safe: leave after this many seconds of watching |
| `ocr_fail_limit` | `10` | Fail-safe: leave after this many unreadable damage readings in a row |
| `watch_interval` | `1.0` | Seconds between damage readings |

If more taps are sent than there are troops, the game moves the selection to
the next slot, so a hero may be placed early by a deploy tap; keep `taps` close
to your army size.

### `notifications`

Optional, **off by default**, and the only remote channel for now is
[ntfy.sh](https://ntfy.sh). When configured, the bot pushes a message when the
farm loop hits an error, when a session reaches its goals, and when it refuses
to start (missing buttons). Error and completion pushes include a screenshot
saved under `logs/error_<timestamp>.jpg` (downscaled and JPEG-encoded to fit
ntfy.sh's 2 MB attachment limit).

```json
"notifications": {
  "enabled": true,
  "ntfy_topic": "coc-farm-8f3a91d2",
  "ntfy_server": "https://ntfy.sh",
  "ntfy_token": "",
  "attachment_max_bytes": 1800000
}
```

| Key | Default | Purpose |
| --- | --- | --- |
| `enabled` | `false` | Master switch. Nothing is sent unless this is `true` **and** a topic is set. |
| `ntfy_topic` | `""` | Topic name you subscribe to in the ntfy app. Use a long, random, hard-to-guess value. |
| `ntfy_server` | `https://ntfy.sh` | ntfy server base URL (change for a self-hosted server). |
| `ntfy_token` | `""` | Optional access token for a protected topic. |
| `attachment_max_bytes` | `1800000` | Skip the image and send text only if a capture exceeds this. Kept under ntfy.sh's 2 MB per-attachment limit. |

> **Privacy:** on the public ntfy.sh server anyone who knows the topic name can
> read your notifications. Treat `ntfy_topic` like a password. See
> `docs/USAGE.md` for setup steps.
>
> Screenshots are best-effort: they are downscaled/JPEG-compressed before upload,
> and if an upload still fails the alert is sent as text so you always hear about
> the error.

### `recovery`

Controls how the bot recovers when a scan cannot find the gold/elixir labels it
needs (usually a screen that was still loading). Instead of ending the session,
it backs out and starts the raid loop over. On the **first** consecutive
*resource*-scan failure it taps `surr` (the values are often hidden behind a
dialog or a lingering battle); after that it taps
the calibrated retry spots (`retry_btn_1`, `retry_btn_2`, then `retry_btn_3`, one
tap each — set them in `calibrate.py`).

```json
"recovery": {
  "scan_restart_limit": 3
}
```

| Key | Default | Purpose |
| --- | --- | --- |
| `popup_clicks` | `8` | How many times the `popup_spam` spot is tapped when clearing a popup (daily chest, reward screen) |
| `scan_restart_limit` | `3` | How many scans may fail **in a row** before the bot gives up (the first failure is the `surr` tap, the rest use the retry spots). The count resets to 0 as soon as any scan succeeds, so intermittent misses keep the session alive. |

The same limit also drives the **0-loot watchdog**: if that many raids in a row
collect 0 Gold, 0 Elixir and 0 Dark (usually a missed surrender leading to an
unreadable post-battle screen), the bot notifies and stops rather than running
desynced.

When the limit is reached the bot sends an error notification (if `notifications`
is configured) and stops.

`settings.json` is managed by `settings.load_settings()` /
`settings.save_settings()`. It is optional: without a `controls` section the
bot refuses to farm until you run `calibrate.py`.

## ADB connection notes

- LDPlayer's "ADB local connection" setting (Settings → Others) does **not**
  show a port; the port is implicit — the **first instance always uses 5555**,
  each extra instance owns the next odd port (5557, 5559…).
- `EmulatorAdb.connect()` tries the configured port, then auto-scans odd ports
  5555–5599. `adb_port` exists for cases where auto-scan can't apply.
- The host adb binary is separate from the emulator's guest ADB. The bot
  auto-detects it: `PATH` → `$ANDROID_HOME\platform-tools` → LDPlayer's install
  folder (`C:\LDPlayer\LDPlayer9\adb.exe`). Override with `adb_path`.
- Multi-instance setups: run one bot per instance by setting `adb_port`
  (and the right instance) for each.