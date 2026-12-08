import threading

BRAIN_LOCK = threading.RLock()
ui_state = {"visible": True}
hooks = {}

def attended():
    """True only when the app is shown not minimized"""
    return bool(ui_state["visible"] and ui_state["page_visible"] and ui_state["focused"])

