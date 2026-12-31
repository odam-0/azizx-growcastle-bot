"""Reads config.json and the command line before the bot starts."""
import argparse
import json
import os

from error_reports import SetupError

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "config.json")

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
    ap.add_argument("--reports", choices=["on", "off"], help="send error reports to the author (see PRIVACY.md), then exit")
    return ap.parse_args(argv)


def read_config(path=CONFIG_PATH):
    if not os.path.exists(path):
        return {}
    with open(path, encoding="utf-8-sig") as f:  # Notepad can put a BOM at the start
        return json.load(f)


def load(args, path=CONFIG_PATH):
    """config.json with the command line on top of it."""
    cfg = read_config(path)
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
