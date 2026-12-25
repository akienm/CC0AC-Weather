#!/usr/bin/env bash
# Builds CC0AC-Weather-Windows.zip: install.bat + install.ps1, and uninstall.bat + uninstall.ps1.
# Attach it to the "latest" GitHub release (the README links releases/latest/download/...):
#   gh release upload 2026.10.12 CC0AC-Weather-Windows.zip --clobber
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
out="${1:-$PWD/CC0AC-Weather-Windows.zip}"
rm -f "$out"
(cd "$here" && zip -X -q "$out" install.bat install.ps1 uninstall.bat uninstall.ps1)
echo "$out"
