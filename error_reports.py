"""Error reports to the author. Nothing is sent before the user has said yes; what a report contains is in PRIVACY.md.

The answer is kept in reports.txt next to the script ("on" or "off").
"""
import getpass
import json
import os
import platform
import re
import socket
import subprocess
import sys
import threading
import traceback
import urllib.error
import urllib.request

URL = "https://azizx-bugs.pages.dev/report"
CHOICE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reports.txt")
MOST = 5  # different errors in one run
_seen = set()


class SetupError(RuntimeError):
    """Something the user has to set up. Not an error of the program, so it is never reported."""


def allowed():
    """True, False, or None when the user has not been asked yet."""
    try:
        with open(CHOICE_PATH, encoding="utf-8") as f:
            return f.read().strip() == "on"
    except OSError:
        return None


def allow(yes):
    with open(CHOICE_PATH, "w", encoding="utf-8") as f:
        f.write("on" if yes else "off")


def ask_once():
    if allowed() is not None or not sys.stdin or not sys.stdin.isatty():
        return
    print("Send a report to the author when an error happens?")
    print("  Sent: the error, where in the script it was, versions of the bot, Windows and Python.")
    print("  Not sent: your name, files, game account, config.json, screenshots.")
    print("  Details: PRIVACY.md. Terms of use: TERMS.md. Change it later with --reports on / --reports off.")
    allow(input("Type y for yes, anything else for no: ").strip().lower() in ("y", "yes", "ha"))
    print()


def clean(text):
    """Takes out paths, names in quotes, addresses and the names of user and computer."""
    text = re.sub(r"\"[^\"\r\n]*\"|(?<!\w)b?'[^'\r\n]*'", "<...>", str(text))
    text = re.sub(r"(?:[A-Za-z]:|\\\\[^\s\\]+)[\\/][^\r\n:*?\"<>|]*", "<path>", text)
    text = re.sub(r"https?://\S+", "<link>", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<email>", text)
    text = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "<ip>", text)
    for find in (getpass.getuser, socket.gethostname):
        try:
            name = find()
        except Exception:
            continue
        if len(name) > 2:
            text = re.sub(re.escape(name), "<name>", text, flags=re.IGNORECASE)
    return text


def body(error, version, crash):
    frames = traceback.extract_tb(error.__traceback__)[::-1]
    return {
        "app": "growcastle-bot",
        "version": version,
        "system": f"Windows {platform.version()}, Python {platform.python_version()}",
        "crash": crash,
        "error": f"{type(error).__name__}: {clean(error)}"[:500],
        "stack": "\n".join(f"at {f.name} ({os.path.basename(f.filename)}:{f.lineno})" for f in frames)[:1800],
    }


def _post(data):
    try:
        request = urllib.request.Request(URL, json.dumps(data).encode("utf-8"),
                                         {"Content-Type": "application/json", "User-Agent": "growcastle-bot"})
        urllib.request.urlopen(request, timeout=30).close()
    except (OSError, ValueError):
        pass  # offline: the bot must not suffer from it


def report(error, version, crash=False):
    if allowed() is not True or isinstance(error, (SetupError, subprocess.TimeoutExpired, urllib.error.URLError)):
        return
    try:
        data = body(error, version, crash)
        key = (data["error"], data["stack"])
        if key in _seen or len(_seen) >= MOST:
            return
        _seen.add(key)
        sender = threading.Thread(target=_post, args=(data,), daemon=True)
        sender.start()
        if crash:
            sender.join(5)  # the program is about to end
    except Exception:
        pass
