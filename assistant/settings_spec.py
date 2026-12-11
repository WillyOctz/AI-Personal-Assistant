from assistant import memory

SPEC = {
    "confirm_path_open":     ("Confirmations", "bool", False, None, "Ask before opening a pinned file/folder"),
    "confirm_project_open":  ("Confirmations", "bool", True,  None, "Ask before opening a project"),
    "confirm_app_launching": ("Confirmations", "bool", True,  None, "Ask before launching a registered app"),
    "hotkey_opens_search": ("Window", "bool", False, None, "Ctrl+Alt+Space opens the search box right away"),
    "index_enabled":  ("Indexing", "bool", True, None, "Scan registered folders in the background"),
    "index_content":  ("Indexing", "bool", True, None, "Read file contents for text search"),
    "index_vectors":  ("Indexing", "bool", True, None, "Embed files for 'similar' search"),
    "recap_llm":      ("Voice", "bool", True, None, "Let the LLM word the daily recap"),
    "verbosity":      ("Voice", "choice", "normal", ("minimal", "normal", "chatty"), "How talkative I am"),
    # conversation memory (Part 2)
    "summarize_sessions":  ("Conversation memory", "bool", True,  None, "Summarise finished conversations automatically"),
    "summary_use_llm":     ("Conversation memory", "bool", True,  None, "Let Gemini/Groq write summaries (else local extract)"),
    "recall_llm_answer":   ("Conversation memory", "bool", False, None, "Let the LLM phrase 'what did we decide' answers"),
    "session_gap_minutes": ("Conversation memory", "int", 30,  (5, 480),   "Idle minutes that end a conversation"),
    "convo_keep_turns":    ("Conversation memory", "int", 300, (50, 5000), "Newest turns that are never archived"),
    "convo_archive_days":  ("Conversation memory", "int", 14,  (1, 365),   "Archive summarised turns older than this"),
    "convo_delete_days":   ("Conversation memory", "int", 90,  (7, 3650),  "Delete archived turns older than this"),
    "history_keep_days":   ("Conversation memory", "int", 90,  (7, 3650),  "Keep the action history this long"),
    "app_search_enabled":   ("Apps", "bool", True,  None, "Search this PC for programs I don't have registered"),
    "app_search_protected": ("Apps", "bool", True,  None, "Also offer programs in Windows/system places (typed approval)"),
    "app_index_hours":      ("Apps", "int",  24, (1, 168), "Hours between background scans for programs"),
    "app_search_semantic":   ("Apps", "bool", True, None, "Use meaning-based matching for vague program names"),
    "app_pick_auto":         ("Apps", "int", 85, (50, 100), "Confidence needed to offer one program without a list"),
    "app_pick_min":          ("Apps", "int", 55, (20, 95), "Lowest confidence worth showing in the list"),
    "app_search_strict_all": ("Apps", "bool", False, None, "Require typed approval for every program found by search, even in Program Files"),
    "startup_apps_enabled":  ("Startup", "bool", True, None, "Launch my startup apps after Windows starts"),
    "startup_delay_seconds": ("Startup", "int", 20, (0, 300), "Wait this long after Windows starts (Skip is offered)"),
    "startup_gap_seconds":   ("Startup", "int", 3, (0, 60), "Pause between launching two apps"),
    "startup_window_minutes": ("Startup", "int", 10, (1, 120), "Only auto-run within this long after boot, unless Windows started Nebula"),
    "mail_enabled":          ("Mail", "bool", False, None, "Check my Gmail inbox in the background"),
    "mail_poll_minutes":     ("Mail", "int", 5, (1, 60), "Minutes between mail checks"),
    "mail_primary_only":     ("Mail", "bool", True, None, "Only the Primary tab (skip Promotions and Social)"),
    "mail_toast_details":    ("Mail", "bool", False, None, "Show sender and subject in Windows notifications (they may appear on your lock screen)"),
}

def get(key):
    return memory.get_setting(key, SPEC[key][2])