import re

import pytest

from assistant import brain, catalog, registry   # importing brain registers every handler

COMMANDS = catalog.get()["commands"]
CATEGORY_IDS = {c["id"] for c in catalog.get()["categories"]}


def filled(cmd):
    values = {f["key"]: f.get("sample") or "x" for f in cmd["fields"]}
    return re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), "x"), cmd["template"]).strip()


def test_every_registry_command_is_listed():
    assert set(registry.COMMANDS) <= {c["id"] for c in COMMANDS}

def test_entries_are_well_formed():
    for c in COMMANDS:
        assert c["category"] in CATEGORY_IDS and c["risk"] in {"safe", "opens", "destructive"}
        assert c["template"] or c.get("api")

CURATED = [c for c in COMMANDS if c["curated"] and c["template"] and "routing" not in c]

@pytest.mark.parametrize("cmd", CURATED, ids=lambda c: c["id"])
def test_curated_template_routes_to_its_own_intent(cmd, tmp_db, monkeypatch):
    monkeypatch.setattr(brain.intent_model, "predict", lambda text: None)
    assert brain.analyze_intent(filled(cmd))["intent"] == cmd["id"]