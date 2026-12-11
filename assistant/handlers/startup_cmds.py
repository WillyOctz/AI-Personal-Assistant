import threading

from assistant import autostart, startup_apps
from assistant.registry import command
from assistant.reply import Reply, button

@command("startup_app_add", "action", prefixes=("startup app add ",),
         help="Start a registered app automatically: startup app add chrome")
def startup_app_add(ctx):
    return startup_apps.add(ctx.rest("startup app add "))[1]

@command("startup_app_remove", "action", prefixes=("startup app remove ",),
         help="Stop starting an app automatically: startup app remove chrome")
def startup_app_remove(ctx):
    return startup_apps.remove(ctx.rest("startup app remove "))[1]

@command("show_startup_apps", "memory", patterns=("show startup apps", "startup apps"),
         help="See which apps start with Nebula")
def show_startup_apps(ctx):
    ready, skipped = startup_apps.plan()
    lines = [f"Start Nebula with Windows: {'on' if autostart.is_enabled() else 'off'}"]
    lines += [f"- {n}" for n, _ in ready] or ["No startup apps yet."]
    lines += [f"- {n}: skipped ({w})" for n, w in skipped]
    return Reply(say="Here is what starts after Windows starts, dear.", detail="\n".join(lines),
                 actions=[button("Run them now", "run startup apps", style="ghost")], styled=True)
    
@command("run_startup_apps", "action", patterns=("run startup apps", "run startup apps now"),
         help="Launch the startup apps right now")
def run_startup_apps(ctx):
    threading.Thread(target=startup_apps.run, kwargs={"manual": True}, daemon=True, name="startup-run").start()
    return Reply(say="Starting them now, dear.", styled=True)

@command("skip_startup_apps", "action", patterns=("skip startup apps",))
def skip_startup_apps(ctx):
    return startup_apps.skip()

@command("windows_autostart_on", "action",
         patterns=("start with windows", "enable start with windows", "start nebula with windows"),
         help="Open Nebula when you sign in to Windows")
def windows_autostart_on(ctx):
    autostart.enable()
    return "Nebula will start with Windows (hidden in the tray)."

@command("windows_autostart_off", "action", patterns=("disable start with windows", "stop starting with windows"))
def windows_autostart_off(ctx):
    autostart.disable()
    return "Nebula will no longer start with Windows."