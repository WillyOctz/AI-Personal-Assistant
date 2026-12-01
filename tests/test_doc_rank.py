import time
from datetime import date

from assistant import files_rank as D

TODAY = date(2026, 10, 15)


def info(name, ext=".xlsx", parent=""):
    return D.file_info(name, ext, parent)


def test_filename_is_understood():
    i = info("Burgen_Invoice_2026-09-10.xlsx")
    assert i["types"] == {"invoice"} and i["tokens"] == ("burgen", "invoice")
    assert i["dates"] == ((date(2026, 9, 10), date(2026, 9, 10)),)


def test_order_does_not_matter():
    a, b = info("Burgen_Invoice_2026-09-10.xlsx"), info("2026-09-10_Invoice_Burgen.xlsx")
    assert a["dates"] == b["dates"] and a["types"] == b["types"]


def test_query_parts():
    q = D.parse_query("burgen invoice september 2026", TODAY)
    assert q["entity"] == ["burgen"] and q["types"] == {"invoice"}
    assert q["dates"] == [(date(2026, 9, 1), date(2026, 9, 30))]


def test_relative_dates_and_extension():
    q = D.parse_query("excel invoices from last month", TODAY)
    assert q["dates"] == [(date(2026, 9, 1), date(2026, 9, 30))]
    assert ".xlsx" in q["exts"] and q["types"] == {"invoice"} and q["category_only"]


def test_ranking_september_beats_october():
    q = D.parse_query("burgen invoice september 2026", TODAY)
    old = time.time() - 400 * 86400
    sept = D.confidence(q, info("Burgen_Invoice_2026-09-10.xlsx"), old, TODAY)[0]
    octo = D.confidence(q, info("Burgen_Invoice_2026-10-05.xlsx"), old, TODAY)[0]
    contract = D.confidence(q, info("Burgen_Contract_2026-09-01.pdf", ".pdf"), old, TODAY)[0]
    assert sept >= 85 and sept - max(octo, contract) >= 12


def test_exact_date_is_near_certain_and_typo_is_listed_not_auto():
    old = time.time() - 400 * 86400
    exact = D.parse_query("burgen invoice 2026-09-10", TODAY)
    assert D.confidence(exact, info("Burgen_Invoice_2026-09-10.xlsx"), old, TODAY)[0] >= 95
    typo = D.parse_query("burgan invoice september 2026", TODAY)
    assert 55 <= D.confidence(typo, info("Burgen_Invoice_2026-09-10.xlsx"), old, TODAY)[0] < 95


def test_no_name_match_is_no_match():
    q = D.parse_query("burgen invoice", TODAY)
    assert D.confidence(q, info("2026-09-10_Acme.xlsx", parent="Invoices Finance"), time.time(), TODAY)[0] == 0


def test_category_query_is_capped_and_folder_context_counts():
    q = D.parse_query("financial files", TODAY)
    assert q["category_only"] and q["expanded"]
    c, _ = D.confidence(q, info("2026-09-10_Acme.xlsx", parent="Invoices Finance"), time.time(), TODAY)
    assert 0 < c <= 70


def test_extension_mismatch_is_penalised():
    q = D.parse_query("burgen invoice pdf", TODAY)
    old = time.time() - 400 * 86400
    assert (D.confidence(q, info("Burgen_Invoice.pdf", ".pdf"), old, TODAY)[0]
            > D.confidence(q, info("Burgen_Invoice.xlsx"), old, TODAY)[0])