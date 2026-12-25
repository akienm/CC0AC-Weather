# CC0AC-Weather for Windows: uninstall. Run by uninstall.bat (double-click it).
#
# In order: the hub goes back to AcuRite (so the AcuRite app keeps working), the
# station stops, its start-at-logon task and firewall rule go, and the program is
# deleted from %LOCALAPPDATA%\CC0AC-Weather. Your readings and settings are kept
# (in ...\CC0AC-Weather\station) unless you answer D, so installing again carries
# on from them. The boot loader does the work: bootloader.py uninstall.
$ErrorActionPreference = "Continue"   # Windows PowerShell 5.1 stops on a program's error output otherwise
$Root = Join-Path $env:LOCALAPPDATA "CC0AC-Weather"
$RuleName = "CC0AC-Weather"

function Admin([string]$command) {
    # One "allow changes?" question; False if it was answered No.
    try {
        Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden -ArgumentList @(
            "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $command)
        return $true
    } catch { return $false }
}

$settings = Join-Path $Root "bootloader.json"
if (-not (Test-Path $settings)) {
    Write-Host "CC0AC-Weather isn't installed for this Windows user (no $settings)."
    exit 0
}
$python = (Get-Content $settings -Raw | ConvertFrom-Json).python
if (-not $python -or -not (Test-Path $python)) { $python = "python" }

Write-Host "This removes CC0AC-Weather from this computer. First it sends your hub back to AcuRite."
Write-Host "Keep your readings and settings, so installing again carries on from them?"
$answer = Read-Host "  Enter = keep them, D = delete them too, Q = stop here"
if ($answer -match '^[Qq]') { exit 0 }
$blArgs = @((Join-Path $Root "bootloader.py"), "uninstall", "--root", $Root)
if ($answer -match '^[Dd]') { $blArgs += "--everything" }

Set-Location $env:USERPROFILE
& $python @blArgs
$code = $LASTEXITCODE
if ($code -eq 5) {
    Write-Host "`nWindows will ask whether to allow changes: say Yes, to remove the task that starts the station."
    $null = Admin "schtasks /End /TN CC0AC-Weather; schtasks /Delete /TN CC0AC-Weather /F"
    & $python @blArgs
    $code = $LASTEXITCODE
}
if ($code -eq 0 -or $code -eq 2) {
    if (Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue) {
        Write-Host "`nWindows will ask whether to allow changes: say Yes, to remove the station's firewall rule."
        if (-not (Admin "Remove-NetFirewallRule -DisplayName '$RuleName'")) {
            Write-Host "The firewall rule '$RuleName' stays (the question was answered No). It lets the house"
            Write-Host "network reach ports 443 and 12345; Windows Defender Firewall's Inbound Rules can delete it."
        }
    }
}
Write-Host ""
pause
