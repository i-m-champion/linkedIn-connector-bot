#!/usr/bin/env bash
# ==============================================================================
# LinkedIn Connector Bot - Background Service Uninstaller
# ==============================================================================

PLIST_PATH="$HOME/Library/LaunchAgents/com.user.linkedin-connector-bot.plist"

echo "=== Uninstalling LinkedIn Connector Bot Background Daemon ==="

# 1. Unload and remove LaunchAgent plist
echo "Unloading and removing LaunchAgent..."
launchctl bootout gui/$(id -u)/com.user.linkedin-connector-bot 2>/dev/null || true
launchctl unload "$PLIST_PATH" 2>/dev/null || true
rm -f "$PLIST_PATH"

# 2. Remove from macOS Login Items if present
echo "Cleaning up macOS Login Items..."
osascript -e 'tell application "System Events"
    try
        delete (every login item whose name is "LinkedIn Bot")
    end try
end tell' 2>/dev/null || true

# 3. Terminate any residual server process
PORT=8000
OLD_PID=$(lsof -t -i :"$PORT" 2>/dev/null || true)
if [ -n "$OLD_PID" ]; then
    echo "Stopping bot process on port $PORT (PID: $OLD_PID)..."
    kill -9 $OLD_PID 2>/dev/null || true
fi

echo "✓ LinkedIn Connector Bot service has been uninstalled."
echo "=== Done ==="
