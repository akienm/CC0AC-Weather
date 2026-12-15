"""Windows: no console windows for the station's own helper programs (arp, the backup,
diagnostics). The boot loader has the same function for what it starts."""
from __future__ import annotations

import subprocess
import sys
from typing import Any


def hide_child_windows() -> None:
    """On Windows, every program this one starts from now on gets no window. A program
    started from a windowless one (pythonw, a scheduled task) otherwise opens a console
    window of its own: the readings check flashed one up every minute (akiendell 2026-12-15)."""
    if sys.platform != "win32" or getattr(subprocess.Popen.__init__, "hides_windows", False):
        return
    plain = subprocess.Popen.__init__

    def quiet(self: subprocess.Popen, *args: Any, creationflags: int = 0, **kw: Any) -> None:
        plain(self, *args, creationflags=creationflags | subprocess.CREATE_NO_WINDOW, **kw)

    quiet.hides_windows = True   # type: ignore[attr-defined]
    subprocess.Popen.__init__ = quiet   # type: ignore[method-assign]
