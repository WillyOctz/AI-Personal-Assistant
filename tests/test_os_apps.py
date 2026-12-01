from assistant import os_apps


def test_refresh_filters_and_keeps_last_good_list(tmp_db, monkeypatch):
    monkeypatch.setattr(os_apps, "start_apps", lambda **k: [
        {"name": "Opera GX", "id": "{X}\\Opera\\launcher.exe"}, {"name": "Windows PowerShell", "id": "ps"},
        {"name": "Uninstall Opera", "id": "u"}, {"name": "Calculator", "id": "Microsoft.Calc_8we!App"}])
    monkeypatch.setattr(os_apps, "uninstall_entries", lambda: [])
    os_apps.refresh()
    names = {r["name"] for r in os_apps.rows()}
    assert names == {"opera gx", "calculator"}
    assert os_apps.is_listed("shell:AppsFolder\\Microsoft.Calc_8we!App")
    monkeypatch.setattr(os_apps, "start_apps", lambda **k: [])        
    os_apps.refresh()
    assert {r["name"] for r in os_apps.rows()} == names               