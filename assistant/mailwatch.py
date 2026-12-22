import email
import imaplib
import logging
import re
import threading
import time
from datetime import date
from email import policy
from email.utils import parseaddr, parsedate_to_datetime

from assistant import events, memory, settings_spec as S
from urllib.parse import quote
from assistant import events, mail_rules, memory, settings_spec as S

try:
    import keyring
except Exception:
    keyring = None
    
log = logging.getLogger("nebula.mail")
SERVICE, HOST, PORT = "Nebula-mail", "imap.gmail.com", 993
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MAX_ITEMS = 30
_UID = re.compile(rb"UID (\d+)")
_FLAGS = re.compile(rb"FLAGS \(([^)]*)\)")
OPEN_MAIL = {"label": "Open Mail", "type": "view", "value": "mail", "style": "primary"}
_THRID = re.compile(rb"X-GM-THRID (\d+)")
_LABELS = re.compile(rb'X-GM-LABELS \(((?:[^()"]|"[^"]*")*)\)')
_LABEL_TOKEN = re.compile(r'"([^"]*)"|(\S+)')

_check_lock = threading.Lock()
_stop, _wake = threading.Event(), threading.Event()
_thread = None
_session = {"seen": set(), "first": True}
_latest = {"connected": False, "address": "", "items": [], "unread": 0, "checked_at": None, "error": None}

def _clean(text, n):
    text = re.sub(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", " ", str(text or ""))
    return " ".join(text.split())[:n]


def imap_date(d):
    return f"{d.day:02d}-{MONTHS[d.month - 1]}-{d.year}"

def parse_labels(raw):
    out = []
    for quoted, bare in _LABEL_TOKEN.findall(raw.decode("utf-8", "ignore")):
        label = (quoted or bare).lstrip("\\").lower()
        if label:
            out.append(label)
    return out

def parse_fetch(parts, uidvalidity="0"):
    items = []
    for part in parts:
        if not isinstance(part, tuple) or len(part) < 2:
            continue
        meta, raw = part[0], part[1]
        m = _UID.search(meta)
        if not m:
            continue
        flags = _FLAGS.search(meta)
        seen = b"\\Seen" in (flags.group(1) if flags else b"")
        thr, lab = _THRID.search(meta), _LABELS.search(meta)
        try:
            msg = email.message_from_bytes(raw, policy=policy.default)
            name, addr = parseaddr(str(msg.get("From", "")))
            subject = _clean(msg.get("Subject", ""), 120) or "(no subject)"
            try:
                when = parsedate_to_datetime(str(msg.get("Date"))).astimezone()
                stamp = when.strftime("%H:%M") if when.date() == date.today() else when.strftime("%b %d %H:%M")
            except Exception:
                stamp = ""
        except Exception:
            continue
        uid = m.group(1).decode()
        items.append({"key": f"{uidvalidity}:{uid}", "uid": int(uid), "from": _clean(name or addr, 60) or "(unknown)",
                      "addr": _clean(addr, 120).lower(), "subject": subject, "when": stamp, "unread": not seen,
                      "thrid": thr.group(1).decode() if thr else None,
                      "labels": parse_labels(lab.group(1)) if lab else []})
    items.sort(key=lambda i: -i["uid"])
    return items

def _open(address, password):
    conn = imaplib.IMAP4_SSL(HOST, PORT, timeout=15)
    conn.login(address, password)
    return conn

def _explain(err):
    text = str(err).upper()
    if "AUTHENTICATIONFAILED" in text or "INVALID CREDENTIALS" in text:
        return "Google refused that login. Use an App password (not your normal password) and check that 2-Step Verification is on."
    if isinstance(err, OSError):
        return "I couldn't reach Gmail. Check your internet connection."
    return "Gmail returned an error. Try again later."

def _find(key):
    return next((i for i in _latest["items"] if i["key"] == key), None)

def open_url(key):
    item = _find(key)
    if not item:
        return None
    base = f"https://mail.google.com/mail/?authuser={quote(_latest['address'], safe='@')}"
    thread = item.get("thrid") 
    return f"{base}#all/{int(thread):x}" if thread and thread.isdigit() else f"{base}#inbox"

def open_in_browser(key):
    if not memory.get_setting("real_website_opening", False):
        return {"ok": False, "error": "Website opening is off. Say: enable website opening"}
    url = open_url(key)
    if not url:
        return {"ok": False, "error": "That message is no longer in my list. Press Check now."}
    from assistant import tools
    result = tools.open_website_url("Gmail", url)
    return {"ok": result.startswith("Opening"), "error": None if result.startswith("Opening") else result}

def mark_read(key):
    if not S.get("mail_allow_write"):
        return {"ok": False, "error": "Marking mail as read is off. Turn it on with: set setting mail_allow_write on"}
    item = _find(key)
    validity, _, uid = key.partition(":")
    if not item or not uid.isdigit():
        return {"ok": False, "error": "That message is no longer in my list. Press Check now."}
    with _check_lock:
        try:
            conn = _login()
        except Exception as err:
            return {"ok": False, "error": _explain(err)}
        try:
            conn.select("INBOX")                                        # writable, but only this one flag is ever set
            try:
                current = conn.response("UIDVALIDITY")[1][0].decode()
            except Exception:
                current = "0"
            if current != validity:                                     # UIDs may now point at different messages
                return {"ok": False, "error": "Your mailbox was re-indexed. Press Check now and try again."}
            typ, _ = conn.uid("STORE", uid, "+FLAGS", "(\\Seen)")
            if typ != "OK":
                return {"ok": False, "error": "Gmail refused the change."}
        except Exception as err:
            log.warning("mark read failed: %s", type(err).__name__)
            return {"ok": False, "error": _explain(err)}
        finally:
            try:
                conn.logout()
            except Exception:
                pass
    item["unread"] = False
    _latest["unread"] = sum(1 for i in _latest["items"] if i["unread"])
    events.publish("mail_changed", {})
    return {"ok": True, "error": None}

def rule_from(key, action):
    item = _find(key)
    if not item or not item.get("addr"):
        return {"ok": False, "error": "That message is no longer in my list."}
    ok, msg = mail_rules.add(action, "sender", item["addr"])
    return {"ok": ok, "error": None if ok else msg}

def _search(conn, primary_only):
    if primary_only:
        typ, data = conn.uid("SEARCH", "X-GM-RAW", '"category:primary newer_than:1d"')
        if typ == "OK":
            return data[0].split()
    typ, data = conn.uid("SEARCH", None, "SINCE", imap_date(date.today()))
    return data[0].split() if typ == "OK" else []

def _fetch(conn, primary_only):
    conn.select("INBOX", readonly=True)
    try:
        uidvalidity = conn.response("UIDVALIDITY")[1][0].decode()
    except Exception:
        uidvalidity = "0"
    uids = _search(conn, primary_only)[-MAX_ITEMS:]
    if not uids:
        return []
    typ, parts = conn.uid("FETCH", b",".join(uids).decode(), "(FLAGS X-GM-THRID X-GM-LABELS BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])")
    return parse_fetch(parts, uidvalidity) if typ == "OK" else []

def _login():
    address = memory.get_state_value("mail_address")
    if not address or keyring is None:
        raise ValueError("not connected")
    password = keyring.get_password(SERVICE, address)
    if not password:
        raise ValueError("no saved password")
    return _open(address, password)

def snapshot():
    rules = mail_rules.load()
    items = [{"key": i["key"], "from": i["from"], "subject": i["subject"], "when": i["when"],
              "unread": i["unread"], "rule": mail_rules.classify(i, rules)} for i in _latest["items"]]
    base = {k: v for k, v in _latest.items() if k != "items"}
    return {**base, "items": items, "write": S.get("mail_allow_write")}

def _quiet():
    from assistant.notifier import _quiet_now
    return memory.get_setting("notifications_paused", False) or _quiet_now()

def _tell(text):
    events.publish("notify", {"text": text, "actions": [OPEN_MAIL], "source": "mail"})
    from assistant.runtime import attended
    if not attended():
        from assistant import toasts
        toasts.info_toast("Nebula", text, [])
        
def check():
    if keyring is None:
        _latest.update(error="The 'keyring' package is not installed.")
        return snapshot()
    with _check_lock:
        address = memory.get_state_value("mail_address")
        if not address:
            _latest.update(connected=False, error=None)
            return snapshot()
        try:
            conn = _login()
            try:
                items = _fetch(conn, S.get("mail_primary_only"))
            finally:
                try:
                    conn.logout()
                except Exception:
                    pass
        except Exception as err:
            log.warning("mail check failed: %s", type(err).__name__)       # never log message text or the password
            _latest.update(connected=True, address=address, error=_explain(err))
            return snapshot()

        rules, default_on = mail_rules.load(), S.get("mail_notify_default")
        unread = [i for i in items if i["unread"]]
        loud = [i for i in unread
                if (r := mail_rules.classify(i, rules)) == "vip" or (r is None and default_on)]
        fresh = [i for i in loud if i["key"] not in _session["seen"]]
        _session["seen"].update(i["key"] for i in unread)             # muted ones count as seen: changing a rule never floods you
        _latest.update(connected=True, address=address, items=items, unread=len(unread), error=None, checked_at=time.time())

        if not _quiet():
            detail = ""
            if S.get("mail_toast_details") and fresh:
                detail = "\n" + "\n".join(f"{i['from']}: {i['subject']}" for i in fresh[:3])
            hidden = len(unread) - len(loud)
            note = f" ({hidden} muted)" if hidden else ""
            if _session["first"] and loud:
                _tell(f"Mail: {len(loud)} unread in the last 24 hours{note}.{detail}")
            elif not _session["first"] and fresh:
                _tell(f"{len(fresh)} new email{'s' if len(fresh) != 1 else ''}.{detail}")
        _session["first"] = False
        events.publish("mail_changed", {})
        return snapshot()
    
def connect(address, password):
    if keyring is None:
        return {"ok": False, "error": "Install the 'keyring' package first: pip install keyring"}
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", address or "") or len(password) < 8:
        return {"ok": False, "error": "Enter your Gmail address and the App password."}
    
    try:
        conn = _open(address, password)
        conn.logout()
    except Exception as err:
        return {"ok": False, "error": _explain(err)}
    
    try:
        keyring.set_password(SERVICE, address, password)
    except Exception:
        return {"ok": False, "error": "I couldn't save the password to Windows Credential Manager."}
    
    memory.set_state_value("mail_address", address)
    memory.set_setting("mail_enabled", True)
    _session.update(seen=set(), first=True)
    _wake.set()
    return {"ok": True}

def disconnect():
    address = memory.get_state_value("mail_address")
    if address and keyring is not None:
        try:
            keyring.delete_password(SERVICE, address)
        except Exception:
            pass
    memory.clear_state_value("mail_address")
    memory.set_setting("mail_enabled", False)
    _session.update(seen=set(), first=True)
    _latest.update(connected=False, address="", items=[], unread=0, checked_at=None, error=None)
    
def _loop():
    _stop.wait(12)
    while not _stop.is_set():
        wait = S.get("mail_poll_minutes") * 60
        try:
            if S.get("mail_enabled") and memory.get_state_value("mail_address"):
                check()
                if _latest["error"]:
                    wait = max(wait, 600)
        except Exception:
            log.exception("mail loop error")
        _wake.wait(wait)
        _wake.clear()
        
def start():
    global _thread
    if _thread and _thread.is_alive():
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, daemon=True, name="mailwatch")
    _thread.start()
    
def stop():
    _stop.set()
    _wake.set()