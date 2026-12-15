"""Windows: the logon task again, for its new description (0012's DESCRIPTION): Task
Scheduler shows "At log on" beside it, and the old words, "keeps it patched", read as
"updates when you sign in". It starts the station; updates come at the setup page's time.

Only words, so it never stops an update: a task the installer registered from an
administrator window can't be re-registered by the boot loader, which runs without
administrator rights (akiendell 2026-12-15: 1.7.9's first try failed every update). Running
the installer again gives that task the new words."""
import importlib.util
import subprocess
from pathlib import Path

PLATFORMS = ("windows",)


def apply(ctx):
    spec = importlib.util.spec_from_file_location("windows_task", Path(__file__).with_name("0012_windows_task.py"))
    task = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(task)
    try:
        task.apply(ctx)
    except subprocess.CalledProcessError as exc:
        ctx.log.warning("The scheduled task keeps its old description (Windows said no: exit %s); "
                        "running the installer again changes it. Nothing else depends on it.", exc.returncode)
