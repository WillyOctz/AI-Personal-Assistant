import os
import re

from assistant import events, memory, pins, phrase_note, locator, file_index
from assistant.registry import command, confirmable
from assistant.reply import Reply, api_button, button, copy_button
from assistant.shared import log_file_search, voice
from assistant.tools import reveal_in_explorer

_LEGACY_OPEN = ("file ", "folder ", "website ", "project ", "app ")


# -----------------------open path/folders through lookup (can be update with confidence score)--------------------
def _wants_path(text):
    for lead in ("go to ", "jump to "):
        if text.startswith(lead):
            return pins.resolve(text[len(lead):].strip()) is not None
    if not text.startswith("open "):
        return False
    
    rest = text[5:].strip()
    
    if not rest or rest.startswith(_LEGACY_OPEN):
        return False
    
    if memory.get_app_registry_entry(memory.resolve_app_alias(rest)):
        return False
     
    return pins.resolve(rest) is not None

def _perform(target):
    result = pins.open_path(target["path"])
    if not result["ok"]:
        reasons = {
            "not_found": f"that place is gone. Say 'unpin {target['name']}' to forget it.",
            "blocked_type": "I never launch programs or scripts.",
            "macro_file": "that file can run macros, so I only reveal it. Use the Reveal button.",
        }
        return f"I could not open {target['name']}: {reasons.get(result['reason'], result['reason'])}"
    if target.get("source") == "pin":
        pins.touch(target["name"])
    if target.get("source") == "found" and target.get("q"):
        locator.record_pick(target["q"], {"name": target["name"], "path": target["path"], "type": "file"})
    log_file_search("open_path", target["name"], "", target["path"])
    return Reply(say=voice("path.opened", name=target["name"]), styled=True)

def _open_target(target):
    if target["kind"] == "file" or memory.get_setting("confirm_path_open", False):
        memory.set_state_value("pending_path_open", {"name": target["name"], "path": target["path"],
                                                     "source": target.get("source"), "q": target.get("q", "")})
        return Reply(say=voice("path.confirm", name=target["name"]),
                     detail=f"{target['path']}\nReply yes to open it or no to cancel.", kind="confirm",
                     data={"title": f"Open {target['name']}", "subtitle": target["path"]},
                     needs_confirmation=True, styled=True)
    return _perform(target)

@command("open_path", "action", prefixes=("open pin ",), matcher=_wants_path,
         help="Open a pinned or Windows folder: open downloads")
def open_path(ctx):
    name = ctx.rest("open pin ", "go to ", "jump to ", "open ")
    target = pins.resolve(name)
    if not target:
        return Reply(say=voice("path.notfound", query=name),
                     actions=[button("Show pins", "show pins", style="ghost"),
                              api_button("Pin a folder…", "pin_folder", style="primary")], styled=True)
    return _open_target(target)

@command("open_doc", "action", prefixes=("open doc ",))
def open_doc(ctx):
    path = ctx.rest("open doc ").strip('"')
    if not file_index.is_known_file(path):
        return "I only open files from folders I've indexed, dear."
    ext = os.path.splitext(path)[1].lower()
    if ext in pins.BLOCKED_EXT or ext in pins.MACRO_EXT:
        return "I only reveal that kind of file, never open it. Use the Reveal button."
    return _open_target({"name": os.path.basename(path), "path": path, "source": "found",
                         "kind": "file", "q": locator.last_query()})

@command("open_found_path", "action", prefixes=("open found path ",))
def open_found_path(ctx):
    choices = memory.get_state_value("found_path_choices") or []
    arg = ctx.rest("open found path ")
    if not arg.isdigit() or not 1 <= int(arg) <= len(choices):
        return "That choice is no longer available. Ask me to open it again."
    c = choices[int(arg) - 1]
    return _open_target({"name": c["name"], "path": c["path"], "source": "found",
                         "kind": "folder", "q": c.get("q", "") if c["is_dir"] else "file"})

def _confirmed(pending):
    if pending.get("source") == "found":
        if not os.path.exists(pending["path"]):
            return "That place is gone, so I cancelled."
        return _perform({"name": pending["name"], "path": pending["path"], "source": "found", "q": pending.get("q", "")})
    current = pins.resolve(pending["name"])
    if not current or os.path.normcase(current["path"]) != os.path.normcase(pending["path"]):
        return "That shortcut changed, so I cancelled."
    return _perform(current)

confirmable("pending_path_open", _confirmed, lambda pending: f"Cancelled opening: {pending['name']}")


# --------------------------pin, unpin, list-------------------------------
def _split_as(rest):
    rest = rest.strip().strip('"')
    match = re.match(r'^(?P<p>.+?)\s+as\s+(?P<n>[^\\/:*?"<>|]+)$', rest, re.I)
    
    if match:
        return match.group("p").strip().strip('"'), match.group("n").strip()
    
    return rest, ""


@command("pin_path", "memory", prefixes=("pin folder ", "pin file ", "pin path ", "pin "),
         help="Pin a place for one-word access: pin C:\\Work\\thesis as thesis")
def pin_patch(ctx):
    path, name = _split_as(ctx.rest("pin folder ", "pin file ", "pin path ", "pin "))
    result = pins.add_pin(name, path)
    
    if result["reason"] == "blocked_type":
        return "I don't pin programs or shortcuts, dear. Use: register app name as <command>"
    
    if not result["ok"]:
        if result["reason"] == "not_found":
            return "I couldn't find that path. Check it, or use the Pin folder… button."
        
        return "Use this format: pin C:\\full\\path as name"
    
    pin = result["pin"]
    key = "pin.saved" if result["created"] else "pin.updated"
    events.publish("today_changed")
    
    return Reply(
        say=voice(key, name=pin["name"]),
        actions=[button("Open it", f"open pin {pin['name']}", style="primary"),
                 button("Show pins", "show pins", style="ghost")],
        styled=True,
    )
    
@command("unpin_path", "memory", prefixes=("unpin ",), help="Forget a pinned place: unpin thesis")
def unpin_path(ctx):
    name = ctx.rest("unpin ")
    
    if not name:
        return "Use this format: unpin name"
    
    if not pins.remove_pin(name):
        return f"I could not find a pin called {name}."
    
    events.publish("today_changed")
    return Reply(say=voice("pin.removed", name=pins.clean_name(name)), styled=True)

def _item(entry, meta, removeable):
    name, path = entry["name"], entry["path"]
    actions = [button("Open", f"open pin {name}", style="primary"),
               button("Reveal", f"reveal path {path}"),
               copy_button("Copy path", path)]
    
    if removeable:
        actions.append(button("Unpin", f"unpin {name}", style="ghost"))
        
    return {"name": name, "type": entry["kind"], "path": path, "rel": path, "meta": meta, "actions": actions}


@command("show_pins", "memory",
         patterns=("pins", "show pins", "my pins", "quick paths", "shortcuts", "show shortcuts"),
         help="Show my pinned places and Windows folders")
def show_pins(ctx):
    items = [_item(p, f"used {p['uses']}×" if p["uses"] else "pinned", True) for p in pins.list_pins()]
    pinned = {item["name"] for item in items}
    
    for name, path in pins.special_folders().items():
        if name not in pinned:
            items.append(_item({"name": name, "path": path, "kind": "folder"}, "Windows folder", False))
    
    if not items:
        return Reply(say=voice("pin.none"), actions=[api_button("Pin a folder…", "pin_folder", style="primary")],
                     styled=True)
        
    return Reply(
        say=voice("pin.listed", n=len(items)),
        detail="\n".join(f"- {i['name']}: {i['path']}" for i in items),
        kind="file_list",
        data={"folder": "pins", "query": "", "items": items},
        actions=[api_button("Pin a folder…", "pin_folder", style="ghost")],
        styled=True,
    )
    
@command("reveal_path", "action", prefixes=("reveal path ",))
def reveal_path(ctx):
    path = ctx.rest("reveal path ").strip('"')
    result = reveal_in_explorer(path)
    
    if not result["ok"]:
        return f"I could not reveal that: {result['reason']}"
    
    return Reply(say=voice("file.revealed", name=os.path.basename(path.rstrip("\\/")) or path), styled=True)

# -------------------------------Read phrase note path-------------------------------------
@command("review_phrases", "control", patterns=("review phrases", "unrouted phrases"),
         help="See what I didn't understand lately")
def review_phrases(ctx):
    items = phrase_note.recent()
    if not items:
        return "Nothing fell through lately."
    return "Phrases that fell through (add good ones to routing_cases.jsonl):\n" + \
           "\n".join(f"- {i['text']}   [{i['intent']} {i['conf']}]" for i in items)