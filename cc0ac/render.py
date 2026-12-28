"""
Run render.js on the station (SPEC.md 3.5.1): the same renderer the browser runs,
started with the qjs we carry (vendor/qjs). Filelets and values in, HTML out.

    out = render({"files": {...}, "units": {...}, "values": {...}, "root": "dashboard",
                  "surface": "dashboard"})
    out["html"], out["used"], out["errors"]
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent.parent
QJS = HERE / "vendor" / "qjs" / "qjs.com"
QJS_SHA256 = "5227dee858f1c3a8fac58ab46fc36c0da223f40c75526b35bd349bbfaf6e7bf8"   # QuickJS-ng v0.19.0
RENDER_JS = HERE / "render.js"
SKY_JS = HERE / "sky.js"          # the sun and moon, included before the renderer (qjs -I)
TIMEOUT_S = 20

_checked: dict[Path, bool] = {}


class RenderError(RuntimeError):
    pass


def _check(qjs: Path) -> None:
    """The qjs we carry, exactly as released, or nothing runs."""
    if _checked.get(qjs):
        return
    try:
        digest = hashlib.sha256(qjs.read_bytes()).hexdigest()
    except OSError as e:
        raise RenderError(f"can't read {qjs}: {e}") from e
    if digest != QJS_SHA256:
        raise RenderError(f"{qjs} isn't the qjs this station carries (SHA-256 {digest[:12]}…); not running it")
    _checked[qjs] = True


def command(qjs: Path = QJS) -> list[str]:
    """How to start it here. The one-file build is a Windows program and a shell script at
    once: Windows runs it, Linux and Mac start it through sh (a direct start is refused)."""
    return [str(qjs)] if os.name == "nt" else ["sh", str(qjs)]


def render(job: dict[str, Any], qjs: Path = QJS, script: Path = RENDER_JS) -> dict[str, Any]:
    _check(qjs)
    try:
        run = subprocess.run(command(qjs) + ["--std", "-I", str(SKY_JS), str(script)], input=json.dumps(job, default=str),
                             capture_output=True, text=True, encoding="utf-8", timeout=TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RenderError(f"qjs didn't run: {e}") from e
    if run.returncode != 0:
        raise RenderError(f"qjs stopped (exit {run.returncode}): {run.stderr.strip()[:300]}")
    try:
        return json.loads(run.stdout)
    except ValueError as e:
        raise RenderError(f"qjs gave back something that isn't JSON: {run.stdout[:200]!r}") from e
