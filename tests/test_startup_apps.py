from assistant import memory, startup_apps as SA, tools, apps, events


def test_should_run_once_per_boot_and_not_hours_later():
    boot = 1_000_000.0
    assert SA.should_run(boot, boot + 60, None, False, 10)
    assert not SA.should_run(boot, boot + 60, boot + 1, False, 10)       # same boot, small clock drift
    assert not SA.should_run(boot, boot + 7200, None, False, 10)         # opened by hand hours after boot
    assert SA.should_run(boot, boot + 7200, None, True, 10)              # started by Windows with --background


def test_add_requires_registered_allowed_non_system(tmp_db):
    assert not SA.add("ghost")[0]
    memory.add_app_registry_entry("shell", "cmd")
    memory.set_app_allowed("shell", True)
    assert "system tool" in SA.add("shell")[1]
    memory.add_app_registry_entry("opera", "opera")
    assert "allow app" in SA.add("opera")[1]
    memory.set_app_allowed("opera", True)
    assert SA.add("opera")[0] and SA.configured() == ["opera"]


def test_run_launches_only_ready_apps_and_respects_the_master_switch(tmp_db, monkeypatch):
    memory.add_app_registry_entry("opera", "opera"); memory.set_app_allowed("opera", True)
    memory.add_app_registry_entry("zoom", "zoom"); memory.set_app_allowed("zoom", True)
    SA.add("opera"); SA.add("zoom")
    memory.set_app_allowed("zoom", False)                                # revoked after being ticked
    memory.set_setting("startup_delay_seconds", 0); memory.set_setting("startup_gap_seconds", 0)
    launched = []
    monkeypatch.setattr(tools, "open_registered_app", lambda n, e, real: launched.append(n) or f"Opening {n}")
    monkeypatch.setattr(apps, "log_app_launch", lambda *a: None)
    monkeypatch.setattr(events, "publish", lambda *a, **k: None)
    memory.set_setting("real_app_launching", False)
    SA.run(); assert launched == []                                      # launching off: nothing starts
    memory.set_setting("real_app_launching", True)
    SA.run(); assert launched == ["opera"]