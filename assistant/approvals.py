import time

from assistant import memory, registry

LEGACY_ORDER = [
    "pending_response_feedback_clear", "pending_memory_result_delete", "pending_website_open",
    "pending_file_open", "pending_folder_open", "pending_clipboard_copy", "pending_project_open",
    "pending_app_launch", "pending_llm_command", "pending_confirmation",
]

def _yes_no(title, detail="", yes="Yes", danger=False, expires_in=None):
    return {"title": title, "detail": detail, "typed": False, "expires_in": expires_in,
            "actions": [{"label": yes, "command": "yes", "style": "danger" if danger else "primary"},
                        {"label": "No", "command": "no", "style": "ghost"}]}
    

def _found_app(v):
    from assistant import app_finder
    left = app_finder.PENDING_TTL - (time.time() - v.get("at", 0))
    if left <= 0:
        return {
            "title": f"The offer to open {v['name']} expired", "detail": "", "typed": False,
            "expires_in": None, "actions": [{"label": "Dismiss", "command": "no", "style": "ghost"}]
        }
        
    if v.get("strict"):
        return {
            "title": f"Allow opening {v['name']}?",
            "detail": f"{v['path']}\nThis location needs a typed approval, not a plain yes.",
            "typed": True, "expires_in": int(left),
            "actions": [{"label": f"Allow opening {v['name']}", "command": f"allow opening {v['name']}",
                        "style": "danger"},
                        {"label": "Cancel", "command": "no", "style": "ghost"}]
        }
        
    actions = [{"label": "Yes", "command": "yes", "style": "primary"}]
    if v.get("tier") in ("trusted", "standard"):
        actions.append({"label": "Open and add to my apps", "command": f"open and register {v['name']}", "style": "default"})
    actions.append({"label": "No", "command": "no", "style": "ghost"})
    return {"title": f"Open {v['name']}?", "detail": v["path"], "typed": False,
            "expires_in": int(left), "actions": actions}

DESCRIBE = {
    "pending_found_app": _found_app,
    "pending_path_open": lambda v: _yes_no(f"Open {v['name']}?", v["path"]),
    "pending_name": lambda v: _yes_no(f"Call you {v['name']}?", "Saved to your profile."),
    "pending_add_app": lambda v: _yes_no(f"Register {v['name']} and allow launching it?", v["path"]),
    "pending_forget_session": lambda v: _yes_no(f"Forget conversation #{v['id']}?",
                                               "Erases its turns, summary and embeddings.", "Forget it", True),
    "pending_app_launch": lambda v: _yes_no(f"Open {v['app_name']}?", v["command"]),
    "pending_website_open": lambda v: _yes_no(f"Open {v['name']}?", v["url"]),
    "pending_file_open": lambda v: _yes_no(f"Open {v['filename']} in Notepad?", v["folder_name"]),
    "pending_folder_open": lambda v: _yes_no(f"Open folder {v['folder_name']}?"),
    "pending_clipboard_copy": lambda v: _yes_no("Copy this text to the clipboard?", v["text"][:200]),
    "pending_project_open": lambda v: _yes_no(f"Open project {v['name']}?", v["path"]),
    "pending_response_feedback_clear": lambda v: _yes_no("Clear all response feedback?", "", "Clear it", True),
    "pending_memory_result_delete": lambda v: _yes_no(f"Delete saved memory result {v['index']}?", "", "Delete it", True),
    "pending_llm_command": lambda v: _yes_no(f"Run: {v}?", "Suggested by the assistant. It only runs if you agree."),
    "pending_confirmation": lambda v: _yes_no(f"Run this as '{v['analysis']['intent']}'?", v["user_input"]),
}

def _generic(key):
    return _yes_no("Waiting for your answer", key.replace("pending_", "").replace("_", " "))


def current():
    keys, seen = [], set()
    for key in [*registry.pending_keys(), *LEGACY_ORDER]:
        if key not in seen:
            seen.add(key)
            keys.append(key)
    items = []
    for key in keys:
        value = memory.get_state_value(key)
        if not value:
            continue
        try:
            item = DESCRIBE[key](value) if  key in DESCRIBE else _generic(key)
        except Exception:
            item = _generic(key)
            
        items.append({"key": key, **item})
    return items