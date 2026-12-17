from assistant import events

def test_notices_are_remembered_and_numbered():
    events.clear()
    start = events.last_id()
    events.publish("notify", {"text": "a"})
    events.publish("today_changed")                                      # not a notice: not remembered
    events.publish("notify", {"text": "b"})
    got = events.history(start)
    assert [n["data"]["text"] for n in got] == ["a", "b"] and got[1]["id"] == got[0]["id"] + 1
    assert events.history(got[0]["id"])[0]["data"]["text"] == "b"