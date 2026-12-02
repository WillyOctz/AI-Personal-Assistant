import json
import re
from pathlib import Path

from assistant import intents, registry

OVERLAY_FILE = Path("datasets/command_catalog.json")
PLACEHOLDER = re.compile(r"\{(\w+)\}")

CATEGORIES = [
    {"id": "reminders", "title": "Reminders"},
    {"id": "focus", "title": "Focus & work"},
    {"id": "files", "title": "Files & folders"},
    {"id": "apps", "title": "Apps & websites"},
    {"id": "memory", "title": "Notes & memory"},
    {"id": "chat", "title": "Conversation"},
    {"id": "settings", "title": "Settings & companion"},
    {"id": "developer", "title": "Developer tools"},
    {"id": "more", "title": "More"},
]
# Matching is on whole words of the intent name, so "pending" never matches "pin".
RULES = [
    ("developer", {"debug", "dataset", "evaluate", "teach", "llm", "audit", "phrases", "model"}),
    ("focus", {"focus", "work"}),
    ("reminders", {"reminder", "reminders", "notification", "notifications", "snooze", "upcoming",
                   "overdue", "briefing", "task", "due"}),
    ("files", {"file", "files", "folder", "folders", "project", "projects", "pin", "pins", "locate",
               "index", "reindex", "reveal", "path", "editor", "doc", "copy", "shortcuts"}),
    ("apps", {"app", "apps", "website", "websites", "web", "automation", "program", "opening"}),
    ("settings", {"setting", "settings", "companion", "handoff", "activity", "nudges"}),
    ("memory", {"note", "notes", "memory", "summary", "summaries", "archive", "recall", "profile", "entity",
                "entities", "decision", "semantic", "history", "conversation", "convo", "name", "fact",
                "prune", "cache"}),
    ("chat", {"chat", "feedback", "greeting", "help", "identity", "statement", "time"}),
]
DESTRUCTIVE = {"delete", "remove", "clear", "forget", "prune", "cleanup", "restore", "unregister",
               "reset", "repair", "resolve"}
OPENS = {"open", "launch", "reveal", "copy", "play"}

_cache = {"sig": None, "data": None}


def _tokens(intent):
    return set(intent.split("_"))

def _category(intent):
    toks = _tokens(intent)
    return next((cat for cat, words in RULES if toks & words), "more")

def _risk(intent):
    toks = _tokens(intent)
    return "destructive" if toks & DESTRUCTIVE else "opens" if toks & OPENS else "safe"

def _title(intent):
    return intent.replace("_", " ").capitalize()

def _split_help(text):
    head, sep, tail = (text or "").partition(": ")
    return (head.strip(), tail.strip()) if sep else ((text or "").strip(), "")

def _fields(template, given, example=""):
    given = given or {}
    keys = list(dict.fromkeys(PLACEHOLDER.findall(template) + list(given)))
    out = []
    for key in keys:
        spec = given.get(key, {})
        spec = {"label": spec} if isinstance(spec, str) else spec
        out.append({"key": key,
                    "label": spec.get("label") or key.replace("_", " ").capitalize(),
                    "placeholder": spec.get("placeholder") or (example if key == "value" else ""),
                    "optional": bool(spec.get("optional")),
                    "sample": spec.get("sample", "")})
    return out

def _overlay():
    try:
        raw = json.loads(OVERLAY_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in raw.items() if not k.startswith("_") and isinstance(v, dict)}

def _base(patterns, prefixes, help_text="", dev=False, source="legacy"):
    head, example = _split_help(help_text)
    examples = ([example] if example else []) + [p for p in list(patterns)[:2] if p != example]
    template = patterns[0] if patterns else (prefixes[0] + "{value}" if prefixes else example)
    return {"title": head, "examples": examples, "template": template, "example": example,
            "dev": dev, "source": source}

def _entry(intent, base, over):
    category = over.get("category") or ("developer" if base.get("dev") else _category(intent))
    template = over.get("template", base.get("template", ""))
    entry = {
        "id": intent,
        "title": over.get("title") or base.get("title") or _title(intent),
        "description": over.get("description", ""),
        "category": category,
        "risk": over.get("risk") or _risk(intent),
        "dev": category == "developer",
        "source": base.get("source", "overlay"),
        "curated": bool(over),
        "template": template,
        "examples": over.get("examples") or base.get("examples", []),
        "fields": _fields(template, over.get("fields"), base.get("example", "")),
    }
    for key in ("api", "routing"):
        if key in over:
            entry[key] = over[key]
    return entry

def build():
    overlay, out = _overlay(), {}
    for c in registry.COMMANDS.values():
        base = _base(c.patterns, c.prefixes, c.help, c.dev, "registry")
        out[c.intent] = _entry(c.intent, base, overlay.get(c.intent, {}))
    for intent in sorted(intents.VALID_INTENTS - set(registry.COMMANDS)):
        patterns = intents.INTENT_PATTERNS.get(intent, [])
        prefixes = intents.INTENT_PREFIXES.get(intent, [])
        over = overlay.get(intent, {})
        if over.get("hide") or not (patterns or prefixes or over):
            continue
        out[intent] = _entry(intent, _base(patterns, prefixes), over)
    for intent, over in overlay.items():                     
        if intent not in out and not over.get("hide"):
            out[intent] = _entry(intent, {"source": "overlay"}, over)
    commands = [c for c in out.values() if c["template"] or c.get("api")]
    commands.sort(key=lambda c: (c["category"], c["title"].lower()))
    return {"categories": CATEGORIES, "commands": commands}

def get():
    try:
        stamp = OVERLAY_FILE.stat().st_mtime_ns
    except OSError:
        stamp = 0
    sig = (len(registry.COMMANDS), len(intents.VALID_INTENTS), stamp)
    if _cache["sig"] != sig:
        _cache.update(sig=sig, data=build())
    return _cache["data"]