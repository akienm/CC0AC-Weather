"""Windows: the logon task that runs the boot loader, made from a full task definition.

0002 made it with `schtasks /SC ONLOGON`, which takes Task Scheduler's defaults: the task
won't start on battery, is stopped when a laptop comes off the charger, and is ended after
72 hours (issue #7). This replaces it under the same name, CC0AC-Weather, with none of
those, and with Task Scheduler starting it again if it fails. It runs as the user who
installed it, at their logon, with no window."""
import getpass
import os
import subprocess
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

PLATFORMS = ("windows",)
TASK = "CC0AC-Weather"
# Task Scheduler shows "At log on" beside this, which read as "updates at log on" (Akien
# 2026-12-15). The trigger starts the station; updates are checked at the setup page's time.
DESCRIPTION = ("Starts the CC0AC-Weather station when you sign in; it then runs for as long as "
               "the computer is on. It looks for updates once a day at the time on its setup page "
               "(6:00 unless you changed it), not when you sign in. "
               "https://github.com/akienm/CC0AC-Weather/blob/main/UPDATES.md")


def task_xml(command: str, arguments: str, user: str) -> str:
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo>
    <Description>{escape(DESCRIPTION)}</Description>
  </RegistrationInfo>
  <Triggers>
    <LogonTrigger>
      <Enabled>true</Enabled>
      <UserId>{escape(user)}</UserId>
    </LogonTrigger>
  </Triggers>
  <Principals>
    <Principal id="Author">
      <UserId>{escape(user)}</UserId>
      <LogonType>InteractiveToken</LogonType>
      <RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <StartWhenAvailable>true</StartWhenAvailable>
    <AllowHardTerminate>true</AllowHardTerminate>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure>
    <Enabled>true</Enabled>
  </Settings>
  <Actions Context="Author">
    <Exec>
      <Command>{escape(command)}</Command>
      <Arguments>{escape(arguments)}</Arguments>
    </Exec>
  </Actions>
</Task>
"""


def user() -> str:
    """This user's SID, which names them whatever %USERDOMAIN% says (over ssh it says WORKGROUP)."""
    try:
        out = subprocess.run(["whoami", "/user", "/fo", "csv", "/nh"], capture_output=True, text=True, timeout=30)
        sid = out.stdout.strip().rsplit(",", 1)[-1].strip('"')
        if sid.startswith("S-1-"):
            return sid
    except (OSError, subprocess.TimeoutExpired):
        pass
    return getpass.getuser()


def apply(ctx):
    python, script = ctx.bootloader_cmd[0], ctx.bootloader_cmd[1]
    pythonw = Path(python).with_name("pythonw.exe")
    exe = str(pythonw) if pythonw.exists() else python
    xml = task_xml(exe, f'"{script}" run', user())
    fd, path = tempfile.mkstemp(suffix=".xml")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(xml.encode("utf-16"))   # schtasks reads a task file as UTF-16
        ctx.run(["schtasks", "/Create", "/F", "/TN", TASK, "/XML", path], capture_output=True)
    finally:
        os.unlink(path)
    if not ctx.image:
        # Started if it isn't running; a boot loader already running carries on (IgnoreNew).
        subprocess.run(["schtasks", "/Run", "/TN", TASK], capture_output=True)
