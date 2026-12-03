# ⚠️ Do not touch: input timing

**English** · [繁體中文](#繁體中文)

The bot's taps and waits are **fixed and predictable on purpose**. Do not add
random delays, jitter, "human-like" pauses, or anything else meant to make the
input look like a person. That kind of change only exists to hide automation
from Supercell's bot detection. It breaks the Clash of Clans Terms of Service
and can get the account permanently banned, and it is not supported by this
project.

Randomness that **is** in the code is gameplay only: `edge_points()` picks
*where* troops and heroes land, so the army is spread around the base. It never
changes *when* anything happens.

Every spot is marked in the code with a comment block that starts with:

```
# ⚠️ INPUT TIMING — DO NOT MODIFY  (docs/DO_NOT_TOUCH.md, #N)
```

Find them all with:

```
git grep -n "DO_NOT_TOUCH.md, #"
```

| # | File | Where | What it controls |
|---|------|-------|------------------|
| 1 | `adb.py` | `EmulatorAdb.tap()` | The single ADB tap every input goes through |
| 2 | `automation.py` | `AutomationController.click()` | The tap wrapper the bot calls |
| 3 | `bot.py` | `DEFAULT_WAITS` | Fixed pause after each button press |
| 4 | `bot.py` | `DEFAULT_ATTACK` (`wave_gap`, `ability_delay`, `watch_interval`) | Fixed attack timings |
| 5 | `bot.py` | `CocBot.__init__` → `self._rng` | Random generator for deploy **spots** only |
| 6 | `bot.py` | `CocBot._sleep()` | Every wait in the bot |
| 7 | `bot.py` | `CocBot._press_button()` | Button tap + its fixed wait |
| 8 | `bot.py` | `CocBot._deploy_army()` | Troop deploy taps, back to back |
| 9 | `bot.py` | `CocBot._deploy_heroes()` | Hero deploy taps |
| 10 | `bot.py` | `CocBot._use_abilities()` | Hero ability taps |
| 11 | `attack_logic.py` | `edge_points()` | Deploy positions (never timing) |

The fixed **values** in #3 and #4 can be raised or lowered in `settings.json`
when the emulator is slow (for example a longer `surr_conf` wait). That is
fine. What is not fine is turning any of them into a random range.

---

## 繁體中文

這個機器人的點擊和等待時間**刻意保持固定、可預測**。請不要加入隨機延遲、抖動、
「模擬人類」的停頓，或任何讓輸入看起來像真人操作的修改。這類修改的唯一用途是
躲避 Supercell 的機器人偵測，違反部落衝突的服務條款，可能導致帳號被永久封鎖，
本專案也不支援。

程式中**確實存在**的隨機性只用於遊戲戰術：`edge_points()` 決定部隊和英雄
**下在哪裡**，讓兵分散在基地四周。它從不改變任何動作**發生的時間**。

程式碼中每個相關位置都有以這行開頭的註解區塊：

```
# ⚠️ INPUT TIMING — DO NOT MODIFY  (docs/DO_NOT_TOUCH.md, #N)
```

用這個指令找出全部位置：

```
git grep -n "DO_NOT_TOUCH.md, #"
```

位置清單請看上方表格（#1～#11）。

#3 和 #4 的**固定數值**可以在 `settings.json` 裡調大或調小，例如模擬器比較慢時
把 `surr_conf` 的等待加長，這沒問題。不可以的是把它們改成隨機範圍。
