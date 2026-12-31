"""Reads config.json and the command line before the bot starts."""
import argparse
import json
import os

from error_reports import SetupError

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")
WIDTH, HEIGHT = 1280, 720  # every point in config.json is for this screen size
KEYS = {"instance_name", "ldplayer_dir", "tap_points", "features", "diamond_hero_name", "diamond_hero_point",
        "smith_point", "smith_below_percent"}
FEATURES = {"smith": True, "chest": True, "diamond_game": True, "diamond_upgrade": True}

LDPLAYER_CANDIDATES = [
    r"C:\LDPlayer\LDPlayer9",
    r"C:\LDPlayer\LDPlayer14",
    r"D:\LDPlayer\LDPlayer9",
    r"D:\LDPlayer\LDPlayer14",
    r"C:\Program Files\LDPlayer\LDPlayer9",
    r"C:\Program Files (x86)\LDPlayer\LDPlayer9",
]


def command_line(argv=None):
    ap = argparse.ArgumentParser(description="Grow Castle auto-skill bot for LDPlayer")
    ap.add_argument("--instance", help="LDPlayer instance name (overrides config.json)")
    ap.add_argument("--ldplayer", help="LDPlayer install folder (overrides config.json)")
    ap.add_argument("--list", action="store_true", help="print LDPlayer instance names and exit")
    ap.add_argument("--pick", action="store_true", help="click the hero positions on a screenshot and save them to config.json")
    ap.add_argument("--reports", choices=["on", "off"], help="send error reports to the author (see PRIVACY.md), then exit")
    return ap.parse_args(argv)


def read_config(path=CONFIG_PATH):
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8-sig") as f:  # Notepad can put a BOM at the start
            return json.load(f)
    except json.JSONDecodeError as e:
        hint = " In a path every \\ must be written twice: C:\\\\LDPlayer\\\\LDPlayer9." if "escape" in e.msg else ""
        raise SetupError(f"config.json, line {e.lineno}: {e.msg}.{hint}") from None
    except UnicodeDecodeError:
        raise SetupError("config.json is not saved as UTF-8. In Notepad: Save as, Encoding: UTF-8.") from None


def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def check_point(name, p):
    if not (isinstance(p, list) and len(p) == 2 and all(_number(v) for v in p)):
        raise SetupError(f"config.json: {name} must be two numbers like [452, 364], not {json.dumps(p)}.")
    if not (0 <= p[0] < WIDTH and 0 <= p[1] < HEIGHT):
        raise SetupError(f"config.json: {name} is {p}, which is outside the {WIDTH}x{HEIGHT} screen.")


def check(cfg):
    """Stops with a clear message instead of tapping wrong places or failing later."""
    if not isinstance(cfg, dict):
        raise SetupError("config.json must start with { and end with }, see config.example.json.")
    unknown = [k for k in cfg if k not in KEYS and not k.startswith("_")]
    if unknown:
        raise SetupError(f"config.json: unknown setting \"{unknown[0]}\". Known: {', '.join(sorted(KEYS))}.")
    for key in ("instance_name", "ldplayer_dir", "diamond_hero_name"):
        if not isinstance(cfg.get(key, ""), str):
            raise SetupError(f"config.json: {key} must be text in quotes.")
    points = cfg.get("tap_points", [])
    if not isinstance(points, list):
        raise SetupError("config.json: tap_points must be a list like [[452, 364], [372, 364]].")
    for i, p in enumerate(points, 1):
        check_point(f"point {i} in tap_points", p)
    for key in ("diamond_hero_point", "smith_point"):
        if key in cfg:
            check_point(key, cfg[key])
    percent = cfg.get("smith_below_percent", 45)
    if not (_number(percent) and 1 <= percent <= 99):
        raise SetupError("config.json: smith_below_percent must be a number from 1 to 99.")
    features = cfg.get("features", {})
    if not isinstance(features, dict):
        raise SetupError("config.json: features must look like {\"chest\": true, \"smith\": false}.")
    for name, on in features.items():
        if name not in FEATURES:
            raise SetupError(f"config.json: unknown feature \"{name}\". Known: {', '.join(FEATURES)}.")
        if not isinstance(on, bool):
            raise SetupError(f"config.json: feature {name} must be true or false, without quotes.")
    return cfg


def load(args, path=CONFIG_PATH):
    """config.json with the command line on top of it."""
    cfg = check(read_config(path))
    if args.instance:
        cfg["instance_name"] = args.instance
    if args.ldplayer:
        cfg["ldplayer_dir"] = args.ldplayer
    return cfg


def find_ldplayer(configured=None):
    for d in ([configured] if configured else []) + LDPLAYER_CANDIDATES:
        if os.path.exists(os.path.join(d, "ldconsole.exe")):
            return d
    raise SetupError(
        "LDPlayer was not found. Set \"ldplayer_dir\" in config.json to the folder "
        "that contains ldconsole.exe and adb.exe (e.g. C:\\LDPlayer\\LDPlayer9)."
    )
