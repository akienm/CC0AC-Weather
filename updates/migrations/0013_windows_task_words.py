"""Windows: the logon task again, for its new description (0012's DESCRIPTION): Task
Scheduler shows "At log on" beside it, and the old words, "keeps it patched", read as
"updates when you sign in". It starts the station; updates come at the setup page's time."""
import importlib.util
from pathlib import Path

PLATFORMS = ("windows",)


def apply(ctx):
    spec = importlib.util.spec_from_file_location("windows_task", Path(__file__).with_name("0012_windows_task.py"))
    task = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(task)
    task.apply(ctx)
