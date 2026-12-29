# CC0AC-Weather on Windows 10 or 11. Download CC0AC-Weather-Windows.zip from the
# latest release, unzip it, and double-click install.bat (not as administrator).
#
# or, from a copy of the repository:   powershell -ExecutionPolicy Bypass -File setup\install.ps1 -Source .
#
# It installs Python for you if it is missing (winget), then hands over to the boot
# loader (updates\bootloader.py, UPDATES.md), which downloads the newest release,
# adds a task that starts the station when you log on, and keeps it patched. Safe
# to run again: an existing config.ini is never touched.
#
# Everything goes in %LOCALAPPDATA%\CC0AC-Weather; settings in
# %LOCALAPPDATA%\CC0AC-Weather\station\.cc0ac-weather\config.ini.
# Windows can't take the AcuRite hub's cable: the setup page points the hub at
# this computer over the house network instead ("Find my hub"), or it uses the
# radio dongle, console uploads, or the internet's weather.
#
# One question needs an administrator (Windows asks "Do you want to allow this
# app to make changes?"): a firewall rule letting the hub (port 443) and the
# house's phones (port 12345) reach the station, from the house network only.
param(
    [string]$Source = "",   # install the program from this folder instead of downloading a release
    [string]$Tag = ""       # install this release (default: the newest)
)
$ErrorActionPreference = "Stop"
$Raw = "https://raw.githubusercontent.com/akienm/CC0AC-Weather/main"
$Root = Join-Path $env:LOCALAPPDATA "CC0AC-Weather"
$StationHome = Join-Path $Root "station"
$Config = Join-Path $StationHome ".cc0ac-weather\config.ini"

function Find-Python {
    # The "python" in a fresh Windows only opens the Microsoft Store, so each one is asked to run.
    # A broken one's error text mustn't stop the install (Windows PowerShell stops at it under "Stop").
    $ErrorActionPreference = "Continue"
    $found = @()
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) { $found += (& py -3 -c "import sys; print(sys.executable)" 2>&1 | Where-Object { $_ -is [string] }) }
    $found += (Get-Command python -All -ErrorAction SilentlyContinue | ForEach-Object { $_.Source })
    $found += (Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
               Sort-Object FullName -Descending | ForEach-Object { $_.FullName })
    foreach ($p in $found) {
        if (-not $p) { continue }
        $out = & $p -c "import sys, ssl, sqlite3; print(sys.version_info >= (3, 9))" 2>&1 | Where-Object { $_ -is [string] }
        if ($out -eq "True") { return $p }
    }
    return $null
}

Write-Host "Installing CC0AC-Weather for: windows"
$python = Find-Python
if (-not $python) {
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        Write-Host "`n== Python (from winget)"
        winget install --id Python.Python.3.12 --scope user --silent --accept-package-agreements --accept-source-agreements
        $python = Find-Python
    }
    if (-not $python) {
        # No winget (an older Windows 10, or no one logged on): python.org's own installer, for this user only.
        Write-Host "`n== Python (from python.org)"
        $arch = if ($env:PROCESSOR_ARCHITECTURE -eq "ARM64") { "arm64" } else { "amd64" }
        $setup = Join-Path ([IO.Path]::GetTempPath()) "python-3.12.10-$arch.exe"
        Invoke-WebRequest -UseBasicParsing -Uri "https://www.python.org/ftp/python/3.12.10/python-3.12.10-$arch.exe" -OutFile $setup
        Start-Process $setup -Wait -ArgumentList @("/quiet", "InstallAllUsers=0", "PrependPath=1",
                                                   "Include_launcher=0", "Include_test=0", "Shortcuts=0")
        Remove-Item $setup -ErrorAction SilentlyContinue
        $python = Find-Python
    }
    if (-not $python) { throw "Python was installed but can't be found yet. Open a new PowerShell window and run this again." }
}
Write-Host "Python: $python"

# A logon task this user can't replace, or an update after it (issue #8): one left by an install
# from an administrator window, or one from another Windows account, which this user can't even
# see (issue #9: Windows answered "Access is denied" and the install stopped). Task names are one
# per computer, and only one station can run on a computer, so with the user's Yes it goes and
# the boot loader makes it again as this user. A task only switched off is switched back on.
# Task Scheduler's own codes tell the cases apart in any language: 0x80070005, there but not
# this user's to see; 0x80070002, none.
function Get-TaskState {
    $svc = New-Object -ComObject Schedule.Service
    $svc.Connect()
    try { $null = $svc.GetFolder("\").GetTask("CC0AC-Weather"); return "mine" }
    catch {
        $code = $_.Exception.HResult
        if ($_.Exception.InnerException) { $code = $_.Exception.InnerException.HResult }
        if ($code -eq -2147024891) { return "hidden" }   # 0x80070005, access denied
        return "none"
    }
}
$taskState = Get-TaskState
$replace = $taskState -eq "hidden"
if ($taskState -eq "mine") {
    # (Through cmd: Windows PowerShell stops this script at a native command's error text.)
    cmd /c "schtasks /Change /TN CC0AC-Weather /ENABLE >nul 2>&1"
    $replace = $LASTEXITCODE -ne 0
}
if ($replace) {
    Write-Host "`n== The old start-up task"
    if ($taskState -eq "hidden") {
        Write-Host "This computer has a CC0AC-Weather start-up task from another Windows account or an administrator window."
    }
    Write-Host "Windows will ask whether to allow changes: say Yes, so the old start-up task can be replaced."
    try {
        # Ended first, so the boot loader it started doesn't run on beside the new task's.
        Start-Process cmd -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList @(
            "/c", "schtasks /End /TN CC0AC-Weather & schtasks /Delete /TN CC0AC-Weather /F")
        Remove-Item (Join-Path $Root "running") -ErrorAction SilentlyContinue
    } catch {
        Write-Host "The old task stays (the question was answered No)."
    }
}
Write-Host "`n== The boot loader"
$work = Join-Path ([IO.Path]::GetTempPath()) ("cc0ac-install-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $work | Out-Null
try {
    $bootloader = Join-Path $work "bootloader.py"
    if ($Source) {
        $Source = (Resolve-Path $Source).Path
        Copy-Item (Join-Path $Source "updates\bootloader.py") $bootloader
    } else {
        Invoke-WebRequest -UseBasicParsing -Uri "$Raw/updates/bootloader.py" -OutFile $bootloader
    }
    $blArgs = @($bootloader, "install", "--platform", "windows", "--root", $Root, "--config", $Config,
              "--home", $StationHome, "--python", $python)
    if ($Source) { $blArgs += @("--from", $Source) }
    if ($Tag) { $blArgs += @("--tag", $Tag) }
    & $python @blArgs
    $started = $LASTEXITCODE -ne 3   # 3: installed, but the station didn't start
    if ($LASTEXITCODE -ne 0 -and $started) { throw "The boot loader stopped (exit $LASTEXITCODE); its log is $Root\updates.log" }
} finally {
    Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue
}

$RuleName = "CC0AC-Weather"
if (-not (Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue)) {
    Write-Host "`n== The firewall"
    Write-Host "Windows will ask whether to allow changes: say Yes, so the hub and your phone can reach the station."
    $rule = "New-NetFirewallRule -DisplayName '$RuleName' -Direction Inbound -Action Allow -Protocol TCP " +
            "-LocalPort 443,12345 -RemoteAddress LocalSubnet -Profile Any | Out-Null"
    try {
        Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList @(
            "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $rule)
    } catch {
        Write-Host "No firewall rule (the question was answered No). The hub and phones can't reach this"
        Write-Host "computer until it's added: run this install line again and answer Yes."
    }
}

if (-not $started) {
    Write-Host @"

Installed, but the station didn't start. Its logs: $Root\updates.log and $Root\station.log
Start it by hand:   schtasks /Run /TN CC0AC-Weather
or, to watch it run in this window (Ctrl+C stops it):
                    & "$python" "$Root\bootloader.py" run
"@
} else {
Write-Host @"

All set. The station is running, and starts each time you log on (Task Scheduler runs
the task CC0AC-Weather). The setup page opens in your browser now; if it doesn't:

    http://localhost:12345/setup

If Windows asks whether Python may use the network, say yes for private networks,
so phones and other computers in the house can see the dashboard.

Status:   & "$python" "$Root\bootloader.py" status
Start:    schtasks /Run /TN CC0AC-Weather      Stop: schtasks /End /TN CC0AC-Weather
How updates work: https://github.com/akienm/CC0AC-Weather/blob/main/UPDATES.md
"@
    Start-Sleep -Seconds 3
    Start-Process "http://localhost:12345/setup"
}
