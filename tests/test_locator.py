import os
import time

import pytest

from assistant import file_index, locator


@pytest.fixture
def idx(monkeypatch, tmp_db):
    now = time.time()
    names = ["Burgen_Invoice_2026-09-10.xlsx", "Burgen_Invoice_2026-10-05.xlsx", "Burgen_Contract_2026-09-01.pdf",
             "Acme_Invoice_2026-09-12.xlsx", "holiday.jpg", "notes.txt"]
    items = [("docs", f"C:\\docs\\{n}", n, os.path.splitext(n)[1].lower(), 0, now - 86400 * 20) for n in names]
    monkeypatch.setattr(file_index, "_ensure_cache", lambda: None)
    monkeypatch.setitem(file_index._cache, "items", items)
    monkeypatch.setitem(file_index._cache, "projects", {})
    monkeypatch.setitem(file_index._cache, "gen", 99)
    monkeypatch.setitem(locator._idx, "gen", None)
    return items


def test_finds_the_right_invoice(idx):
    rows = locator.search_files("burgen invoice september 2026")
    assert rows[0]["name"] == "Burgen_Invoice_2026-09-10.xlsx"
    assert rows[0]["conf"] - rows[1]["conf"] >= 12
    assert "invoice" in rows[0]["snip"]


def test_category_and_typo_queries(idx):
    names = {r["name"] for r in locator.search_files("invoices")}
    assert {"Burgen_Invoice_2026-09-10.xlsx", "Acme_Invoice_2026-09-12.xlsx"} <= names
    assert locator.search_files("burgan invoice")[0]["name"].startswith("Burgen_Invoice")


def test_a_pick_becomes_an_alias(idx):
    target = r"C:\docs\notes.txt"
    assert locator.search_files("daily thing") == []
    for _ in range(3):
        locator.record_pick("daily thing", {"name": "notes.txt", "path": target, "type": "file"})
    assert locator.picked("daily thing")[0]["floor"] == 90.0