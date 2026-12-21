import re

from assistant import memory

KEY = "mail_rules"
ACTIONS = ("vip", "mute")
FIELDS = ("sender", "domain", "subject", "label")
FIELD_TEXT = {"sender": "sender contains", "domain": "domain is", "subject": "subject contains", "label": "Gmail label is"}
MAX_RULES = 50
_CTRL = re.compile(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]")

def clean_value(field, value):
    v = " ".join(_CTRL.sub(" ", str(value or "")).strip().lower().split())
    if field == "domain":
        v = v.lstrip("@")
    if field == "label":
        v = v.lstrip("\\")
    return v if 2 <= len(v) <= 80 else ""

def load():
    out = []
    for r in memory.get_state_value(KEY) or []:
        if isinstance(r, dict) and r.get("action") in ACTIONS and r.get("field") in FIELDS:
            v = clean_value(r["field"], r.get("value"))
            if v:
                out.append({"action": r["action"], "field": r["field"], "value": v})
                
    return out

def describe(r):
    return f"{'always notify' if r['action'] == 'vip' else 'mute'} when {FIELD_TEXT[r['field']]} {r['value']}"

def add(action, field, value):
    if action not in ACTIONS or field not in FIELDS:
        return False, "Use: mail rule add vip|mute sender|domain|subject|label <text>"
    v = clean_value(field, value)
    if not v:
        return False, "Give me 2 to 80 characters to match."
    rules = load()
    if any(r["field"] == field and r["value"] == v and r["action"] == action for r in rules):
        return False, "I already have that rule."
    rules = [r for r in rules if not (r["field"] == field and r["value"] == v)]
    if len(rules) >= MAX_RULES:
        return False, f"That's the limit ({MAX_RULES} rules). Remove one first."
    rules.append({"action": action, "field": field, "value": v})
    memory.set_state_value(KEY, rules)
    return True, f"Rule {len(rules)}: {describe(rules[-1])}"

def remove(n):
    rules = load()
    if not str(n).isdigit() or not 1 <= int(n) <= len(rules):
        return False, "No rule with that number. Say 'mail rules' to see them."
    gone = rules.pop(int(n) - 1)
    memory.set_state_value(KEY, rules)
    return True, f"Removed: {describe(gone)}"

def matches(rule, item):
    f, v = rule["field"], rule["value"]
    if f == "sender":
        return v in item.get("addr", "") or v in item.get("from", "").lower()
    if f == "domain":
        d = item.get("addr", "").rpartition("@")[2]
        return d == v or d.endswith("." + v)
    if f == "subject":
        return v in item.get("subject", "").lower()
    return v in (item.get("labels") or ())

def classify(item, rules):
    for r in rules:
        if matches(r, item):
            return r["action"]
    return None