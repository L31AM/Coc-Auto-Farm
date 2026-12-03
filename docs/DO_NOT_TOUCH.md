# ⚠️ Do not touch: input timing

**English** · [繁體中文](#繁體中文)

## The rule in one line

**WHERE troops land may be tuned. WHEN anything is tapped must never be randomized.**

| | What it means | Allowed? |
|---|---|---|
| **WHERE** (placement) | Troops and heroes land on random spots along the calibrated base edge, so the army is spread around the base. | ✅ Tune it only through the `deploy_*` corners (calibrate.py) and `attack.taps` / `attack.waves` (settings.json or the GUI's *Troops to deploy*). |
| **WHEN** (timing) | Taps run back to back; every wait is one fixed number. | ❌ Never add random delays, jitter, "human-like" pauses or random tap order delays — not in these functions, and not around any call to them. |

Randomized timing only serves to hide automation from Supercell's bot
detection. It breaks the Clash of Clans Terms of Service, can get the account
permanently banned, and is not supported by this project.

Changing a wait to a different **fixed** number in `settings.json` (for
example a longer `surr_conf` wait on a slow emulator) is fine. Turning any wait
into a random range is not.

## Where the code is

Every spot is marked in the code with a box that starts with:

```
# ┌── ⚠️ DO NOT MODIFY — docs/DO_NOT_TOUCH.md #N: ...
```

List them all with:

```
git grep -n "DO_NOT_TOUCH.md #"
```

| # | File | Where | What it controls | WHERE part (tunable) |
|---|------|-------|------------------|----------------------|
| 1 | `adb.py` | `EmulatorAdb.tap()` | The one ADB tap every input goes through | — |
| 2 | `automation.py` | `AutomationController.click()` | The tap wrapper the bot calls | — |
| 3 | `bot.py` | `DEFAULT_WAITS` | Fixed wait after each button press | — |
| 4 | `bot.py` | `DEFAULT_ATTACK` (`wave_gap`, `ability_delay`, `watch_interval`) | Fixed attack timings | — |
| 5 | `bot.py` | `CocBot.__init__` → `self._rng` | Random generator | Deploy **spots** only |
| 6 | `bot.py` | `CocBot._sleep()` | Every wait in the bot | — |
| 7 | `bot.py` | `CocBot._press_button()` | Button tap + its fixed wait | — |
| 8 | `bot.py` | `CocBot._deploy_army()` | Troop slot tap, then the troops, back to back | Spots on the edge, `taps`, `waves` |
| 9 | `bot.py` | `CocBot._deploy_heroes()` | Hero taps | Spot on the edge |
| 10 | `bot.py` | `CocBot._use_abilities()` | Hero ability taps | — |
| 11 | `attack_logic.py` | `edge_points()` | Returns positions only, never timing | The spots themselves |

---

## 繁體中文

### 一句話規則

**兵「下在哪裡」可以調整；任何點擊「什麼時候發生」絕對不可以隨機化。**

| | 意思 | 可以改嗎？ |
|---|---|---|
| **WHERE（位置）** | 部隊和英雄落在校準好的基地邊緣上的隨機位置，讓兵分散在基地四周。 | ✅ 只能透過 `deploy_*` 四個角（calibrate.py）和 `attack.taps`／`attack.waves`（settings.json 或 GUI 的「Troops to deploy」）調整。 |
| **WHEN（時間）** | 點擊一個接一個連續執行，每個等待都是一個固定數字。 | ❌ 絕對不要加入隨機延遲、抖動、「模擬人類」的停頓或隨機的點擊間隔——這些函式裡不行，呼叫這些函式的地方也不行。 |

隨機化時間的唯一用途是躲避 Supercell 的機器人偵測，違反部落衝突的服務條款，
可能導致帳號被永久封鎖，本專案也不支援。

在 `settings.json` 把等待改成另一個**固定**數字（例如模擬器較慢時把
`surr_conf` 的等待加長）沒問題；把任何等待改成隨機範圍則不行。

### 程式碼位置

每個位置都有以這行開頭的註解框：

```
# ┌── ⚠️ DO NOT MODIFY — docs/DO_NOT_TOUCH.md #N: ...
```

用這個指令列出全部：

```
git grep -n "DO_NOT_TOUCH.md #"
```

位置清單（#1～#11）請看上方英文表格，最後一欄是「可以調整的位置部分」。
