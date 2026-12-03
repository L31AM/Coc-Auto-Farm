from dataclasses import dataclass


@dataclass
class AppConfig:
    model_path: str = "models/best.pt"
    conf: float = 0.5
    # None = auto-detect (use CUDA when available). Set True/False to force.
    gpu: bool | None = None
    max_retries: int = 4

    # ADB background mode (the only mode). Coordinates from the vision layer
    # are guest pixels; no window focus/visibility is required.
    adb_host: str = "127.0.0.1"
    adb_port: int = 5555
    adb_path: str = ""  # empty = auto-detect (PATH / platform-tools / BlueStacks / LDPlayer)

    # Calibrated control names (see CONTROLS below)
    ATTACK_BTN_HOME: str = "attack_btn_home"
    FIND_BTN: str = "find_btn"
    ATTACK_BTN: str = "attack_btn"
    TROOP: str = "troop"
    SURR_BTN: str = "surr"
    SURR_CONF: str = "surr_conf"
    RETURN_HOME: str = "return_home"
    RETRY_BTN_1: str = "retry_btn_1"
    RETRY_BTN_2: str = "retry_btn_2"
    RETRY_BTN_3: str = "retry_btn_3"
    POPUP_BTN: str = "popup_btn"
    POPUP_SPAM: str = "popup_spam"

    # YOLO class labels: resource text on the search screen
    GOLD: str = "gold"
    ELIXIR: str = "elixir"
    D_ELIXIR: str = "d_elixir"

    # YOLO class labels: post-battle loot
    POST_GOLD: str = "post_gold"
    POST_ELIXIR: str = "post_elixir"
    POST_D_ELIXIR: str = "post_d_elixir"


# Deploy area: the four corners of the base's diamond-shaped edge.
DEPLOY_CORNERS = ["deploy_top", "deploy_right", "deploy_bottom", "deploy_left"]

# Overall-damage readout: two corners of the box around the "NN%" number.
DAMAGE_BOX = ["damage_tl", "damage_br"]

# Optional hero icons. Calibration stores a small picture of each icon; in
# battle the troop bar is searched for it, so a hero that is upgrading (and
# therefore missing from the bar) is simply skipped.
HEROES = ["hero_1", "hero_2", "hero_3", "hero_4"]

# Every calibrated control, in the order calibrate.py asks for them:
# (name, description, required). This is the one list both calibrate.py and
# the bot use, so a new control only has to be added here.
CONTROLS = [
    ("attack_btn_home", "Attack button  (village, bottom right)", True),
    ("find_btn", "Find Match  (green button)", True),
    ("attack_btn", "Attack  (confirm the battle)", True),
    ("troop", "Army troop slot  (bottom bar, the single troop)", True),
    ("deploy_top", "Deploy edge: TOP corner of the base diamond", True),
    ("deploy_right", "Deploy edge: RIGHT corner of the base diamond", True),
    ("deploy_bottom", "Deploy edge: BOTTOM corner (above the troop bar)", True),
    ("deploy_left", "Deploy edge: LEFT corner of the base diamond", True),
    ("damage_tl", "Damage %: TOP-LEFT of the overall-damage number", True),
    ("damage_br", "Damage %: BOTTOM-RIGHT of the overall-damage number", True),
    ("hero_1", "Hero 1 icon  (optional; IN BATTLE, before deploying, centre of the icon)", False),
    ("hero_2", "Hero 2 icon  (optional)", False),
    ("hero_3", "Hero 3 icon  (optional)", False),
    ("hero_4", "Hero 4 icon  (optional)", False),
    ("surr", "Surrender / End Battle button  (in battle, bottom-left)", True),
    ("surr_conf", "Surrender confirm  (on the quit dialog)", True),
    ("return_home", "Return Home  (post-battle button)", True),
    ("retry_btn_1", "Retry spot 1  (tap 1 of 3 when a scan fails)", True),
    ("retry_btn_2", "Retry spot 2  (tap 2 of 3 when a scan fails)", True),
    ("retry_btn_3", "Retry spot 3  (tap 3 of 3 when a scan fails)", True),
    ("popup_btn", "Popup button  (optional; e.g. the daily chest's Open / Claim)", False),
    ("popup_spam", "Popup spam spot  (optional; empty spot tapped several times to click through rewards)", False),
]

REQUIRED_CONTROLS = [name for name, _, required in CONTROLS if required]
