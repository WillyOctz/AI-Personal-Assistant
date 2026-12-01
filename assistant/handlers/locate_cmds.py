import os
import threading
import time

from assistant import files_rank as D, indexer, locator, memory, os_apps, pins
from assistant.registry import command
from assistant.reply import Reply

@command("find_doc", "memory", prefixes=("find doc ", "find document "),
         help="See how I understand and rank a file search: find doc burgen invoice september")
def find_doc(ctx):
    text = ctx.rest("find doc ", "find document ")
    q = D.parse_query(text)
    if not q:
        return "I couldn't find anything to search for in that."
    rows = locator.search_files(text, limit=8)
    s = locator.stats
    lines = [f"Understood: name={q['entity'] or '-'}  type={sorted(q['types'] | q['expanded']) or '-'}  "
             f"ext={list(q['exts']) or '-'}  dates={[f'{a}..{b}' for a, b in q['dates']] or '-'}",
             f"Speed: {s['ms']:.0f} ms, {s['candidates']} candidates scored of {s['indexed']} files indexed"]
    if not rows:
        lines.append("No matches. Are the folders registered? Try: index common folders")
    for i, r in enumerate(rows, 1):
        p = {k: round(v * 100) for k, v in r["parts"].items()}
        lines.append(f"{i}. {r['name']}  {r['conf']:.0f}%  [{r['label']}]\n   {p}  {r['path']}")
    return "\n".join(lines)

@command("index_common_folders", "action", patterns=("index common folders", "add common folders"),
         help="Register Documents, Downloads and Desktop for file search")
def index_common_folders(ctx):
    have = memory.get_search_folders()
    known = {os.path.normcase(p) for p in have.values()}
    added = []
    for name, path in pins.special_folders().items():
        if name in ("documents", "downloads", "desktop") and name not in have and os.path.normcase(path) not in known:
            memory.add_search_folder(name, path)
            added.append(name)
    indexer.request_scan(announce=True)
    return Reply(say=("Registered " + ", ".join(added) + ". I'm reading them now, dear.") if added
                 else "Those folders are already registered.", styled=True)
    
@command("forget_picks", "memory", patterns=("forget picks", "forget what i opened"),
         help="Clear what I learned from your choices")
def forget_picks(ctx):
    return f"Forgot {locator.forget_picks()} learned choice(s)."


@command("refresh_app_list", "action", patterns=("refresh app list", "refresh apps"),
         help="Re-read the Windows app list")
def refresh_app_list(ctx):
    threading.Thread(target=os_apps.refresh, daemon=True, name="os-apps").start()
    return Reply(say="Reading the Windows app list, dear. 'app search status' will show the count in a few seconds.",
                 styled=True)