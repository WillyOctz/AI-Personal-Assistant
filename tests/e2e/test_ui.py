import re

import pytest
from playwright.sync_api import expect


def reply(say, kind="text", data=None, actions=None, **extra):
    return {"input": "", "response": say, "say": say, "detail": "", "kind": kind, "data": data or {},
            "actions": actions or [], "needs_confirmation": False, "intent": None, **extra}


def mock_chat(page, make_reply):
    sent = []
    def handler(route):
        message = route.request.post_data_json["message"]
        sent.append(message)
        route.fulfill(json=make_reply(message))
    page.route("**/chat", handler)
    return sent


def item(name, conf, command, tier=None):
    return {"name": name, "type": "file", "path": f"C:\\d\\{name}", "rel": name, "meta": f"{conf}% · invoice",
            "conf": conf, "tier": tier,
            "actions": [{"label": "Open", "type": "command", "command": command, "style": "primary"}]}


ITEMS = [item("a.xlsx", 98, "open doc C:\\d\\a.xlsx"), item("b.xlsx", 61, "open doc C:\\d\\b.xlsx"),
         item("c.exe.txt", 55, "open doc C:\\d\\c", tier="risky")]
FILE_LIST = lambda m: reply("Closest matches:", "file_list", {"folder": "all", "query": "x", "items": ITEMS})
CHAT_POST = re.compile(r"/chat$")


def hidden(page):
    return page.evaluate("window.__hidden")


# ------------------------------------------------------------------ window behaviour
def test_loads_and_connects(app):
    expect(app.locator("#status")).to_have_text("Connected")
    expect(app.locator("#today-summary")).not_to_have_text("Loading…")


def test_typing_never_hides_the_window_but_escape_does(app):          # regression: inverted Esc check
    box = app.locator("#message-input")
    box.click()
    box.press_sequentially("hello there, how are you")
    assert hidden(app) == 0
    app.keyboard.press("Escape")
    assert hidden(app) == 1


def test_skip_link_is_the_first_tab_stop(app):
    app.keyboard.press("Tab")
    expect(app.get_by_text("Skip to the message box")).to_be_focused()


# ------------------------------------------------------------------------- palette
def test_palette_filters_and_esc_closes_only_the_dialog(app):
    app.keyboard.press("Control+k")
    expect(app.locator("#palette")).to_be_visible()
    expect(app.locator("#palette-input")).to_be_focused()
    app.locator("#palette-input").press_sequentially("focus")
    expect(app.get_by_role("option").first).to_contain_text(re.compile("focus", re.I))
    expect(app.locator("#palette-input")).to_have_attribute("aria-activedescendant", "pal-0")
    app.keyboard.press("Escape")
    expect(app.locator("#palette")).not_to_be_visible()
    assert hidden(app) == 0


def test_palette_form_escape_goes_back_before_closing(app):
    app.keyboard.press("Control+k")
    app.locator("#palette-input").press_sequentially("add a reminder")
    app.keyboard.press("Enter")
    expect(app.locator("#palette-form")).to_be_visible()
    expect(app.locator("#palette-form").get_by_label("What")).to_be_focused()
    app.keyboard.press("Escape")
    expect(app.locator("#palette")).to_be_visible()
    expect(app.locator("#palette-input")).to_be_visible()
    app.keyboard.press("Escape")
    expect(app.locator("#palette")).not_to_be_visible()


def test_destructive_command_asks_first(app):
    sent = mock_chat(app, lambda m: reply("Forgot 0 learned choice(s)."))
    for answer, expect_send in (("Cancel", False), ("Run it", True)):
        app.keyboard.press("Control+k")
        app.locator("#palette-input").press_sequentially("forget what i learned")
        app.keyboard.press("Enter")
        expect(app.locator("#confirm")).to_be_visible()
        if expect_send:
            with app.expect_request(CHAT_POST) as info:
                app.get_by_role("button", name=answer).click()
            assert info.value.post_data_json["message"] == "forget picks"
        else:
            app.get_by_role("button", name=answer).click()
            assert sent == []


def test_desktop_hook_opens_the_palette(app):                          # what the tray and hotkey call
    app.evaluate("window.nebula.openPalette()")
    expect(app.locator("#palette")).to_be_visible()


# -------------------------------------------------------------------------- picker
def test_picker_numbers_meters_and_keyboard(app):
    mock_chat(app, FILE_LIST)
    app.locator("#message-input").fill("where is my thing")
    app.keyboard.press("Enter")
    card = app.locator(".card[data-keys]")
    expect(card).to_be_visible()
    expect(card).to_have_attribute("role", "group")
    expect(app.locator(".pick-num")).to_have_count(3)
    expect(app.locator(".pick-meter").first).to_have_attribute("aria-label", "98 percent match")
    expect(app.get_by_text("Needs typed approval")).to_have_count(1)
    app.locator("#message-input").focus()
    app.keyboard.press("Control+ArrowUp")
    expect(card).to_be_focused()
    with app.expect_request(CHAT_POST) as info:
        app.keyboard.press("2")
    assert info.value.post_data_json["message"] == "open doc C:\\d\\b.xlsx"


# --------------------------------------------------------------------------- panels
def test_files_panel_keeps_results_and_actions_inside_the_panel(app):
    mock_chat(app, FILE_LIST)
    app.locator("#nav-files").click()
    expect(app.locator("#view-files")).to_be_visible()
    app.locator("#files-q").fill("burgen invoice september")
    with app.expect_request(CHAT_POST) as info:
        app.keyboard.press("Enter")
    assert info.value.post_data_json["message"] == "where is my burgen invoice september"
    expect(app.locator("#files-results .file-row")).to_have_count(3)
    expect(app.locator("#view-chat")).to_be_hidden()
    app.locator("#files-q").focus()
    app.keyboard.press("ArrowDown")
    expect(app.locator("#files-results .card[data-keys]")).to_be_focused()
    with app.expect_request(CHAT_POST) as info:
        app.keyboard.press("1")
    assert info.value.post_data_json["message"].startswith("open doc")
    expect(app.locator("#view-chat")).to_be_hidden()


def test_files_panel_modes(app):
    sent = mock_chat(app, lambda m: reply("ok"))
    app.locator("#nav-files").click()
    app.get_by_label("Inside files").check()
    app.locator("#files-q").fill("login bug")
    with app.expect_request(CHAT_POST) as info:
        app.keyboard.press("Enter")
    assert info.value.post_data_json["message"] == "where did i write about login bug"
    app.get_by_label("Show ranking").check()
    with app.expect_request(CHAT_POST) as info:
        app.keyboard.press("Enter")
    assert info.value.post_data_json["message"] == "find doc login bug"


def test_focus_panel_starts_a_named_focus(app):
    mock_chat(app, lambda m: reply("Come, let's settle in."))
    app.locator("#nav-focus").click()
    expect(app.locator("#fp-status")).to_have_text("Not focusing.")
    app.locator("#focus-task-input").fill("essay draft")
    with app.expect_request(CHAT_POST) as info:
        app.keyboard.press("Enter")
    assert info.value.post_data_json["message"] == "focus on essay draft"


def test_apps_panel_opens_by_name_and_shows_empty_state(app):
    mock_chat(app, lambda m: reply("ok"))
    app.locator("#nav-apps").click()
    expect(app.locator("#apps-list")).to_contain_text("None yet")
    app.locator("#apps-q").fill("opera")
    with app.expect_request(CHAT_POST) as info:
        app.keyboard.press("Enter")
    assert info.value.post_data_json["message"] == "open opera"

def test_history_expires_stale_buttons_and_offers_run_again(app):
    calls = iter([
        reply("Closest matches:", "file_list", {"folder": "x", "query": "x", "items": [
            {**ITEMS[0], "actions": [{"label": "Pick", "type": "command", "command": "use found app 1", "style": "primary"}]}]}),
        reply("Second search")])
    app.route("**/chat", lambda route: route.fulfill(json=next(calls)))
    app.locator("#nav-files").click()
    for text in ("first thing", "second thing"):
        app.locator("#files-q").fill(text)
        app.keyboard.press("Enter")
    expect(app.locator("details.history summary")).to_have_text("Previous results (1)")
    app.locator("details.history summary").click()
    expect(app.locator(".history-list").get_by_role("button", name="Pick (expired)")).to_be_disabled()
    expect(app.get_by_role("button", name=re.compile("Run again"))).to_be_visible()


def test_files_panel_remembers_the_last_query_across_reloads(app):
    app.route("**/chat", lambda route: route.fulfill(json=reply("ok")))
    app.locator("#nav-files").click()
    app.locator("#files-q").fill("burgen invoice")
    app.keyboard.press("Enter")
    app.wait_for_timeout(700)                                            # prefs are saved after a short debounce
    app.reload()
    app.wait_for_function("document.getElementById('status').textContent === 'Connected'")
    app.locator("#nav-files").click()
    expect(app.locator("#files-q")).to_have_value("burgen invoice")


def test_notice_reaches_the_bell_and_dialog(app):
    from assistant import events
    events.publish("notify", {"text": "Mail: 3 unread in the last 24 hours.", "actions": []})
    expect(app.locator("#notice-badge")).to_be_visible()
    app.locator("#open-notices").click()
    expect(app.locator("#notice-list")).to_contain_text("Mail: 3 unread")
    expect(app.locator("#notice-badge")).to_be_hidden()

# ------------------------------------------------------------------------- approvals
def test_approval_banner_answers_without_typing(app):
    state = {"items": [{"key": "pending_found_app", "title": "Allow opening opera?", "detail": "C:\\x\\opera.exe",
                        "typed": True, "expires_in": 540,
                        "actions": [{"label": "Allow opening opera", "command": "allow opening opera", "style": "danger"},
                                    {"label": "Cancel", "command": "no", "style": "ghost"}]}]}
    app.route("**/pending", lambda route: route.fulfill(json={"count": len(state["items"]), "items": state["items"]}))
    def chat(route):
        state["items"] = []
        route.fulfill(json=reply("Opening opera"))
    app.route("**/chat", chat)
    app.evaluate("window.dispatchEvent(new Event('focus'))")            # triggers a refresh
    banner = app.get_by_role("region", name="Waiting for your approval")
    expect(banner).to_be_visible()
    expect(banner).to_contain_text("Allow opening opera?")
    expect(banner).to_contain_text("expires in 9 min")
    with app.expect_request(CHAT_POST) as info:
        banner.get_by_role("button", name="Allow opening opera").click()
    assert info.value.post_data_json["message"] == "allow opening opera"
    expect(banner).to_be_hidden()


# ------------------------------------------------------------------------ accessibility
@pytest.mark.parametrize("theme", ["dark", "light", "contrast"])
@pytest.mark.parametrize("view", ["chat", "files", "focus", "apps", "commands"])
def test_no_serious_axe_violations(app, view, theme):
    axe = pytest.importorskip("axe_playwright_python.sync_playwright")
    app.evaluate(f"window.nebula.showView('{view}')")
    app.evaluate(f"document.documentElement.dataset.theme = '{theme}'")
    results = axe.Axe().run(app)
    bad = [(v["id"], v["impact"], v["help"]) for v in results.response["violations"]
           if v["impact"] in ("serious", "critical")]
    assert not bad, bad