import logging
import os
import threading
import time

import psutil

from assistant import app_finder, apps, events, memory, settings_spec as S, tools, toasts
from assistant.runtime import BRAIN_LOCK, attended

log = logging.getLogger("nebula.startup")

KEY, BOOT_KEY = "startup_apps", "startup_apps_boot"
_skip = threading.Event()
_run_lock = threading.Lock()
status = {"running": False}
SKIP_ACTION = {"label": "Skip this time", "type": "command", "command": "skip startup apps", "style": "primary"}

def configured():
    return [n for n in (memory.get_state_value(KEY) or []) if isinstance(n, str)]

def blocked_reason(entry):
    target, _ = tools.split_command(entry["command"])
    if target.lower().startswith("shell:"):
        return None
    if tools._URI.match(target):
        return "I only auto-start programs, not links."
    resolved = tools.resolve_executable(target) or target
    stem = os.path.splitext(os.path.basename(resolved))[0].lower()
    if stem in app_finder.BLOCKED_STEMS:
        return f"'{stem}' is a system tool, so I never auto-start it."
    return None

def add(name):
    entry = memory.get_app_registry_entry(memory.resolve_app_alias(name))
    if not entry:
        return False, f"I don't have an app called '{name}' registered. Register it, or open it once and use 'Add to my apps'."
    if not entry.get("allowed"):
        return False, f"{entry['name']} isn't allowed to launch yet. Say: allow app {entry['name']}"
    why = blocked_reason(entry)
    if why:
        return False, why
    names = configured()
    if entry["name"] in names:
        return True, f"{entry['name']} already starts with Nebula."
    memory.set_state_value(KEY, names + [entry["name"]])
    return True, f"{entry['name']} will start after Windows starts and Nebula is up."

def remove(name):
    clean = memory.resolve_app_alias(name)
    names = configured()
    if clean not in names:
        return False, f"{name} isn't on the startup list."
    memory.set_state_value(KEY, [n for n in names if n != clean])
    return True, f"{clean} no longer starts automatically."

def plan():
    ready, skipped = [], []
    registry = memory.get_app_registry()
    for name in configured():
        entry = registry.get(name)
        if not entry:
            skipped.append((name, "no longer registered"))
        elif not entry.get("allowed"):
            skipped.append((name, "not allowed to launch"))
        elif blocked_reason(entry):
            skipped.append((name, blocked_reason(entry)))
        else:
            ready.append((name, entry))
    return ready, skipped

def should_run(boot_ts, now, last_boot, background, window_minutes):
    if last_boot and abs(float(last_boot) - boot_ts) < 120:
        return False
    return bool(background) or (now - boot_ts) <= window_minutes * 60

def _tell(text, actions=(), buttons=()):
    events.publish("notify", {"text": text, "actions": list(actions), "source": "startup"})
    if not attended():
        toasts.info_toast("Nebula", text, buttons)
        
def skip():
    if not status["running"]:
        return "Nothing is starting right now."
    _skip.set()
    return "Okay, I'll skip the startup apps this time."

def run(manual=False):
    if not _run_lock.acquire(blocking=False):
        return
    try:
        status["running"] = True
        _skip.clear()
        ready, skipped = plan()
        if not memory.get_setting("real_app_launching", False):
            _tell("I have startup apps, but app launching is off. Say 'enable app launching' to let me start them.")
            return
        if not ready:
            if skipped:
                _tell("Startup apps skipped: " + "; ".join(f"{n} ({w})" for n, w in skipped))
            return
        delay = 0 if manual else S.get("startup_delay_seconds")
        names = ", ".join(n for n, _ in ready)
        if delay:
            _tell(f"Starting {names} in {delay} seconds.", [SKIP_ACTION], [("Skip", {"a": "skipstartup"})])
            for _ in range(delay):
                if _skip.wait(1):
                    break
        if _skip.is_set():
            _tell("Startup apps skipped.")
            return 
        started, failed = [], []
        for name, entry in ready:
            if _skip.is_set():
                break
            result = tools.open_registered_app(name, entry, True)
            with BRAIN_LOCK:
                apps.log_app_launch(name, entry["command"], result)
            (started if result.startswith("Opening") else failed).append(name if result.startswith("Opening") else f"{name} ({result.splitlines()[0][:60]})")
            if S.get("startup_gap_seconds"):
                _skip.wait(S.get("startup_gap_seconds"))
        parts = []
        if started:
            parts.append("Started " + ", ".join(started) + ".")
        if failed:
            parts.append("Could not start " + "; ".join(failed) + ".")
        if skipped:
            parts.append("Skipped " + ", ".join(n for n, _ in skipped) + ".")
        if parts:
            _tell(" ".join(parts))
    except Exception:
        log.exception("startup apps failed")
    finally:
        status["running"] = False
        _run_lock.release()
        
def _boot_check(background):
    time.sleep(6)                                   
    try:
        if not S.get("startup_apps_enabled") or not configured():
            return
        boot = psutil.boot_time()
        if not should_run(boot, time.time(), memory.get_state_value(BOOT_KEY), background, S.get("startup_window_minutes")):
            return
        memory.set_state_value(BOOT_KEY, boot)             # marked first: skipping or crashing never repeats it this boot
        run(manual=False)
    except Exception:
        log.exception("startup check failed")


def start(background=False):
    threading.Thread(target=_boot_check, args=(background,), daemon=True, name="startup-apps").start()