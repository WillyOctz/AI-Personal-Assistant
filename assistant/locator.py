import bisect
import logging
import os
import threading
import time
from collections import Counter
from datetime import date

from rapidfuzz import fuzz, process

from assistant import files_rank as D, file_index, memory

log = logging.getLogger("nebula.locator")

PICK_CAP = 200
_idx = {"gen": None, "items": [], "post": {}, "vocab": [], "by_ext": {}, "by_time": [], "by_year": {}}
_lock = threading.RLock()
_state = {"building": False}
_last = {"q": "", "t": 0.0}
stats = {"ms": 0.0, "candidates": 0, "indexed": 0}


# ------------------------------------------------Token Index (RAM)--------------------------------------------
def _build(items, gen):
    post, by_ext, by_year, times = {}, {}, {}, []
    for i, (_, _, name, ext, is_dir, mtime) in enumerate(items):
        toks = D.words(D.stem_of(name, ext))
        for tok in set(toks):
            if not tok.isdigit():
                post.setdefault(tok, []).append(i)
            elif len(tok) == 4 and tok.startswith("20"):
                by_year.setdefault(tok, []).append(i)
        if not is_dir:
            by_ext.setdefault(ext, []).append(i)
        times.append((mtime, i))
    times.sort()
    _idx.update(gen=gen, items=items, post=post, vocab=sorted(post), by_ext=by_ext, by_time=times, by_year=by_year)
    

def _rebuild():
    try:
        file_index._ensure_cache()
        _build(file_index._cache["items"], file_index._cache.get("gen"))
    except Exception:
        log.exception("locator rebuild failed")
    finally:
        _state["building"] = False
        
def _snapshot():
    file_index._ensure_cache()
    gen = file_index._cache.get("gen")
    if _idx["gen"] != gen:
        if _idx["gen"] is None:                                     
            with _lock:
                if _idx["gen"] is None:
                    _build(file_index._cache["items"], gen)
        elif not _state["building"]:                                
            _state["building"] = True
            threading.Thread(target=_rebuild, daemon=True, name="locator-rebuild").start()
    return dict(_idx)

def warm():
    def work():
        try:
            _snapshot()
        except Exception:
            log.exception("locator warm-up failed")
    threading.Thread(target=work, daemon=True, name="locator-warm").start()
    

def _ids_for_token(post, vocab, tok):
    ids = set(post.get(tok, ()))
    if len(tok) >= 3:
        lo = bisect.bisect_left(vocab, tok)
        taken = 0
        while lo < len(vocab) and vocab[lo].startswith(tok) and taken < 60:
            ids.update(post[vocab[lo]])
            lo += 1
            taken += 1
    if not ids and len(tok) >= 4:
        for t, _, _ in process.extract(tok, vocab, scorer=fuzz.ratio, limit=8, score_cutoff=80):
            ids.update(post[t])
    return ids

def _ts(d):
    return time.mktime(d.timetuple())

def _candidates(snap, q, cap=1500):
    post, vocab, items = snap["post"], snap["vocab"], snap["items"]
    if q["entity"]:
        sets = [_ids_for_token(post, vocab, t) for t in q["entity"]]
        usable = [s for s in sets if 0 < len(s) <= 20000] or [s for s in sets if s]
        counts = Counter()
        for s in usable:
            counts.update(s)
        return [i for i, _ in counts.most_common(cap)]
    pools, wide = [], q["types"] | q["expanded"]
    if wide:
        pools.append({i for t in D.type_tokens(wide) for i in post.get(t, ())})
    if q["exts"]:
        pools.append({i for e in q["exts"] for i in snap["by_ext"].get(e, ())})
    if pools:
        ids = set.intersection(*pools)
    elif q["dates"]:
        lo, hi = min(s for s, _ in q["dates"]), max(e for _, e in q["dates"])
        times = snap["by_time"]
        a, b = bisect.bisect_left(times, (_ts(lo), -1)), bisect.bisect_right(times, (_ts(hi) + 86400, len(items)))
        ids = {i for _, i in times[a:b]}
        for y in range(lo.year, hi.year + 1):                       # names dated in range even if the file was copied later
            ids.update(snap["by_year"].get(str(y), ()))
    else:
        ids = set()
    return sorted(ids, key=lambda i: items[i][5], reverse=True)[:cap]

def _parents(path):
    p = os.path.dirname(path)
    return os.path.basename(p) + " " + os.path.basename(os.path.dirname(p))

def _row(root, path, name, is_dir, mtime, conf, parts, label, pid=None, q=""):
    return {
        "root": root, "path": path, "name": name, "is_dir": bool(is_dir), "mtime": mtime,
        "conf": conf, "match": conf, "score": conf, "parts": parts, "label": label,
        "snip": f"{conf:.0f}% · {label}", "project_id": pid, "q": q
    }
    
def search_files(query, limit=8):
    q = D.parse_query(query)
    if not q:
        return []
    t0 = time.perf_counter()
    snap = _snapshot()
    items, projects = snap["items"], file_index._cache.get("projects", {})
    ids = _candidates(snap, q)
    today = date.today()
    picks = [p for p in picked(query) if p["type"] == "file"]
    floors = {os.path.normcase(p["path"]): p["floor"] for p in picks}
    out = []
    for i in ids:
        root, path, name, ext, is_dir, mtime = items[i]
        if ((q["kind"] == "folder" and not is_dir) or (q["kind"] == "file" and is_dir)
                or (q["kind"] == "project" and path not in projects)):
            continue
        info = D.file_info(name, ext, _parents(path))
        conf, parts = D.confidence(q, info, mtime, today)
        conf = max(conf, floors.get(os.path.normcase(path), 0.0))
        if conf >= 40:
            out.append(_row(root, path, name, is_dir, mtime, conf, parts, D.label(info), projects.get(path), query))

    seen, roots = {os.path.normcase(r["path"]) for r in out}, memory.get_search_folders()
    for p in picks:                                                 # a learned alias can match with no name overlap
        k = os.path.normcase(p["path"])
        if k in seen or not os.path.exists(p["path"]):
            continue
        root = next((n for n, rp in roots.items() if k.startswith(os.path.normcase(rp).rstrip("\\") + "\\")), None)
        if root:
            out.append(_row(root, p["path"], os.path.basename(p["path"]), os.path.isdir(p["path"]),
                            os.stat(p["path"]).st_mtime, p["floor"], {"pick": p["floor"]}, "picked before",
                            projects.get(p["path"]), query))
    out.sort(key=lambda r: (-r["conf"], -r["mtime"]))
    stats.update(ms=(time.perf_counter() - t0) * 1000, candidates=len(ids), indexed=len(items))
    if out:
        _last.update(q=query, t=time.time())
    return out[:limit]

def last_query(max_age=600):
    return _last["q"] if time.time() - _last["t"] < max_age else ""

# -----------------------------------------Learned Picks----------------------------------------------

def pick_key(text):
    return " ".join(sorted(D.query_words(text)))

def _picks():
    return memory.get_state_value("open_picks") or {}

def record_pick(query, item):
    """called only when something was actually opened"""
    key = pick_key(query)
    if not key:
        return
    picks = _picks()
    entry = picks.setdefault(key, {"t": 0, "items": {}})
    k = os.path.normcase(item["path"])
    cur = entry["items"].setdefault(k, {"n": 0, "name": item["name"], "path": item["path"], "type": item.get("type", "app")})
    cur["n"] += 1
    entry["t"] = time.time()
    if len(entry["items"]) > 6:
        del entry["items"][min(entry["items"], key=lambda x: entry["items"][x]["n"])]
    if len(picks) > PICK_CAP:
        del picks[min(picks, key=lambda x: picks[x]["t"])]
    memory.set_state_value("open_picks", picks)
    
def picked(query):
    entry = _picks().get(pick_key(query))
    if not entry:
        return []
    return [{**p, "floor": 60.0 if p["n"] == 1 else 78.0 if p["n"] == 2 else 90.0} for p in entry["items"].values()]

def forget_picks():
    n = len(_picks())
    memory.set_state_value("open_picks", {})
    return n