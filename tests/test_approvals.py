import time
from assistant import approvals, brain, memory, registry 


def test_strict_found_app_needs_the_typed_command(tmp_db):
    memory.set_state_value("pending_found_app", {"name": "calc", "path": "C:\\Windows\\System32\\calc.exe",
                                                 "tier": "protected", "strict": True, "at": time.time()})
    item = approvals.current()[0]
    assert item["typed"] and item["actions"][0]["command"] == "allow opening calc"
    assert all(a["command"] != "yes" for a in item["actions"])


def test_expired_offer_is_shown_so_it_can_be_dismissed(tmp_db):
    memory.set_state_value("pending_found_app", {"name": "x", "path": "p", "strict": False, "at": time.time() - 99999})
    item = approvals.current()[0]
    assert [a["command"] for a in item["actions"]] == ["no"]


def test_first_banner_item_is_what_yes_and_no_resolve(tmp_db):
    memory.set_state_value("pending_response_feedback_clear", True)      # legacy key
    memory.set_state_value("pending_name", {"name": "Ahmad"})            # registry key: resolved first
    assert [i["key"] for i in approvals.current()] == ["pending_name", "pending_response_feedback_clear"]
    registry.run_confirm(False)                                          # what a "no" does
    assert memory.get_state_value("pending_name") is None
    assert approvals.current()[0]["key"] == "pending_response_feedback_clear"


def test_unknown_future_confirmable_still_shows(tmp_db):
    registry.confirmable("pending_test_thing", lambda p: "y", lambda p: "n")
    memory.set_state_value("pending_test_thing", {"x": 1})
    assert approvals.current()[0]["title"] == "Waiting for your answer"