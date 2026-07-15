#!/usr/bin/env bash
# rollback.sh — restore session.json + config.json from .bak files
#
# Use this if the cron job wrote a broken session and the desktop app
# is stuck on the login screen.

set -e

ROAM="/mnt/c/Users/taras/AppData/Roaming/Wispr Flow"
SESSION="$ROAM/session.json"
CONFIG="$ROAM/config.json"

if [ ! -f "$SESSION.bak" ] || [ ! -f "$CONFIG.bak" ]; then
    echo "ERROR: .bak files not found in $ROAM"
    exit 1
fi

echo "Rolling back session.json from .bak"
cp "$SESSION.bak" "$SESSION"

echo "Rolling back config.json from .bak"
cp "$CONFIG.bak" "$CONFIG"

echo "Restarting Wispr Flow..."
powershell.exe -NoProfile -Command 'Get-Process -Name "Wispr Flow" -ErrorAction SilentlyContinue | Stop-Process -Force' || true
sleep 2
powershell.exe -NoProfile -Command 'Start-Process -FilePath "C:\Users\taras\AppData\Local\WisprFlow\app-1.6.30\Wispr Flow.exe"'

echo "Done. Wispr Flow should now be back to the previous account."
