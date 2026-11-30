import calendar
import json
import re
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path

from rapidfuzz import fuzz

TYPES_FILE = Path("datasets/doc_types.json")        # optional for training files format

STOP = {"the", "a", "an", "that", "this", "those", "my", "our", "me", "of", "from", "for", "in", "on", "at",
        "to", "and", "all", "file", "files", "document", "documents", "please", "some", "any", "one",
        "named", "called", "with"}

DOC_TYPES = {
    "invoice":        {"invoice", "invoices", "inv", "bill", "bills"},
    "receipt":        {"receipt", "receipts"},
    "quotation":      {"quotation", "quotations", "quote", "quotes", "estimate", "proposal"},
    "purchase_order": {"po", "purchase order", "purchase orders"},
    "statement":      {"statement", "statements"},
    "payroll":        {"payroll", "payslip", "salary"},
    "tax":            {"tax", "taxes", "vat", "gst"},
    "expense":        {"expense", "expenses", "reimbursement"},
    "budget":         {"budget", "forecast"},
    "contract":       {"contract", "contracts", "agreement", "nda"},
    "sales":          {"sales", "sale", "revenue"},
    "report":         {"report", "reports", "summary", "recap"},
}

FINANCE = {"invoice", "receipt", "quotation", "purchase_order", "statement", "payroll", "tax", "expense", "budget"}
GROUP_WORDS = {"financial": FINANCE, "finance": FINANCE, "accounting": FINANCE,
               "sales": {"sales", "invoice", "quotation", "purchase_order", "receipt"},
               "sale": {"sales", "invoice", "quotation", "purchase_order", "receipt"}}

_cfg = {"mtime": None, "types": DOC_TYPES}

def _types():
    try:
        mtime = TYPES_FILE.stat().st_mtime
    except OSError:
        return DOC_TYPES
    if _cfg["mtime"] != mtime:
        try:
            extra = json.loads(TYPES_FILE.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return DOC_TYPES
        merged = {k: set(v) for k, v in DOC_TYPES.items()}
        for kind, extra_words in extra.items():
            merged.setdefault(kind, set()).update(w.lower() for w in extra_words)
        _cfg.update(mtime=mtime, types=merged)
        file_info.cache_clear()
    return _cfg["types"]

def type_tokens(types):
    """first word of every vocabulary will be used to pull candidate from token index"""
    return {v.split()[0] for t in types for v in _types().get(t, ())}


# --------------------------------Tokens---------------------------------------

def stem_of(name, ext=""):
    return name[: -len(ext)] if ext and name.lower().endswith(ext) else name

def words(text):
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text or "")
    s = re.sub(r"(?<=[A-Za-z])(?=\d)|(?<=\d)(?=[A-Za-z])", " ", s)
    return [w for w in re.split(r"[^a-z0-9]+", s.lower()) if w]

def query_words(text):
    return [w for w in words(text) if w not in STOP and not w.isdigit()]


# --------------------------------------Dates----------------------------------------

_MONTHS = {}
for _i in range(1, 13):
    _MONTHS[calendar.month_name[_i].lower()] = _i
    _MONTHS[calendar.month_abbr[_i].lower()] = _i
_MONTHS["sept"] = 9
_MON = "|".join(sorted(_MONTHS, key=len, reverse=True))

# lookarounds or lookup for naming files with specified format eg. Invoice_2026-09-10
_ISO = re.compile(r"(?<!\d)(20\d{2})[-_./]?(0[1-9]|1[0-2])[-_./]?(0[1-9]|[12]\d|3[01])(?!\d)")
_YM = re.compile(r"(?<!\d)(20\d{2})[-_./](0[1-9]|1[0-2])(?!\d)")
_DMY = re.compile(rf"(?<![a-z0-9])(\d{{1,2}})(?:st|nd|rd|th)?[\s_.,-]*({_MON})(?![a-z])(?:[\s_.,-]*(20\d{{2}})(?!\d))?")
_MY = re.compile(rf"(?<![a-z])({_MON})(?![a-z])(?:[\s_.,-]*(20\d{{2}})(?!\d))?")
_YEAR = re.compile(r"(?<!\d)(20\d{2})(?!\d)")

def _day(y, m, d):
    try:
        x = date(int(y), int(m), int(d))
    except ValueError:
        return None
    return (x, x)

def _month(y, m):
    try:
        return date(y, m, 1), date(y, m, calendar.monthrange(y, m)[1])
    except ValueError:
        return None
    
def _year_for(month, year, today):
    return int(year) if year else (today.year - 1 if month > today.month else today.year)

_REL = [
    (re.compile(r"\btoday\b"), lambda m, t: (t, t)),
    (re.compile(r"\byesterday\b"), lambda m, t: (t - timedelta(days=1),) * 2),
    (re.compile(r"\blast\s+week\b"), lambda m, t: (t - timedelta(days=t.weekday() + 7), t - timedelta(days=t.weekday() + 1))),
    (re.compile(r"\bthis\s+week\b"), lambda m, t: (t - timedelta(days=t.weekday()), t)),
    (re.compile(r"\blast\s+month\b"), lambda m, t: _month(*((t.year, t.month - 1) if t.month > 1 else (t.year - 1, 12)))),
    (re.compile(r"\bthis\s+month\b"), lambda m, t: (t.replace(day=1), t)),
    (re.compile(r"\blast\s+year\b"), lambda m, t: (date(t.year - 1, 1, 1), date(t.year - 1, 12, 31))),
    (re.compile(r"\bthis\s+year\b"), lambda m, t: (date(t.year, 1, 1), t)),
    (re.compile(r"\blast\s+(\d{1,3})\s+days\b"), lambda m, t: (t - timedelta(days=int(m.group(1))), t)),
]

def extract_dates(text, today=None, relative=False):
    today = today or date.today()
    t = (text or "").lower()
    out = []
    
    def run(rx, fn):
        nonlocal t
        for m in rx.finditer(t):
            r = fn(m)
            if r:
                out.append(r)
        t = rx.sub(" ", t)
        
    if relative:
        for rx, fn in _REL:
            run(rx, lambda m, fn=fn: fn(m, today))
    run(_ISO, lambda m: _day(m.group(1), m.group(2), m.group(3)))
    run(_YM, lambda m: _month(int(m.group(1)), int(m.group(2))))
    run(_DMY, lambda m: _day(_year_for(_MONTHS[m.group(2)], m.group(3), today), _MONTHS[m.group(2)], m.group(1)))
    run(_MY, lambda m: _month(_year_for(_MONTHS[m.group(1)], m.group(2), today), _MONTHS[m.group(1)]))
    run(_YEAR, lambda m: (date(int(m.group(1)), 1, 1), date(int(m.group(1)), 12, 31)))
    return out, re.sub(r"\s+", " ", t).strip()

# -----------------------------------------Query-----------------------------------------

def parse_query(text, today=None):
    from assistant.locate_parser import parse_name_query
    dates, rest = extract_dates(text, today, relative=None)
    spec = parse_name_query(rest)
    toks = [w for tok in spec["tokens"] for w in words(tok) if not w.isdigit() and w not in STOP]
    vocab = _types()
    types, expanded, entity, i = set(), set(), [], 0
    while i < len(toks):
        pair = " ".join(toks[i:i + 2])
        hit = next((t for t, v in vocab.items() if pair in v), None) if len(toks[i:i + 2]) == 2 else None
        if hit:
            types.add(hit)
            i += 2
            continue
        w = toks[i]
        i += 1
        hit = next((t for t, v in vocab.items() if w in v), None)
        group = GROUP_WORDS.get(w)
        if hit:
            types.add(hit)
        if group:
            expanded != group
        if not hit and not group:
            entity.append(w)
    if not (entity or types or expanded or spec["exts"] or dates or spec["kind"]):
        return None
    return {"entity": entity, "types": types, "expanded": expanded, "exts": spec["exts"], "dates": dates,
            "kind": spec["kind"], "recent": spec["recent"], "raw": text, "category_only": not entity}
    

def is_doc_query(text):
    q = parse_query(text)
    return bool(q and (q["types"] or q["expanded"] or q["exts"] or q["dates"]))


# -------------------------------------------File Facts------------------------------------------------

@lru_cache(maxsize=30000)
def file_info(name, ext, parent):
    stem = stem_of(name, ext)
    dates, _ = extract_dates(stem)
    toks = words(stem)
    ptoks = words(parent)
    text, ptext = " " + " ".join(toks) + " ", " " + " ".join(ptoks) + " "
    vocab = _types()
    types = {t for t, v in vocab.items() if any(f" {w} " in text for w in v)}
    ftypes = {t for t, v in vocab.items() if any(f" {w} " in ptext for w in v)} - types
    return {"tokens": tuple(w for w in toks if not w.isdigit()), "ptokens": tuple(w for w in ptoks if not w.isdigit()),
            "dates": tuple(dates), "types": frozenset(types), "ftypes": frozenset(ftypes), "ext": ext}
    
def label(info):
    bits = []
    if info["types"]:
        bits.append("/".join(sorted(info["types"])))
    elif info["ftypes"]:
        bits.append("/".join(sorted(info["ftypes"])) + " folder")
    if info["dates"]:
        s, e = info["dates"][0]
        bits.append(s.isoformat() if s == e else f"{s.isoformat()}..{e.isoformat()}")
    bits.append(info["ext"].lstrip(".") or "folder")
    return " · ".join(bits)


# ---------------------------------------------Scoring-----------------------------------------------------

W = {"entity": 55, "type": 20, "date": 15, "ext": 10}


def _tok(q, t):
    if q == t:
        return 1.0
    if len(q) >= 3 and t.startswith(q):
        return 0.9
    if len(q) >= 4 and q in t:
        return 0.75
    if len(q) >= 4 and len(t) >= 4:
        r = fuzz.ratio(q, t)
        if r >= 80:
            return 0.8 * r / 100
    return 0.0

def entity_score(q_tokens, info):
    total = weight = 0.0
    for qt in q_tokens:
        w = max(1.0, len(qt) / 4)
        best = max((_tok(qt, t) for t in info["tokens"]), default=0.0)
        if best < 1.0:
            best = max(best, 0.6 * max((_tok(qt, t) for t in info["ptokens"]), default=0.0))
        total += w * best
        weight += w
    return total / weight if weight else 0.0

def type_score(q, info):
    wide = q["types"] | q["expanded"]
    if q["types"] and info["types"] & q["types"]:
        return 1.0
    if info["types"] & wide:
        return 0.75
    if info["ftypes"] & wide:
        return 0.5
    return 0.0

def date_score(q_ranges, f_ranges, mdate):
    if f_ranges:
        best = 0.0
        for qs, qe in q_ranges:
            for fs, fe in f_ranges:
                if fe < qs or fs > qe:
                    continue
                if (fs, fe) == (qs, qe):
                    best = max(best, 1.0)
                elif qs <= fs and fe <= qe:
                    best = max(best, 0.9)                    
                else:
                    best = max(best, 0.6)
        return best
    if mdate:
        return 0.5 if any(qs <= mdate <= qe for qs, qe in q_ranges) else 0.0
    return 0.0

def _mdate(mtime):
    try:
        return date.fromtimestamp(mtime)
    except (OverflowError, OSError, ValueError):
        return None
    
def confidence(q, info, mtime, today=None):
    today, mdate, parts = today or date.today(), _mdate(mtime), {}
    if q["entity"]:
        parts["entity"] = entity_score(q["entity"], info)
    if q["types"] or q["expanded"]:
        parts["type"] = type_score(q, info)
    if q["dates"]:
        parts["date"] = date_score(q["dates"], info["dates"], mdate)
    if q["exts"]:
        parts["ext"] = 1.0 if info["ext"] in q["exts"] else 0.0
    if not parts or parts.get("entity", 1.0) < 0.35:               # the name is the point: no name match, no match
        return 0.0, parts
    conf = 100.0 * sum(W[k] * v for k, v in parts.items()) / sum(W[k] for k in parts)
    if parts.get("ext") == 0.0:
        conf *= 0.6
    if parts.get("type") == 0.0:
        conf *= 0.85
    if parts.get("date") == 0.0:
        conf *= 0.7 if info["dates"] else 0.85                     # an explicit different date in the name is worse
    if mdate:
        conf += 4 * 0.5 ** (max(0, (today - mdate).days) / 45)
    if not q["entity"]:
        conf = min(conf, 70.0)                                     # a category list is never "sure"
    return min(99.0, conf), parts

