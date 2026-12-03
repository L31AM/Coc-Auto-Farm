# Usage

## Setup checklist

1. **LDPlayer** running, logged into Clash of Clans, on your main village.
2. **ADB local connection enabled**: LDPlayer → Settings → Others →
   *ADB local connection* = on. (Verification: `adb connect 127.0.0.1:5555`)
3. **Python 3.10+** virtual env created and `requirements.txt` installed.
4. **Model present** at `models/best.pt` (or change `config.model_path`).
5. **Buttons calibrated** (below).

## Calibrate buttons (`calibrate.py`)

This is the only per-install / per-game-update setup:

```
python calibrate.py
```

1. The tool connects via ADB and shows a screenshot of your current screen.
2. Navigate the game to each button's screen as you go, and press **Recapture**
   to grab a fresh screenshot of whatever is on the emulator now — the current
   row/selection is kept, so you don't restart the tool between screens (the
   status line shows `Recaptured HH:MM:SS`).
3. Click the button described at the top, in order:
   - **Attack button** (village screen, bottom-right cluster)
   - **Find Match** (green button)
   - **Attack** (confirm match)
   - **Army troop slot** (bottom troop bar — your single troop type)
   - **Deploy edge: top / right / bottom / left corner** — the four corners of
     the diamond the troops are spread along. Click just outside the base's
     outer buildings; put the **bottom** corner above the troop bar.
   - **Damage %: top-left / bottom-right** — two corners of a box around the
     *overall damage* number in battle (bottom-right of the screen).
   - **Hero 1–4 icons** (optional) — **in a battle, before deploying
     anything**, click the centre of each hero icon in the troop bar while
     every hero is available. (Calibrating on another screen, such as the army
     screen, gives a picture that never matches in battle.) A small picture of each icon is
     saved to `templates/`; in battle the bot searches the bar for it, so a
     hero that is upgrading is simply skipped. Leave unused rows unset.
   - **Surrender / End Battle button** (in battle, bottom-left)
   - **Surrender confirm** (on the quit dialog)
   - **Return Home** (post-battle screen)
   - **Retry spot 1/2/3** (the three taps made when a resource scan fails)
   - **Popup button** (optional) — e.g. the daily chest's *Open* / *Claim* button
   - **Popup spam spot** (optional) — an empty spot that is tapped several
     times (`recovery.popup_clicks`, default 8) to click through rewards and
     "tap to continue" screens
4. `Undo` / `Clear selected` / `Clear all` are available if you mis-click.
5. Press **Save** — this writes `controls` to `settings.json`.

Recalibrate after a game update that moves button positions; there is no model
retraining involved.

To re-fix just **one** button later (e.g. a single spot moved): click its row
in the progress list on the left, navigate the game to that button's screen and
press **Recapture**, click its new spot on the screenshot, then press **Save** —
the other buttons keep their saved positions. `Undo` reverses the last click,
and `Clear selected` unsets only the currently selected button.

> Note: if you calibrated with an older version of this project, your
> `settings.json` is missing the newer controls (`troop`, the four
> `deploy_*` corners and the two `damage_*` corners). The bot refuses to farm
> ("Run calibrate.py first") until you calibrate those.

> Tip: calibrate while on the exact screens the bot will click, i.e. have the
> main village up (for Attack + Find Match), then the attack screen (Attack),
> then in a battle (Surrender), then the victory screen (Return Home). Press
> **Recapture** between screens so each click lands on the right screenshot —
> the bot uses the same relative spots every time, so a single calibration on
> your normal screen is usually enough for the Attack/Find/Attack buttons, but
> being on the actual screen for each click makes it unambiguous.

## Run the farm

Easiest: double-click **`run.bat`**. On first run it offers to create the
`.venv` and install the dependencies (a few GB, several minutes), then verifies
they import, warns if `models\best.pt` is missing, and starts `main.py`. Later
runs just verify the environment and launch.

Manual:

```
.venv\Scripts\Activate.ps1
python main.py
```

On startup, `main.py` connects via ADB to the configured port (default
`127.0.0.1:5555`, first LDPlayer instance) and shows an error dialog if the
connection fails. There is no window picking.

## GUI

| Control | Description |
|---------|-------------|
| Troops to deploy | Troop taps per raid (default 22). Raise it at a higher Town Hall |
| Goals (Gold / Elixir / Dark Elixir) | Total farmed before the bot stops and alerts you |
| Max run (min) | Session length, 1–120 minutes (default 90). The bot stops on its own when it is up |
| Session stats | Run time, raids (ok / failed), average damage, loot totals and loot per hour |
| **Start** | Begin farming (blocked with an alert if buttons are uncalibrated) |
| **Stop** | Graceful stop against the current phase |
| Log viewer | Live messages from the worker |
| **F12** | Emergency stop (global hotkey) |

The window stays visible while farming — the **Stop Farm (F12)** button remains
clickable for the whole run, so you always have an on-screen way to stop. You can
also minimize it yourself; input and capture use ADB, not the desktop, so the
bot keeps running either way. The status line shows
`running - press F12 or Stop Farm` while active.

## What the bot does

- Opens the attack flow (Attack button → Find Match → Attack).
- Loads its YOLO/OCR models up front when you press **Start** (the status shows
  `loading` first, so the first raid is not slowed down).
- Waits until the base has loaded (its loot row is readable), then **always
  attacks** — there are no thresholds and no *Next*.
- At the start of the battle, before anything is deployed, finds each
  calibrated **hero** icon in the troop bar (a hero that is upgrading is
  missing and skipped; the match score is logged).
- Taps the troop slot, then taps the middle of the base once: that spot is
  always forbidden, so no troop is used, but the game shows the **red
  no-deploy zone**. The bot compares the screen before and after to find it.
- Drops **Troops to deploy** troops (default 22) at random spots around all
  four sides: each spot starts on the calibrated diamond and is moved along
  the line from the base centre to **just outside the red edge** (pushed out
  if it was inside the red zone, pulled in if it was far away). If the red
  zone could not be seen, the calibrated diamond is used as is. Then drops each found hero on the edge and, `attack.ability_delay`
  seconds later, taps each hero again to fire its **ability and equipment**.
- Watches the **overall damage** (OCR, about once a second) and leaves the
  battle as soon as it reaches `attack.exit_percent` (default **50%**).
  Fail-safes end the battle anyway (recorded as *failed*) when:
  damage has not gone up for `stall_seconds` (15), the battle has lasted
  `time_limit` seconds (120), the damage could not be read
  `ocr_fail_limit` times in a row (10), or the game ended the battle itself.
- If a scan can't read the gold/elixir labels (usually a popup such as a daily
  chest, or a screen still loading), it first **clicks through popups** (the
  popup button, then the popup spam spot several times), then backs out and
  restarts the raid loop instead of ending the session. The first
  consecutive *resource*-scan failure taps `surr` (the values are often hidden
  behind a dialog/battle); after that it taps the calibrated retry spots
  (`retry_btn_1`, `retry_btn_2`, `retry_btn_3`). Each failure also pushes a
  notification with a screenshot of the failing screen. It only stops after
  `recovery.scan_restart_limit` failures **in a row** (default 3), resetting the
  count on any successful scan.
- Reads the post-battle loot into the running totals, then returns home. If
  `recovery.scan_restart_limit` raids in a row all collect 0 loot (usually a
  missed surrender), it notifies and stops so a desync can't run silently.
- Every finished raid is added to the **Session stats** panel and appended to
  `logs/raids.csv` (time, result, damage, loot, seconds).
- Stops when goals are met, the **Max run** time is up, F12 is pressed, or an
  error is reported.

## Tuning timings

Every wait is configurable in `settings.json` under `waits` (seconds) — you only
list the ones you want to change; the rest keep their defaults. Useful when your
emulator is slow and a step fires before the screen is ready:

```json
{ "waits": { "surr_conf": 1.0, "return_home": 1.5, "scan_treasures_first": 5.0 } }
```

The attack is tuned under `attack` (not `waits`); list only what you change:

```json
{ "attack": { "taps": 22, "waves": 1, "exit_percent": 50, "ability_delay": 8 } }
```

See `docs/CONFIGURATION.md` for every `attack` key.

The post-battle loot read is **data-driven**: instead of a fixed pause it
re-reads the screen every `scan_post_interval` (default 0.3s) and keeps the
highest value seen per resource, ignoring boxes the model tags twice for the same
row. It stops as soon as Gold, Elixir **and** Dark are all non-zero — or earlier
once the summary's **Return Home** button is on screen and at least one value is
real (a resource genuinely at 0 shouldn't force the full wait). An early,
still-animating frame can read 0, so keep the interval short; it gives up after
`scan_post_timeout` (12.0)s, keeping whatever it could read (a raid that read
nothing at all counts as 0 with a warning).

Each raid logs what it counted and the running total, e.g.
`loot this raid: Gold +128400 | Elixir +92000 | Dark +320 (totals Gold 1284000 | ...)`.
The raw OCR text behind each number is written to `logs/bot.log` at DEBUG level,
so if a total ever looks wrong you can compare the logged values against the
in-game loot screen.

During a battle the log shows each new damage reading (`damage 37%`) and the
result (`battle over: success at 52% damage`). At the end of a session the
summary line gives raids, ok/failed, average damage and loot.

Each tap line in the log shows the wait that followed it, e.g.
`tap surr_conf at (987, 603) [0.617, 0.670] wait 1.0s`. The full per-step
timings (and the scan graces) are written to `logs/bot.log` at DEBUG level.
See `docs/CONFIGURATION.md` for the full key list and defaults.

## Getting notified (optional)

The bot can push a phone notification through [ntfy.sh](https://ntfy.sh) so you
know if something fails while you are away. It is **off by default**.

1. Install the **ntfy** app (iOS/Android) and subscribe to a topic name you
   invent, e.g. `coc-farm-8f3a91d2`. Pick something long and random — anyone who
   knows the name can read the topic on the public server.
2. In `settings.json`, enable it with the **same** topic:

   ```json
   "notifications": { "enabled": true, "ntfy_topic": "coc-farm-8f3a91d2" }
   ```

3. Start the bot. You will get a push when:
   - the farm loop hits an **error** (the emulator screen is attached),
   - a session **completes** its goals or its **Max run** time (session summary attached),
   - the bot **refuses to start** because buttons are not calibrated.

Errors and completion attach a screenshot saved to `logs/error_<timestamp>.jpg`
(downscaled and JPEG-compressed to fit ntfy.sh's 2 MB attachment limit; if an
upload still fails, the alert is sent as text). An ADB connection failure at
startup is text-only (there is no capture to attach). Notifications are
best-effort: a network problem never stops the farm loop, and failures are only
written to `logs/bot.log`. See `docs/CONFIGURATION.md` for the full key list.

## Useful commands

```bash
python calibrate.py         # (re)calibrate the buttons
python pinpoint.py 986 603          # crosshair over guest-pixel (986, 603)
python pinpoint.py --button surr_conf   # crosshair over a calibrated button's spot
python main.py              # run the GUI bot
adb connect 127.0.0.1:5555  # verify the first LDPlayer instance is reachable
adb -s 127.0.0.1:5555 shell wm size   # print guest resolution
```