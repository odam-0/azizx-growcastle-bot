"""
Grow Castle auto-skill bot for the LDPlayer emulator (instance chosen in
config.json). Third-party external automation: drives the game purely via ADB
taps (mouse/touch injection), does not touch game files or memory.

The tap/pixel coordinates were calibrated at 1280x720. To support other
LDPlayer resolutions (e.g. 1600x900), setup_device() resolves the target
instance by name, figures out its actual ADB serial and screen resolution
at startup, and scales every coordinate proportionally - so switching
accounts is just changing "instance_name" in config.json (or passing
--instance "NAME" on the command line).

How it works:
- Before every round of hero taps, it checks a pixel inside the WAVE
  progress bar (only pure white while an actual battle is running).
  If that pixel isn't white, it means the match ended (or some other
  screen/popup is showing) - in that case it does NOT blindly keep
  tapping the hero positions (that's what was opening the "upgrade"
  panel for a hero after the match ended). Instead it taps a small
  set of known-safe "close" (X) buttons and the BATTLE button to get
  back into combat, and re-checks. It never uses the Android BACK
  button, because on some screens BACK opens an "ARE YOU SURE WANT TO
  EXIT?" prompt - if that ever appears (for any reason), the bot only
  ever taps CONTINUE, never EXIT, so it can never accidentally close
  the game itself.
- Grow Castle can also pop up random real-money offer dialogs (e.g.
  "GOLDEN HORN - $3.44") in the middle of an ongoing battle, without
  any action from the bot. These don't cover the WAVE bar, so the
  in-battle check alone won't notice them. To stay safe, every cycle
  the bot also taps a handful of known "X" close-button spots before
  tapping heroes - closing any such popup - and it NEVER taps a price
  / buy button, only X spots. This is a mitigation, not a guarantee:
  turn off one-tap purchases on the account as an extra safeguard.
- Only once it confirms it's really back in battle does it resume
  tapping the hero/troop skill points, in a loop, forever. Because
  it never stops retrying, it is naturally lag-tolerant: a tap on a
  hero that's still on cooldown does nothing (harmless), and the
  moment the cooldown ends the next pass through the loop hits it
  almost immediately - no fixed timers to get out of sync.
- A separate background watcher takes periodic screenshots and
  compares them. If the screen hasn't changed AT ALL for
  FREEZE_SECONDS (even though we think we're in battle), it prints a
  warning that the game/instance may be frozen or badly lagging.
- Two copies of this script can run side-by-side (e.g. one per
  LDPlayer account) without their taps colliding: see the "Multi-copy
  control lock" section below.
"""

import io
import logging
import logging.handlers
import msvcrt
import os
import re
import subprocess
import time
import hashlib
import sys
import threading

from PIL import Image

import error_reports
import pick_points
import settings
from session import Session

VERSION = "1.1.0"

log = logging.getLogger("growcastle")
log.setLevel(logging.DEBUG)
session = Session()  # started again in main()

# =============================================================================
# Core config
# =============================================================================
# User settings live in config.json next to this script (copy
# config.example.json to config.json and edit it). Command-line flags
# override the file, see settings.py. use_settings() fills these in.
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
ADB = None
LDCONSOLE = None
INSTANCE_NAME = "LDPlayer"   # LDPlayer instance name to drive
FEATURES = dict(settings.FEATURES)  # which parts of the bot are on
DEVICE = None                # resolved at startup by setup_device(), never hardcode this
PACKAGE = "com.raongames.growcastle"
ACTIVITY = "com.raongames.player.MainActivity"

# =============================================================================
# Calibrated coordinates
#
# All _BASE coordinates below were captured/verified at 1280x720. setup_device() detects the real target resolution
# and rescales every _BASE coordinate proportionally into the plain names
# actually used everywhere else in this file (TAP_POINTS, CLOSE_BUTTONS,
# etc.) - so the feature logic further down never needs to know which
# instance it's on. Everything setup_device() reads lives in this one
# section so it's defined before it's used, top to bottom.
# =============================================================================
CALIBRATED_WIDTH = 1280
CALIBRATED_HEIGHT = 720

# Hero / troop skill tap points (x, y), verified inside an actual battle
# wave, in the default cast order: the four "dark" line
# heroes and Zeus first, then Angel/Slinger/Alchemist, then both Town
# Archer tiles, then Pure Wizard, then everything else on the tower.
# Smith II is deliberately excluded here - he's cast conditionally by
# maybe_use_smith() only when HP is low, not on every cycle.
TAP_POINTS_BASE = [
    (452, 364),   # Dark L. Archer   (tower row4 col3)
    (372, 364),   # Dark Hunter      (tower row4 col2)
    (452, 280),   # Zeus             (tower row3 col3)
    (292, 272),   # Dark Nec.        (tower row3 col1)
    (372, 188),   # Angel            (tower row2 col2)
    (292, 180),   # Slinger          (tower row2 col1)
    (452, 72),    # Alchemist        (tower row1 col3)
    (136, 406),   # Town Archer      (left block, top)
    (136, 524),   # Town Archer      (left block, bottom)
    (372, 276),   # Pure Wizard      (tower row3 col2)
    (292, 72),    # Orc Band         (tower row1 col1) - "everything else"
    (372, 72),    # Military Band(M) (tower row1 col2) - "everything else"
]
# Your castle layout is probably different: put your own list in
# config.json as "tap_points": [[x, y], ...] (1280x720 coordinates).

BATTLE_BUTTON_BASE = (1200, 630)     # "BATTLE" button on the Town screen
WAVE_BAR_PIXEL_BASE = (700, 55)      # inside the WAVE progress bar (white only in battle)
WHITE_THRESHOLD = 248

# "ARE YOU SURE WANT TO EXIT?" confirmation - the EXIT button has a very
# distinct golden-yellow color at this spot. We NEVER tap EXIT - we only
# ever tap CONTINUE, to make sure we can never accidentally close the game.
EXIT_BTN_PIXEL_BASE = (800, 388)
EXIT_BTN_COLOR = (242, 190, 35)
CONTINUE_BTN_BASE = (560, 388)

# Known "close" (X) buttons for every popup/panel we've catalogued so far.
# IMPORTANT SAFETY RULE: every coordinate in this list must be the X-close
# button itself, never a price/buy/claim button - and dialog boxes place
# their action button in the lower-center area, while every X we've found
# sits high up (y <= ~260) near the right edge. A coordinate that was safe
# for one panel (e.g. an old "offline gold GET" button) turned out to land
# directly on the $3.44 buy button of a different, real-money dialog - so
# only true X-close spots belong here, nothing lower/central.
CLOSE_BUTTONS_BASE = [
    (888, 127),   # e.g. "GOLDEN HORN" / "HERO SLOT" real-money offer dialogs
    (888, 172),
    (888, 260),   # e.g. "WAVE SKIP" dialog
    (991, 161),   # hero/unit detail sub-panel (e.g. "SLINGER", "TOWN ARCHER")
    (1243, 79),   # UNIT / HEROES list panel
    (938, 172),   # Infinite Town panel
    (1223, 80),   # SKILL (cooldown skill tree) panel
    (1243, 38),   # Skill Point Tree (talent tree) panel
]

# "WHERE IS THE DIAMOND?" free bonus mini-game: 8 cups in a circle, the
# diamond is hidden under a random one each time (not fixed), so we
# can't just tap one fixed spot. Instead we poll rapidly right after
# starting it, looking for the diamond's distinct bright-cyan color
# peeking out during the shuffle, and tap that cup the instant we see it.
DIAMOND_START_BTN_BASE = (923, 578)
DIAMOND_CUPS_BASE = [
    (638, 238),  # top
    (730, 262),  # upper-right
    (762, 352),  # right
    (728, 443),  # lower-right
    (638, 470),  # bottom
    (548, 443),  # lower-left
    (518, 352),  # left
    (548, 262),  # upper-left
]
CUP_COLOR = (189, 165, 127)  # tan cup color, used to detect this screen
DIAMOND_POLL_SECONDS = 2.5

# This mini-game has its own cooldown, independent of anything else in the
# game: while on cooldown, the cup layout still renders (so CUP_COLOR still
# matches and looks_like_diamond_game() still fires), but tapping START just
# pops a "TRY AGAIN <n> SECONDS LATER" toast over the dialog instead of
# actually shuffling - confirmed live: two screenshots ~80s apart during
# this state were pixel-identical (gold/diamond/HP/wave all frozen) except
# the toast's own countdown, proving nothing was happening. Neither the
# toast nor the dialog behind it has a Android-BACK-free way to fully leave
# early (tapping outside the dialog does nothing), so this is expected to
# sit here until the real cooldown expires. Confirmed live at (846, 743)
# and converted back through the 1.25x scale this account happened to be
# running at, i.e. this is itself a _BASE coordinate like the others above.
TRY_AGAIN_TOAST_CLOSE_BASE = (677, 594)
DIAMOND_MIN_MOTION_SCORE = 200  # a real shuffle scores in the thousands (confirmed live); a
                                # cooldown/no-op attempt scores exactly 0 - this sits safely
                                # between the two so it can't misfire on capture noise
DIAMOND_COOLDOWN_BACKOFF = 15  # seconds to stop re-attempting this mini-game after finding it
                                # on cooldown, so ensure_battle()'s retry loop doesn't hammer
                                # the same "TRY AGAIN" toast open->close every attempt

TAP_DELAY = 0.15            # seconds between each individual tap
STATE_CHECK_EVERY = 1       # check battle-state every N cycles
FREEZE_CHECK_INTERVAL = 3   # seconds between freeze-check screenshots
FREEZE_SECONDS = 9          # if screen unchanged this long -> warn
MAX_RECOVERY_ATTEMPTS = 5

# Smith II's tile on the hero tower - tapping it during battle casts his
# REPAIR skill (heals the castle to 60% of max HP). Only tap this when HP
# is actually low (see maybe_use_smith()) so the cooldown is available
# when it's really needed instead of being wasted on a full-HP castle.
SMITH_TAP_POINT_BASE = (440, 168)

# Diamond-max auto-upgrade, for Pure Wizard unless config.json names another
# hero (see that section below for how these are used). DIAMOND_MAX_REGION_BASE is where the "MAX" label
# renders next to the diamond count.
DIAMOND_MAX_REGION_BASE = (360, 0, 448, 36)
# Tapping the Pure Wizard tower tile directly (with no panel open) opens the
# HEROES side panel *and* his detail card in one tap on this account -
# confirmed live: the previous LOADOUT_ICON tap (bottom "swords" icon) was
# landing on the wrong control (a "loadout preset" button, unrelated to
# heroes at all), leaving every following blind tap in this sequence firing
# into whatever screen that mistake left on screen - including, at least
# once, the ever-present "UPGRADE CASTLE" button on the Town dashboard.
DIAMOND_HERO_BASE = (372, 276)
DIAMOND_HERO_NAME = "Pure Wizard"  # only for messages
LV_UP_BUTTON_BASE = (904, 476)
HERO_CARD_CLOSE_BASE = (996, 162)     # small "X" - closes the Pure Wizard detail card only
HEROES_PANEL_CLOSE_BASE = (1242, 76)  # big "X" - closes the HEROES side panel itself
DIAMOND_MAX_UPGRADE_TAPS = 60   # generous cap - matches the diamond cap, so this reliably
                                # exhausts them even if LV UP's cost climbs a little per level

# In "Infinity Castle" endless-wave mode (this account's normal way of
# playing - waves never stop, there is no real Town-screen intermission),
# tapping the tower tile does NOT reliably open Pure Wizard's card - it
# depends on the game's animation state at that instant, and often just
# casts his skill instead like any other tower tap. Blindly proceeding to
# tap LV_UP/close buttons afterward in that case taps blind into an active
# battle screen for no effect - diamonds never actually get spent, and the
# next cycle immediately retries the same failing sequence forever. So the
# card's actual presence is confirmed by sampling the fixed, solid-fill
# color of the LV UP button itself (confirmed identical across four
# separate live captures of the genuinely-open card, at full HP and at low
# HP, on two different game screens) before proceeding - if that color
# isn't there, the attempt is abandoned cleanly rather than tapping blind.
LV_UP_OPEN_COLOR = (167, 118, 59)
LV_UP_OPEN_TOLERANCE = 25
HERO_CARD_OPEN_RETRIES = 3

# Filled in by setup_device() before the loop starts - scaled from the
# _BASE coordinates to whatever resolution INSTANCE_NAME actually runs at.
# Never hardcode these; always read them after setup_device() has run.
TAP_POINTS = None
BATTLE_BUTTON = None
WAVE_BAR_PIXEL = None
EXIT_BTN_PIXEL = None
CONTINUE_BTN = None
CLOSE_BUTTONS = None
DIAMOND_START_BTN = None
DIAMOND_CUPS = None
TRY_AGAIN_TOAST_CLOSE = None
SMITH_TAP_POINT = None
WIDTH = None
HEIGHT = None
DIAMOND_MAX_REGION = None
DIAMOND_HERO = None
LV_UP_BUTTON = None
HERO_CARD_CLOSE = None
HEROES_PANEL_CLOSE = None


# =============================================================================
# Settings
# =============================================================================
def use_settings(cfg):
    """Takes over what config.json and the command line say. Must run before anything else."""
    global ADB, LDCONSOLE, INSTANCE_NAME, TAP_POINTS_BASE, FEATURES, DIAMOND_HERO_BASE, DIAMOND_HERO_NAME
    global SMITH_TAP_POINT_BASE, HP_LOW_THRESHOLD_PCT
    folder = settings.find_ldplayer(cfg.get("ldplayer_dir"))
    ADB = os.path.join(folder, "adb.exe")
    LDCONSOLE = os.path.join(folder, "ldconsole.exe")
    INSTANCE_NAME = cfg.get("instance_name", INSTANCE_NAME)
    if cfg.get("tap_points"):
        TAP_POINTS_BASE = [tuple(p) for p in cfg["tap_points"]]
    if cfg.get("diamond_hero_point"):
        DIAMOND_HERO_BASE = tuple(cfg["diamond_hero_point"])
        DIAMOND_HERO_NAME = cfg.get("diamond_hero_name", "hero")
    if cfg.get("smith_point"):
        SMITH_TAP_POINT_BASE = tuple(cfg["smith_point"])
    HP_LOW_THRESHOLD_PCT = cfg.get("smith_below_percent", HP_LOW_THRESHOLD_PCT)
    FEATURES = {**settings.FEATURES, **cfg.get("features", {})}


# =============================================================================
# Generic helpers
# =============================================================================
def _scale_point(pt, sx, sy):
    return (round(pt[0] * sx), round(pt[1] * sy))


def color_close(a, b, tol=20):
    return all(abs(a[i] - b[i]) <= tol for i in range(3))


# =============================================================================
# Multi-copy control lock
#
# Two copies of this script can be left running side-by-side (e.g. one per
# LDPlayer account) without their taps colliding on the same device: this
# lock is scoped per-INSTANCE_NAME, so copies pointed at *different*
# accounts run fully in parallel, while two copies pointed at the *same*
# account take turns - whichever grabs the lock first is "active", the
# other waits (no adb/tap calls at all) until the active one exits for any
# reason (Ctrl+C, crash, closed window), then takes over automatically.
# =============================================================================
LOCK_RETRY_SECONDS = 2
LOG_BYTES = 1_000_000  # then the log starts anew and one old file is kept


def instance_file(prefix, suffix):
    """A file next to the script that belongs to the current instance only."""
    return os.path.join(SCRIPT_DIR, prefix + re.sub(r"[^A-Za-z0-9_-]", "_", INSTANCE_NAME) + suffix)


def log_to_console():
    console = logging.StreamHandler(sys.stdout)
    console.setLevel(logging.INFO)
    console.setFormatter(logging.Formatter("[%(levelname)s] %(message)s"))
    log.addHandler(console)


def log_to_file():
    """Everything also goes to growcastle_bot_<instance>.log, so a whole night can be
    read later. Only for the copy that holds the control lock: Windows cannot
    rename a log that a second copy has open."""
    file = logging.handlers.RotatingFileHandler(
        instance_file("growcastle_bot_", ".log"), maxBytes=LOG_BYTES, backupCount=1, encoding="utf-8")
    file.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S"))
    log.addHandler(file)


def acquire_control_lock():
    path = instance_file(".growcastle_bot_", ".lock")
    lock_file = open(path, "a+")
    if os.path.getsize(path) == 0:
        lock_file.write("x")
        lock_file.flush()
    warned = False
    while True:
        try:
            lock_file.seek(0)
            msvcrt.locking(lock_file.fileno(), msvcrt.LK_NBLCK, 1)
            if warned:
                log.info("Control lock released - this copy is now active.")
            return lock_file  # keep open for process lifetime; OS releases the lock on exit/crash
        except OSError:
            if not warned:
                log.info(f"Another copy is already driving '{INSTANCE_NAME}' - "
                      f"waiting in line (no commands are being sent)...")
                warned = True
            time.sleep(LOCK_RETRY_SECONDS)


# =============================================================================
# Device setup
# =============================================================================
def _find_ldplayer_index(name):
    """Look up an LDPlayer instance's numeric index by its display name
    (e.g. "LDPlayer-1"), by parsing `ldconsole list2` (index,name,...)."""
    r = subprocess.run([LDCONSOLE, "list2"], capture_output=True, text=True, timeout=15)
    for line in r.stdout.splitlines():
        parts = line.split(",")
        if len(parts) >= 2 and parts[1].strip().lower() == name.strip().lower():
            return int(parts[0])
    raise error_reports.SetupError(f"LDPlayer instance '{name}' not found (not in `ldconsole list2`). "
                       f"Check \"instance_name\" in config.json - it must match the name in LDMultiPlayer.")


def _ensure_ldplayer_running(index):
    r = subprocess.run([LDCONSOLE, "isrunning", "--index", str(index)],
                        capture_output=True, text=True, timeout=15)
    if "running" not in r.stdout.strip().lower():
        log.info(f"Starting {INSTANCE_NAME}...")
        subprocess.run([LDCONSOLE, "launch", "--index", str(index)], timeout=15)
        for _ in range(60):
            time.sleep(2)
            r = subprocess.run([LDCONSOLE, "isrunning", "--index", str(index)],
                                capture_output=True, text=True, timeout=15)
            if "running" in r.stdout.strip().lower():
                break
        time.sleep(5)  # let Android itself finish booting


def _own_serial(index, asked, devices):
    """The serial of instance `index` among the connected ones, or None.
    `asked` is what LDPlayer itself answered for this instance; its usual
    port numbers are only the second choice, some setups differ."""
    port = 5554 + 2 * index
    for serial in (asked, f"emulator-{port}", f"127.0.0.1:{port + 1}"):
        if serial in devices:
            return serial
    return None


def _resolve_adb_serial(index):
    """Force LDPlayer's adb bridge to attach to this instance, then find
    it in `adb devices`. With several instances running it must be exactly
    this one: taking just any connected device would play on the wrong
    account."""
    r = subprocess.run([LDCONSOLE, "adb", "--index", str(index), "--command", "get-serialno"],
                       capture_output=True, text=True, timeout=20)
    asked = r.stdout.strip()
    devices = []
    for _ in range(10):
        r = subprocess.run([ADB, "devices"], capture_output=True, text=True, timeout=10)
        devices = [line.split("\t")[0] for line in r.stdout.splitlines()[1:] if line.strip().endswith("\tdevice")]
        serial = _own_serial(index, asked, devices)
        if serial:
            return serial
        time.sleep(1)
    r = subprocess.run([LDCONSOLE, "runninglist"], capture_output=True, text=True, timeout=15)
    if len(devices) == 1 and len(r.stdout.splitlines()) <= 1:
        return devices[0]  # an unusual port, but nothing else is running that it could be
    raise error_reports.SetupError(
        f"Could not find '{INSTANCE_NAME}' in `adb devices` (connected: {', '.join(devices) or 'nothing'}). "
        "Is ADB debugging on in the settings of this LDPlayer instance?")


def setup_device():
    """Resolves INSTANCE_NAME to a live ADB serial, detects its real
    screen resolution, and scales every calibrated tap/pixel coordinate
    to match. Must run once before any adb()/tap() call."""
    global DEVICE
    index = _find_ldplayer_index(INSTANCE_NAME)
    _ensure_ldplayer_running(index)
    DEVICE = _resolve_adb_serial(index)
    log.info(f"Connected to '{INSTANCE_NAME}' (ADB serial: {DEVICE})")

    r = subprocess.run([ADB, "-s", DEVICE, "shell", "wm", "size"],
                        capture_output=True, text=True, timeout=15)
    m = re.search(r"(\d+)x(\d+)", r.stdout)
    if not m:
        raise RuntimeError(f"Could not read the screen size: {r.stdout!r}")
    scale_to(int(m.group(1)), int(m.group(2)))


def scale_to(width, height):
    """Turns every calibrated _BASE coordinate into one for this screen size."""
    global TAP_POINTS, BATTLE_BUTTON, WAVE_BAR_PIXEL, EXIT_BTN_PIXEL
    global CONTINUE_BTN, CLOSE_BUTTONS, DIAMOND_START_BTN, DIAMOND_CUPS
    global SMITH_TAP_POINT, WIDTH, HEIGHT, TRY_AGAIN_TOAST_CLOSE
    global DIAMOND_MAX_REGION, DIAMOND_HERO, LV_UP_BUTTON, HERO_CARD_CLOSE, HEROES_PANEL_CLOSE

    WIDTH, HEIGHT = width, height
    sx, sy = width / CALIBRATED_WIDTH, height / CALIBRATED_HEIGHT
    log.info(f"Screen size: {width}x{height} (calibrated {CALIBRATED_WIDTH}x{CALIBRATED_HEIGHT}, scale {sx:.3f}x{sy:.3f})")

    TAP_POINTS = [_scale_point(p, sx, sy) for p in TAP_POINTS_BASE]
    BATTLE_BUTTON = _scale_point(BATTLE_BUTTON_BASE, sx, sy)
    WAVE_BAR_PIXEL = _scale_point(WAVE_BAR_PIXEL_BASE, sx, sy)
    EXIT_BTN_PIXEL = _scale_point(EXIT_BTN_PIXEL_BASE, sx, sy)
    CONTINUE_BTN = _scale_point(CONTINUE_BTN_BASE, sx, sy)
    CLOSE_BUTTONS = [_scale_point(p, sx, sy) for p in CLOSE_BUTTONS_BASE]
    DIAMOND_START_BTN = _scale_point(DIAMOND_START_BTN_BASE, sx, sy)
    DIAMOND_CUPS = [_scale_point(p, sx, sy) for p in DIAMOND_CUPS_BASE]
    TRY_AGAIN_TOAST_CLOSE = _scale_point(TRY_AGAIN_TOAST_CLOSE_BASE, sx, sy)
    SMITH_TAP_POINT = _scale_point(SMITH_TAP_POINT_BASE, sx, sy)
    dx0, dy0, dx1, dy1 = DIAMOND_MAX_REGION_BASE
    DIAMOND_MAX_REGION = (*_scale_point((dx0, dy0), sx, sy), *_scale_point((dx1, dy1), sx, sy))
    DIAMOND_HERO = _scale_point(DIAMOND_HERO_BASE, sx, sy)
    LV_UP_BUTTON = _scale_point(LV_UP_BUTTON_BASE, sx, sy)
    HERO_CARD_CLOSE = _scale_point(HERO_CARD_CLOSE_BASE, sx, sy)
    HEROES_PANEL_CLOSE = _scale_point(HEROES_PANEL_CLOSE_BASE, sx, sy)


# =============================================================================
# Low-level ADB / tap / screenshot helpers
# =============================================================================
def adb(*args, timeout=15):
    try:
        return subprocess.run(
            [ADB, "-s", DEVICE, *args],
            capture_output=True, text=True, timeout=timeout
        )
    except Exception as e:
        log.warning(f"adb command failed ({e}) - skipping...")
        return None


def tap(x, y):
    adb("shell", "input", "tap", str(x), str(y))


def get_screenshot_bytes():
    r = subprocess.run(
        [ADB, "-s", DEVICE, "exec-out", "screencap", "-p"],
        capture_output=True, timeout=15
    )
    return r.stdout  # caller wraps calls to this in try/except


def get_screenshot_image():
    data = get_screenshot_bytes()
    return Image.open(io.BytesIO(data)).convert("RGB")


# =============================================================================
# Popup & exit-confirm safety handling
# =============================================================================
def looks_like_buy_button(rgb):
    """True if a pixel matches the bright golden/yellow color every
    price/buy/claim button we've seen uses (e.g. (235,170,23),
    (242,190,35)). The BATTLE button itself is a dark, muted brown (it
    just has a subtle shine animation, so its exact shade drifts) - so
    instead of requiring an exact color match to "known safe", we only
    block on this specific "known dangerous" bright-gold signature."""
    r, g, b = rgb
    return r > 180 and 120 < g < 220 and b < 90 and (r - b) > 100


def scrub_popups():
    """Tap known X-close spots to dismiss any offer/promo dialog that
    may have appeared on top of the battle. Never touches a price/buy
    button - only these X-button coordinates."""
    for x, y in CLOSE_BUTTONS:
        tap(x, y)
        time.sleep(0.1)


def handle_exit_confirm_if_present():
    """If the 'ARE YOU SURE WANT TO EXIT?' dialog is on screen, tap
    CONTINUE (never EXIT) to safely dismiss it. Returns True if it was
    handled."""
    try:
        img = get_screenshot_image()
    except Exception:
        return False
    if color_close(img.getpixel(EXIT_BTN_PIXEL), EXIT_BTN_COLOR):
        log.info("'Exit confirm' dialog appeared - tapping CONTINUE (EXIT is never tapped).")
        tap(*CONTINUE_BTN)
        time.sleep(1)
        return True
    return False


# =============================================================================
# Mimic-chest bonus detector
#
# During a wave a treasure-chest "mimic" occasionally spawns on the
# battlefield and pays out a gold/diamond bonus (e.g. +16-19% gold, or a
# flat amount) when tapped - but only for a few seconds before it's gone.
# It can appear anywhere on the battlefield (it's a monster spawn, not a
# fixed UI element), so this is colour-based, not coordinate-based: its
# open mouth has a very distinctive bright pink/magenta tongue that
# nothing else in the game's palette matches. Scanning the whole frame at
# a stride keeps this cheap enough to run every cycle.
# =============================================================================
CHEST_PINK_MIN = (175, 80, 120)
CHEST_PINK_MAX = (240, 120, 165)
CHEST_SCAN_STRIDE = 3
CHEST_SCAN_Y_START = 40   # skip the top HUD bar (gold/HP/MP/wave counters)
CHEST_MIN_CLUSTER = 20    # how many matching pixels a 60x60 cell needs to count as a real chest
CHEST_CELL_SIZE = 60


def _is_chest_pink(rgb):
    r, g, b = rgb
    return (CHEST_PINK_MIN[0] <= r <= CHEST_PINK_MAX[0] and
            CHEST_PINK_MIN[1] <= g <= CHEST_PINK_MAX[1] and
            CHEST_PINK_MIN[2] <= b <= CHEST_PINK_MAX[2])


def find_mimic_chest():
    """Scans the current screen for the mimic-chest bonus by its pink
    tongue colour. Returns a (x, y) tap point, or None if not found.
    Points are bucketed into cells first so a handful of unrelated pink
    pixels elsewhere on screen (stray effects, other sprites) can't be
    mistaken for the genuine, tightly-clustered chest sprite."""
    try:
        img = get_screenshot_image()
    except Exception:
        return None
    w, h = img.size
    px = img.load()
    buckets = {}
    for y in range(CHEST_SCAN_Y_START, h, CHEST_SCAN_STRIDE):
        for x in range(0, w, CHEST_SCAN_STRIDE):
            if _is_chest_pink(px[x, y]):
                key = (x // CHEST_CELL_SIZE, y // CHEST_CELL_SIZE)
                buckets.setdefault(key, []).append((x, y))
    if not buckets:
        return None
    best_pts = max(buckets.values(), key=len)
    if len(best_pts) < CHEST_MIN_CLUSTER:
        return None
    cx = sum(p[0] for p in best_pts) // len(best_pts)
    cy = sum(p[1] for p in best_pts) // len(best_pts)
    return (cx, cy)


def check_for_chest_bonus():
    pt = find_mimic_chest()
    if pt:
        log.info(f"Bonus chest (gold/diamond) found at {pt} - tapping.")
        tap(*pt)
        session.add("chests")
        time.sleep(0.3)


# =============================================================================
# HP/MP HUD number reader (digit-template OCR)
#
# The HP/MP HUD numbers use the game's own blocky pixel font, which regular
# OCR (Tesseract) cannot read reliably - it was tried and consistently
# misreads digits (e.g. "904335" came back as "27" or "974235"). Instead
# this does per-digit template matching against bitmap templates captured
# directly from this font: each digit is isolated using its pure-white
# glyph core (immune to the antialiasing blur that makes adjacent digits
# look "touching" at normal detection thresholds), then compared against
# known 0-9 shapes.
#
# IMPORTANT: the templates and pixel regions below were captured at BIG
# ACC's native 1600x900 resolution. Unlike the tap coordinates elsewhere in
# this file, they are NOT resolution-scaled, because the font is a fixed
# bitmap - resizing it would distort the exact pixel shapes the templates
# rely on. read_stat_number() checks the live resolution and refuses to
# guess if it doesn't match.
# =============================================================================
OCR_NATIVE_SIZE = (1600, 900)
HP_REGION = (1030, 9, 1182, 36)   # (left, top, right, bottom), screenshot-absolute
MP_REGION = (1390, 9, 1600, 36)
DIGIT_NORM_SIZE = (20, 28)
DIGIT_MIN_GAP = 3     # narrower gaps are internal glyph antialiasing, not real digit boundaries
DIGIT_MAX_SCORE = 70  # reject a digit match if even the best template disagrees this much

DIGIT_TEMPLATES_HEX = {
    "9": ["ffffffe03ffbfef7bfef7bfefe3fe3d801ddffdddfffddfafddf0fddfffddffddd801dc3ffdfbffd7bffd1bffd1801d0fffd0ffdd0071d006e10feef0feef1c0ed1bf1c1bf78",
          "ffffffe01ffbfef7bfeffbfefe3fe3dc01dddffddfffddf8fddf0fddfffdddffddc01dc3ffdfbffdfbffd9bffd9c01d8fffd8fffd8071d802e187eef8feef9c0ec9bf1c9bf78",
          "ffffffe03ffbfdffbfeffbfefe3fe3d801dfbfddbbfddbbfddbbfddbbfddfbfddd801dc3ffdffffdffffdfbffdf801dfffddfffddfff1dffee1ffeefffeeff80effbf1ffbf7f",
          "ffffffe03ffbfef7bfef7bfefe3fe3d801ddffdddfffddfafddf0fddfffddffddd801dc3ffdfbffd7bffd1bffd1801d0fffd0ffdd0071d006e10feef0feef1c0ed1bf1c1bf78",
          "ffffffe03ffbfeffbfeffbfefe3fe1d800ffbfeffbfeffb0effb06ffbfeffffefd801fc3ffffbffffbfff9bfff9801f8ffef8ffef8070f806e187eef8feef980ec9bf1c1bf7c",
          "ffffffe03ffbfef7bfef7bfefe3fe3d801ddffdddfffddf8fddf0fddfffddffddd801dc3ffdfbffdfbffd9bffd9801d8fffd8ffdd8071d806e187eef8feef9c0ec9bf189bf79",
          "ffffffc03ffbfeff7feff7fefc7fe19801dbbfddbbffdbb6fdbb0fdbbffdbbfddb801dc7ffdf7ffdf7ffd3bffd1801d1fffd0ffdd0071d006e10feef1feef180ec1bf1c17f78",
          "ffffffff87ffefd01efd01efd838fd8371d8f75d9f75d986dd9b0ddff7ddff7ddc36ddd86ddfbfddbbfddbc01dbfffdbfffdbfffddfffdc001dfffdd7ffdd000dd000dd0005d"],
    "0": ["ffffffc03ffbfef7bfeffffefc7fe1d800dbbfdfbbfffbb71fbb67fbbeffbbeffbb8ffbb71fbb75fbb77fbc77fbf8ffbffffbffffbf7ffb867fbbfffbbfffb801dc3fe1f7fef",
          "ffffffc03ffbfef7bfeffffefc7fe1d800dbbfdfbbfffbb71fbb67fbbeffbbeffbb8ffbb71fbb75fbb77fbc77fbf8ffbffffbffffbf7ffb867fbbfffbbfffb801dc3fe1f7fef",
          "ffffffc03ffbfeff7feff7fefc7fe19801dbbfddbbffdbb71dbb6fdbbefdbbefdbb0fdbb71dbb75dbb77db87fdbf0fdbfffdbf7fdbf6fdb867dbbffdbbfddb801dc7fe3f7fef",
          "ffffffc03ffbfdf7bfeefffefc3fe3d801dbbfddbbfddbb71dbb6fdbbefdbbefdbb0fdbb71dbb75dbb75dbc6ddbf0ddbf7ddbf7ddbf7ddb86ddbbfddbbfddf801dc3fe3fffef"],
    "4": ["ffffffff87ffefd01efd81efd838fd8371d8f75d8f75d9c65d9b0ddfbfddfbfddc36ddd86ddfbfddfbfddfc01dffffdffffdffffddfffdc001dfffddfffdd800dd8005d8005d",
          "ffffffff83ffe7d83efd83efd838fd8371d8f75d9f77d986fd9b0fdf7ffdf77fdc77fd987fdbbffdbbffdb801dbfffdbfffdbfffdbfffdc001dfffdd7fffd007fd007fd00ffd",
          "fffffffe1fff9ef03bff03bff063ff06cff1fd7f1fd7f39d7f3637ffef7ffef7fced7fb197fb7f7fb7f7fb807fbffffbffffbffffbffff8007ffff7ffff7f0037f0017f0017f"],
    "3": ["ffffffc03ffbfeff7feff7fefc7fe19801dbbfddbbffdbb6fdc70fdffffdfffdd8301d837e1837ef837ef837e38301dffffdffffdc70fdbb07dbbffdbbfddb801dc7fe3f7fef",
          "ffffffc03ffbfdf7bfeffffefc3fe3d801dbbfddbbfdddb7ddc30ddfffddfffdd8301d837e1837ef837ef837e38301dfffddfffddc30dddb0ddbbfddbbfddf801dc3fe3fffef",
          "ffffffe01ffbfef7bfeffbfefe3fe3dc01dddffddfffddb8fdc30fdffffdffffd8381d817e1817ef817ef817e38381dffffdffffde387ddd07dddffdddffddc01de3fe37bfef"],
    "5": ["fffffe001fbffefbffffbffffbffefb800fb7fffb7fffb8073bff63bffb3bffbfbff8f8006ffff7ffff7f8037f8017ff817ffc17fc417fb617fb7f7fb7f7fb006fc7f8ffffbf",
          "ffffffffffdfffdffffdffffdffffdf8003fbffffbffffbfffffffffffeffffeffffe3c000dffffdffffd7fffd7e0fdfe0fdff0fdff0fddbffdfbffdfbffdfbfddf3feffffef",
          "ffffffffffdfffdffffdffffdffffdf8003fbffffbffffbfffffffffffeffffeffffe3c000dffffdffffd7fffd7e0fdfe0fdff0fdff0fddbffdfbffdfbffdfbfddf3feffffef"],
    "1": ["ffffffffffffff300010000100001800008000080000800008000180001000010000000000000000000000000000000000000000000000000000003300033000250001e0001e",
          "fffffff7fffe9ffffdffffdfff1dfff7dffffdffffdfff7dfff1dffffdffffdffffdffffdffffdffffdffffdffffdffffdffffdffffdffffdffffdfffddffc1c1fbffefbffff",
          "fffffffdffff6ff0f7410f74118f411bf411bf411bf411bf41187411f7410f741037410374003740037400374003740037400374003740037417f77fff77fc0703dfffdffffd",
          "fffffff7fffe9ff1fd1f1fd0f31d0737d073fd073fd0337d0331d031fd031fd0307d0307d0307d0307d0307d0307d0307d0307d0307d0305d03fddfbfddffc1c1fbffefbffff"],
    "8": ["ffffffe03ffbfeffbfeffbfefe3fe1d800ffbfeffbfeffb0effb06ffbfeffffefd800fc3fe1fbfeffbfefc3fe1d800dfffeffbfeffb86ffb06ffbfeffffefd800fc3fe1fbfef",
          "ffffffe03ffbfef7bfef7bfefe3fe3d801ddffdddfffddfafddf0fddfffddffddd801dc3fe1fbfeffbfefe3fe3d801dddffddfffddf8fddf07ddfffdddfddd801de3fe3fbfef",
          "ffffffc03ffbfdf7bfeffffefc3fe3d801dbbfddbbfddbb7ddbb0ddbbfddbbfddd801dc3fe1fffeffffefc3fe3d801dbbfddbbfddbb0ddbb0ddbbfddbbfddf801dc3fe3fffef",
          "ffffffc03ffbfef7bfeffbfefe3fe3d801dfbfddfbfddfbfddfb0ddfbfddfbfddd801dc3fe1fbfeffbfefc3fe3d801dfbfddfbfddfb8ddfb0ddfbfddfbfddd801dc3fe3fbfef"],
    "6": ["fffffffc3fff7ef0f7ec0f7ec987ec9b81cfbbfcfbbf8c3f00d8700bbff0bbff8b800cbffecbffefbffefbffe1bc00dbbfefbbfefbb06fbb06fbbfefbbfeff800dc3fe1fbfef",
          "fffffffc3fff7ef8f7ec9f7ec987ecbb01cffbf8f7ff8c3700d8700bbff0bbff8b801cbffecbffefbffefbffe3bc00dbbfffbbfffbb0ffbb07fbbfffbbfffb801dc3fe1f7fef",
          "fffffffc3fff7ef0f7ec8f7e8987e89b018fbbf8fbff0c3740d8700fbff1fbff9f8018fffedfffeffffeffffe3fc01dfbfddfbfddfb8ddfb0ddfbfddfbfddd801dc3fe3fbfef",
          "fffffff83fff7ef0f7ec1f7ec187ec3b01c77ff8f7ff8c77e0b8600bbff0bbff8b801cbffecbffefbffefbffe3bc01dbbffdbbffdbb0fdbb07dbbffdbbfddb801dc7fe3f7fef",
          "fffffff0fffef7f1ffbf1ffbf31fe736067fefe7fefc3c6d03b1c03b7fc3b7fe3b8063bff63bffb3bffbfbff9fb806fb7f7fb7f7fb637fb617fb7f7fb7f7fb006fc7f8ffffbf",
          "fffffffc3fff7ef0f7ec0f7ec987ec9b81cfbbfcfbbf8c3f00d8700bbff0bbff8b800cbffecbffefbffefbffe1bc00dbbfefbbfefbb06fbb06fbbfefbbfeff800dc3fe1fbfef"],
    "2": ["ffffff07efefbef6fbffefbffcf8ffa02ffafaffafbffa9aff88affffbff7faff082ff0b8ff1bbff3bb7fb3a7fa827febe7febc7fca07fa207faff7faffffb01ffbfeffbfeff",
          "ffffff80fff7f7ff7fbffffbfcff8fb006fb7f7fb7f7fb7f7fcff7ffff7ffff7f8607f06f8f1ffbf1ffbf39fff3607ffeffffefffcefffb1fffb7fffb7fffb801fbffefbffff"],
    "7": ["ffffffffffdfffddfffddfffddfffddc01ddfffddbffddbffde71fdff3fd7f3fd3c71d007e301eef03eef03cef0371d0377d0377903771037610376103761037610376103760",
          "ffffffffffdfffbdfffddfffddfffddc01ddbfdddbffddbffde71fdff3fdfe7dd3c71d00ee301eef83eef83cff8371d837f9837f9837f1837e1837e1837e0837e0837e0837e0",
          "ffffffffffdfffbffffdffffdffffdf801dfbfddfbfdddbfdde71ddff3ddfe7dd3c71d00ee301eef83eff83cff8361d837f9837f9837f1837e1837e1837e1837e1837e1837e1",
          "ffffffffffdfffbdfffddfffddfffddc01ddbfdddbffddbffde71fdff3fdfe7ddfc71d80ee381eef83eef83cfe8371c837f8837f8837f0837e0837e0837e0837e0837e0837e0"],
}


def _hex_to_bits(h, nbits=DIGIT_NORM_SIZE[0] * DIGIT_NORM_SIZE[1]):
    v = int(h, 16)
    return [(v >> i) & 1 for i in range(nbits - 1, -1, -1)]


DIGIT_TEMPLATES = {d: [_hex_to_bits(h) for h in hs] for d, hs in DIGIT_TEMPLATES_HEX.items()}


def _contrast_stretch(gray_img):
    lo, hi = gray_img.getextrema()
    if hi == lo:
        return gray_img
    return gray_img.point(lambda p: int((p - lo) * 255 / (hi - lo)))


def _find_char_boxes(band_gray):
    """Segment a contrast-stretched grayscale digit band into per-glyph
    (left, right) pixel boxes."""
    w, h = band_gray.size
    bpx = band_gray.load()

    def strict_white(x, y):
        return bpx[x, y] > 240

    def is_ink(x, y):
        v = bpx[x, y]
        return v > 200 or v < 60

    white_cols = [any(strict_white(x, y) for y in range(h)) for x in range(w)]
    raw_runs = []
    start = None
    for x, v in enumerate(white_cols):
        if v and start is None:
            start = x
        if not v and start is not None:
            raw_runs.append((start, x))
            start = None
    if start is not None:
        raw_runs.append((start, w))

    runs = []
    for a, b in raw_runs:
        if runs and a - runs[-1][1] < DIGIT_MIN_GAP:
            runs[-1] = (runs[-1][0], b)
        else:
            runs.append((a, b))

    MAX_WIDEN = 6  # a glyph's dark outline is only a couple px past its white core -
                   # capping this stops the first/last box from running away into
                   # distant unrelated noise (e.g. a neighboring icon's edge)
    boxes = []
    for i, (a, b) in enumerate(runs):
        left_limit = max(0 if i == 0 else (runs[i - 1][1] + a) // 2, a - MAX_WIDEN)
        right_limit = min(w if i == len(runs) - 1 else (b + runs[i + 1][0]) // 2, b + MAX_WIDEN)
        la = a
        while la - 1 >= left_limit and any(is_ink(la - 1, y) for y in range(h)):
            la -= 1
        rb = b
        while rb < right_limit and any(is_ink(rb, y) for y in range(h)):
            rb += 1
        boxes.append((la, rb))
    return boxes


def _norm_slice_bits(band_gray, a, b):
    d = band_gray.crop((a, 0, b, band_gray.height))
    d = _contrast_stretch(d).resize(DIGIT_NORM_SIZE)
    return [1 if (p > 190 or p < 70) else 0 for p in d.tobytes()]  # one byte is one grey pixel


def _classify_digit(bits):
    best, best_score = None, 10 ** 9
    for ch, temps in DIGIT_TEMPLATES.items():
        for t in temps:
            sc = sum(1 for x, y in zip(bits, t) if x != y)
            if sc < best_score:
                best_score = sc
                best = ch
    return best, best_score


EXPECTED_DIGIT_COUNT = 6  # HP/MP have stayed 6 digits all session; a different
                          # count means a mid-transition or garbled frame, not a real read
STAT_READ_ATTEMPTS = 3    # at 2x/3x game speed a single screenshot can land mid-transition
                          # (blank/half-drawn HUD) - a couple quick retries skip past that


def _read_stat_number_once(region):
    if (WIDTH, HEIGHT) != OCR_NATIVE_SIZE:
        return None
    try:
        img = get_screenshot_image()
    except Exception:
        return None
    x0, y0, x1, y1 = region
    band = _contrast_stretch(img.crop((x0, y0, x1, y1)).convert("L"))
    boxes = _find_char_boxes(band)
    if len(boxes) != EXPECTED_DIGIT_COUNT:
        return None
    digits = ""
    for a, b in boxes:
        ch, score = _classify_digit(_norm_slice_bits(band, a, b))
        if ch is None or score > DIGIT_MAX_SCORE:
            return None  # low-confidence read - better to skip than act on a guess
        digits += ch
    try:
        return int(digits)
    except ValueError:
        return None


def read_stat_number(region):
    """OCR one HUD stat number (HP/MP) via digit-template matching.
    Returns None (never a guess) if the resolution doesn't match what the
    templates were calibrated for, if the digit count looks wrong (a
    mid-transition frame), or if any digit's best match is too poor to
    trust. Retries a couple of times first since at 2x/3x game speed a
    single screenshot can land on a half-drawn frame."""
    for _ in range(STAT_READ_ATTEMPTS):
        val = _read_stat_number_once(region)
        if val is not None:
            return val
    return None


# =============================================================================
# Smith II - conditional HP repair
# =============================================================================
_hp_running_max = 0
_hp_pending_max = None   # a higher reading awaiting a second confirmation before being trusted
_low_hp_streak = 0
HP_LOW_THRESHOLD_PCT = 45  # tap Smith once HP drops below this fraction of observed max HP


def maybe_use_smith():
    """Reads current castle HP and, once it drops below HP_LOW_THRESHOLD_PCT
    percent of the highest HP seen so far (used as a stand-in for max HP,
    since it isn't shown anywhere directly), taps Smith II's tile to cast
    his REPAIR skill. Requires two consecutive low readings before acting,
    so a single bad OCR frame can't trigger it by mistake. New "max HP"
    values are likewise only trusted once seen twice in a row - otherwise
    a single misread digit (e.g. reading a stray high value) could
    permanently inflate the ceiling and make the real threshold
    unreachable. Never taps Smith while HP is healthy, so his cooldown is
    ready when actually needed."""
    global _hp_running_max, _hp_pending_max, _low_hp_streak

    hp = read_stat_number(HP_REGION)
    if hp is None:
        return  # unreliable read this cycle - skip rather than guess

    if hp > _hp_running_max:
        if _hp_pending_max == hp:
            _hp_running_max = hp
            _hp_pending_max = None
            _low_hp_streak = 0
        else:
            _hp_pending_max = hp  # wait for a second, matching reading before trusting it
        return
    _hp_pending_max = None

    if _hp_running_max == 0:
        return

    pct = hp / _hp_running_max * 100
    if pct < HP_LOW_THRESHOLD_PCT:
        _low_hp_streak += 1
        if _low_hp_streak >= 2:
            log.info(f"HP {pct:.1f}% (< {HP_LOW_THRESHOLD_PCT}%) - using Smith (REPAIR).")
            tap(*SMITH_TAP_POINT)
            session.add("repairs")
            _low_hp_streak = 0
    else:
        _low_hp_streak = 0


# =============================================================================
# Diamond-max auto-upgrade (Pure Wizard, or the hero set in config.json)
#
# Diamonds cap out (currently at 60) and just sit there doing nothing once
# full - any further diamonds from chests/rewards are wasted until they're
# spent. When capped, the HUD prints a teal/cyan "MAX" label right after
# the number, which is far easier and more robust to detect than OCR-ing
# an arbitrary two-digit count: a simple colour-presence check rather than
# digit recognition. Matched by relative colour (blue channel clearly
# ahead of red/green) rather than one fixed RGB triple, because "MAX"
# renders brighter for a moment right as the cap is first hit and settles
# to a darker, more muted teal afterwards - both must be detected.
# =============================================================================
def is_diamond_maxed():
    try:
        img = get_screenshot_image()
    except Exception:
        return False
    x0, y0, x1, y1 = DIAMOND_MAX_REGION
    px = img.load()
    count = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            r, g, b = px[x, y]
            if b > r + 20 and b > g + 10 and b > 60:
                count += 1
    return count > 50


def maybe_spend_diamonds():
    """When diamonds are capped, spends them all on LV UP of one hero: Pure
    Wizard, or the one at "diamond_hero_point" in config.json.
    Runs every cycle regardless of in_battle() - this account normally
    plays in "Infinity Castle" endless-wave mode, where in_battle() is
    true almost permanently (there is no real Town-screen intermission),
    so gating this on "not in battle" meant it could never fire at all.
    Safety instead comes from the LV_UP_OPEN_COLOR check below: it
    verifies the upgrade card actually opened before spending any taps,
    and aborts cleanly (no further taps) if it didn't - a mid-battle tap
    on the tower tile that fails to open the card just casts Pure
    Wizard's skill instead, same as any other tap in TAP_POINTS, which is
    harmless.

    Tapping the tower tile directly (no panel pre-opened) usually opens
    both the HEROES side panel and Pure Wizard's detail card in one tap -
    confirmed live on this account. Closing is the reverse: the small "X"
    on the card closes just the card, then the big "X" closes the HEROES
    panel itself. (An earlier version tapped a "loadout icon" first to try
    to pre-open a panel; on this account that coordinate actually hit an
    unrelated "loadout preset" button, leaving the rest of this sequence
    tapping blind into whatever was left on screen - including, at least
    once, the real-gold "UPGRADE CASTLE" button. Do not reintroduce that
    step.)

    "Usually" - in this account's endless "Infinity Castle" mode the tower
    tap doesn't always open the card (see LV_UP_OPEN_COLOR above), so this
    verifies the card is actually open before spending any taps on LV UP,
    and gives up cleanly (no further taps at all) if it never opens -
    is_diamond_maxed() will just trigger this again next cycle."""
    if not is_diamond_maxed():
        return

    for attempt in range(1, HERO_CARD_OPEN_RETRIES + 1):
        tap(*DIAMOND_HERO)
        time.sleep(0.5)
        try:
            img = get_screenshot_image()
            opened = color_close(img.getpixel(LV_UP_BUTTON), LV_UP_OPEN_COLOR, tol=LV_UP_OPEN_TOLERANCE)
        except Exception:
            opened = False
        if opened:
            break
    else:
        log.info(f"Diamonds at MAX, but the {DIAMOND_HERO_NAME} card did not open (battle animation?) - skipping this cycle.")
        return

    log.info(f"Diamonds at MAX - upgrading {DIAMOND_HERO_NAME}...")
    for _ in range(DIAMOND_MAX_UPGRADE_TAPS):
        tap(*LV_UP_BUTTON)
        time.sleep(0.15)
    tap(*HERO_CARD_CLOSE)
    time.sleep(0.3)
    tap(*HEROES_PANEL_CLOSE)
    time.sleep(0.3)
    session.add("diamond upgrades")


# =============================================================================
# "WHERE IS THE DIAMOND?" mini-game
# =============================================================================
def looks_like_diamond_game():
    """Detect the 'WHERE IS THE DIAMOND?' screen by checking a couple of
    the 8 cup spots for their tan color."""
    try:
        img = get_screenshot_image()
    except Exception:
        return False
    hits = 0
    for x, y in (DIAMOND_CUPS[0], DIAMOND_CUPS[2], DIAMOND_CUPS[4], DIAMOND_CUPS[6]):
        if color_close(img.getpixel((x, y)), CUP_COLOR, tol=15):
            hits += 1
    return hits >= 3


CUP_SAMPLE_OFFSETS = [(-8, -8), (8, -8), (0, 0), (-8, 8), (8, 8)]

# Set by handle_diamond_game() when it finds the mini-game on cooldown, so
# ensure_battle()'s retry loop backs off instead of retrying it every attempt.
_diamond_retry_after = 0.0


def _cup_motion_sample(img, cx, cy):
    return [img.getpixel((cx + dx, cy + dy)) for dx, dy in CUP_SAMPLE_OFFSETS]


def handle_diamond_game():
    """Tap START, then take screenshots back-to-back as fast as adb
    allows and compare each frame to the previous one: the cup with the
    diamond spins visibly faster than the other 7 (which all spin at
    the same slower speed), so it shows the most frame-to-frame pixel
    change. We add up that change per cup over the polling window and
    tap whichever cup moved the most. Falls back to a random guess if
    we somehow got too few frames to compare - this mini-game is free
    (no price shown), so a wrong guess costs nothing but a smaller
    bonus, not real money.

    Returns False if this mini-game turned out to be on cooldown rather
    than actually played (see DIAMOND_MIN_MOTION_SCORE below), True
    otherwise. Confirmed live: the cup layout renders identically whether
    or not the game is actually playable, so looks_like_diamond_game()
    alone can't tell the difference - only tapping START and checking
    whether anything actually moved can. On cooldown, START instead pops
    a "TRY AGAIN <n> SECONDS LATER" toast over the dialog every time, and
    neither that toast nor the dialog behind it can be closed any other
    way (confirmed: tapping outside the dialog does nothing) - so retrying
    immediately just replays the same toast forever without ever reaching
    battle. The caller uses the False return to back off for a while
    instead of hammering this every single recovery attempt."""
    log.info("'WHERE IS THE DIAMOND?' mini-game detected - fast scan started (comparing cup motion)...")
    tap(*DIAMOND_START_BTN)
    time.sleep(0.25)  # let the shuffle animation actually start

    motion_score = [0] * len(DIAMOND_CUPS)
    prev_samples = None
    frames = 0
    deadline = time.time() + DIAMOND_POLL_SECONDS
    while time.time() < deadline:
        try:
            img = get_screenshot_image()
        except Exception:
            continue
        samples = [_cup_motion_sample(img, cx, cy) for cx, cy in DIAMOND_CUPS]
        if prev_samples is not None:
            for i in range(len(DIAMOND_CUPS)):
                diff = sum(
                    abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])
                    for a, b in zip(prev_samples[i], samples[i])
                )
                motion_score[i] += diff
        prev_samples = samples
        frames += 1

    if frames < 3:
        import random
        guess = random.choice(DIAMOND_CUPS)
        log.info(f"Not enough frames captured, guessing {guess} (free mini-game, no risk).")
        tap(*guess)
        time.sleep(1.5)
        return True

    best_i = motion_score.index(max(motion_score))
    best_score = motion_score[best_i]

    if best_score < DIAMOND_MIN_MOTION_SCORE:
        global _diamond_retry_after
        log.info(f"'WHERE IS THE DIAMOND?' is on cooldown (motion score={best_score}, nothing "
              f"moved) - closing 'TRY AGAIN' and not retrying for {DIAMOND_COOLDOWN_BACKOFF}s.")
        tap(*TRY_AGAIN_TOAST_CLOSE)
        time.sleep(0.3)
        _diamond_retry_after = time.time() + DIAMOND_COOLDOWN_BACKOFF
        return False

    cup = DIAMOND_CUPS[best_i]
    log.info(f"Most-moved cup: {cup} (motion score={best_score}) - tapping it.")
    tap(*cup)
    time.sleep(1.5)
    return True


# =============================================================================
# Battle-state detection & recovery
# =============================================================================
def in_battle():
    try:
        img = get_screenshot_image()
    except Exception:
        return False
    r, g, b = img.getpixel(WAVE_BAR_PIXEL)
    return r > WHITE_THRESHOLD and g > WHITE_THRESHOLD and b > WHITE_THRESHOLD


def ensure_battle():
    """Returns True once confirmed we're back in an active battle. Checks
    in_battle() after every single tap, so as soon as we're back in
    battle we stop immediately - we never keep tapping further
    coordinates (including BATTLE_BUTTON) once the job is already done."""
    if in_battle():
        return True

    log.info("Not on the battle screen (match ended or a panel is open) - trying to get back in...")
    for attempt in range(1, MAX_RECOVERY_ATTEMPTS + 1):
        if FEATURES["diamond_game"] and time.time() >= _diamond_retry_after and looks_like_diamond_game():
            if handle_diamond_game():
                session.add("diamond games")
            if in_battle():
                log.info(f"Back in battle (attempt {attempt}).")
                return True

        if handle_exit_confirm_if_present() and in_battle():
            log.info(f"Back in battle (attempt {attempt}).")
            return True

        for x, y in CLOSE_BUTTONS:
            tap(x, y)
            time.sleep(0.3)
            if in_battle():
                log.info(f"Back in battle (attempt {attempt}).")
                return True

        # Only tap BATTLE_BUTTON if it doesn't look like a bright golden
        # price/buy button (that would mean some other dialog's button
        # happens to sit at that exact spot) - otherwise skip this round
        # rather than risk tapping something unknown.
        try:
            img = get_screenshot_image()
            btn_color = img.getpixel(BATTLE_BUTTON)
        except Exception:
            btn_color = (0, 0, 0)  # unknown -> treat as safe (dark), don't block

        if not looks_like_buy_button(btn_color):
            tap(*BATTLE_BUTTON)
            time.sleep(1.5)
            if in_battle():
                log.info(f"Back in battle (attempt {attempt}).")
                return True
        else:
            log.info("Something unknown is where the BATTLE button should be - not tapping it, retrying...")
            time.sleep(1)
    log.info("Could not get back into battle, will retry next cycle.")
    return False


def launch_game():
    log.info("Opening Grow Castle...")
    adb("shell", "am", "start", "-n", f"{PACKAGE}/{ACTIVITY}")
    time.sleep(4)
    ensure_battle()


# =============================================================================
# Freeze watcher
# =============================================================================
def screenshot_hash():
    return hashlib.md5(get_screenshot_bytes()).hexdigest()


def freeze_watcher(stop_flag):
    last_hash = None
    same_since = None
    while not stop_flag["stop"]:
        try:
            h = screenshot_hash()
        except Exception:
            time.sleep(FREEZE_CHECK_INTERVAL)
            continue

        now = time.time()
        if h == last_hash:
            if same_since is None:
                same_since = now
            elif now - same_since >= FREEZE_SECONDS:
                session.add("freeze warnings")
                log.warning(f"Screen has not changed for {int(now - same_since)}s - the game may be frozen or lagging. The bot keeps trying...")
                same_since = now  # avoid spamming every check
        else:
            same_since = None
        last_hash = h
        time.sleep(FREEZE_CHECK_INTERVAL)


# =============================================================================
# Main loop
# =============================================================================
def main():
    global session
    lock_handle = acquire_control_lock()  # noqa: F841 - held for process lifetime, releases on exit
    log_to_file()
    setup_device()
    launch_game()

    off = [name for name, on in FEATURES.items() if not on]
    if off:
        log.info(f"Switched off in config.json: {', '.join(off)}")
    log.info("Bot started. Press Ctrl+C to stop.")

    stop_flag = {"stop": False}
    watcher = threading.Thread(target=freeze_watcher, args=(stop_flag,), daemon=True)
    watcher.start()

    session = Session()
    try:
        while True:
            try:
                if FEATURES["diamond_upgrade"]:
                    maybe_spend_diamonds()

                was_in_battle = in_battle()
                if not was_in_battle:
                    if not ensure_battle():
                        time.sleep(3)
                        continue
                    session.add("returns to battle")

                scrub_popups()
                if FEATURES["smith"]:
                    maybe_use_smith()
                if FEATURES["chest"]:
                    check_for_chest_bonus()

                for x, y in TAP_POINTS:
                    tap(x, y)
                    time.sleep(TAP_DELAY)

                session.add("cycles")
                if session.counts["cycles"] % 20 == 0:
                    log.info(session.summary())
            except KeyboardInterrupt:
                raise
            except Exception as e:
                log.warning(f"Unexpected error ({e}) - not stopping, continuing...")
                log.debug("Details:", exc_info=True)  # only in the file
                error_reports.report(e, VERSION)
                time.sleep(2)
    except KeyboardInterrupt:
        log.info(f"Stopped. This session: {session.summary()}")
        stop_flag["stop"] = True
        sys.exit(0)


def list_instances():
    r = subprocess.run([LDCONSOLE, "list2"], capture_output=True, text=True, timeout=15)
    print("LDPlayer instances (index, name):")
    for line in r.stdout.splitlines():
        parts = line.split(",")
        if len(parts) >= 2:
            print(f"  {parts[0]}  {parts[1]}")


def wait_for_enter(text):
    if sys.stdin and sys.stdin.isatty():  # keeps the window of run.bat open
        input(text)


def start(argv=None):
    args = settings.command_line(argv)
    if args.reports:
        error_reports.allow(args.reports == "on")
        print(f"Error reports are {args.reports}.")
        return
    use_settings(settings.load(args))
    if args.list:
        list_instances()
        return
    log_to_console()
    if args.pick:
        setup_device()
        print("Open your castle in the game, then click the heroes in the window.")
        points = pick_points.run(get_screenshot_image, TAP_POINTS_BASE)
        print(f"Saved {len(points)} points to config.json." if points else "Nothing was changed.")
        return
    error_reports.ask_once()
    main()


if __name__ == "__main__":
    try:
        start()
    except error_reports.SetupError as e:
        print(f"\n{e}")
        wait_for_enter("\nPress Enter to exit...")
        sys.exit(1)
    except Exception as e:
        import traceback
        traceback.print_exc()
        error_reports.report(e, VERSION, crash=True)
        wait_for_enter("\nAn error occurred (see above). Press Enter to exit...")
