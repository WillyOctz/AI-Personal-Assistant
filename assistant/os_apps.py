import json
import logging
import os
import re
import subprocess
import threading
import time
import winreg

from assistant import memory
from assistant.database import get_connection

log = logging.getLogger("nebula.osapps")

SKIP = ("uninstall", "readme", "help", "manual", "documentation", "license", "release notes", "changelog", "website")
BLOCK = re.compile(r"\b(powershell|command prompt|cmd|registry editor|regedit|windows terminal)\b")
PS = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json -Compress"

_ready = False
_lock = threading.Lock()
_cache = {"rows": None, "listed": set()}


def _init():
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        conn = get_connection()
        try:
            conn.execute("""CREATE TABLE IF NOT EXISTS os_apps (
                key TEXT PRIMARY KEY, source TEXT NOT NULL, name TEXT NOT NULL,
                target TEXT NOT NULL, seen REAL NOT NULL)""")
            conn.commit()
        finally:
            conn.close()
        _ready = True


def start_apps(timeout=30):
    """What Windows Start search shows: classic programs AND Microsoft Store apps."""
    try:
        done = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", PS],
                              capture_output=True, timeout=timeout,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        data = json.loads(done.stdout.decode("utf-8-sig", "ignore") or "[]")
    except Exception:
        log.warning("Get-StartApps failed", exc_info=True)
        return []
    data = data if isinstance(data, list) else [data]          # one app comes back as a bare object
    return [{"name": d["Name"], "id": d["AppID"]} for d in data if d.get("Name") and d.get("AppID")]


def uninstall_entries():
    """(display name, exe path) for installed programs whose DisplayIcon is a real .exe."""
    out = []
    for hive, sub in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                      (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")):
        try:
            root = winreg.OpenKey(hive, sub)
        except OSError:
            continue
        for i in range(winreg.QueryInfoKey(root)[0]):
            try:
                with winreg.OpenKey(root, winreg.EnumKey(root, i)) as key:
                    name = winreg.QueryValueEx(key, "DisplayName")[0]
                    icon = (winreg.QueryValueEx(key, "DisplayIcon")[0] or "").split(",")[0].strip('"')
            except OSError:
                continue
            if icon.lower().endswith(".exe"):
                out.append((name, os.path.expandvars(icon)))
    return out


def _keep(name):
    low = name.lower()
    return not any(w in low for w in SKIP) and not BLOCK.search(low)


def refresh():
    _init()
    started = time.time()
    got = {"start": [(a["id"], a["name"]) for a in start_apps() if _keep(a["name"])],
           "uninstall": [(exe, n) for n, exe in uninstall_entries() if _keep(n) and os.path.isfile(exe)]}
    conn = get_connection()
    try:
        for source, items in got.items():
            if not items:                                      # a failed read must not erase the last good list
                continue
            conn.executemany("INSERT OR REPLACE INTO os_apps (key, source, name, target, seen) VALUES (?,?,?,?,?)",
                             [(f"{source}|{t}", source, n.lower(), t, started) for t, n in items])
            conn.execute("DELETE FROM os_apps WHERE source = ? AND seen < ?", (source, started))
        conn.commit()
    finally:
        conn.close()
    memory.set_state_value("os_apps_at", time.time())
    _cache["rows"] = None
    return {k: len(v) for k, v in got.items()}


def stale(hours):
    return time.time() - (memory.get_state_value("os_apps_at") or 0) > hours * 3600


def launch_path(row):
    return "shell:AppsFolder\\" + row["target"] if row["source"] == "start" else row["target"]


def rows():
    if _cache["rows"] is None:
        _init()
        conn = get_connection()
        try:
            _cache["rows"] = [dict(r) for r in conn.execute("SELECT source, name, target FROM os_apps")]
        finally:
            conn.close()
        _cache["listed"] = {launch_path(r).lower() for r in _cache["rows"] if r["source"] == "start"}
    return _cache["rows"]


def is_listed(path):
    """Re-check right before launching a shell: path: is it still in the Start list?"""
    rows()
    return path.lower() in _cache["listed"]