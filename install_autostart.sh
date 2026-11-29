#!/usr/bin/env bash
set -e

# ==============================================================================
# LinkedIn Connector Bot - Background Service Installer (launchd)
# ==============================================================================
# Installs a permanent macOS background daemon (LaunchAgent) that runs 24/7.
# Survives system reboots, user logouts, and terminal/Antigravity closures.
# If the service ever crashes, macOS launchd will automatically restart it.
# ==============================================================================

SERVICE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
PYTHON_BIN="$SERVICE_DIR/.venv/bin/python"
PLIST_PATH="$HOME/Library/LaunchAgents/com.user.linkedin-connector-bot.plist"

echo "=== Installing LinkedIn Connector Bot Background Daemon ==="

# 1. Clean up legacy macOS Login Item if registered
echo "Removing legacy macOS Login Item (if present)..."
osascript -e 'tell application "System Events"
    try
        delete (every login item whose name is "LinkedIn Bot")
    end try
end tell' 2>/dev/null || true

# 2. Unload any existing launchd job
echo "Unloading any existing launchd job..."
launchctl bootout gui/$(id -u)/com.user.linkedin-connector-bot 2>/dev/null || true
launchctl unload "$PLIST_PATH" 2>/dev/null || true
rm -f "$PLIST_PATH"

# 3. Verify python binary
if [ ! -f "$PYTHON_BIN" ]; then
    echo "ERROR: Virtual environment python not found at $PYTHON_BIN"
    exit 1
fi

# 4. Generate LaunchAgent plist file
echo "Generating launchd plist at $PLIST_PATH..."
cat << EOF > "$PLIST_PATH"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.user.linkedin-connector-bot</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PYTHON_BIN</string>
        <string>-m</string>
        <string>uvicorn</string>
        <string>main:app</string>
        <string>--host</string>
        <string>127.0.0.1</string>
        <string>--port</string>
        <string>8000</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$SERVICE_DIR</string>
    <key>RunAtLoad</key>
    <true/>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>$SERVICE_DIR/bot.log</string>
    <key>StandardErrorPath</key>
    <string>$SERVICE_DIR/bot.log</string>
</dict>
</plist>
EOF

# 5. Load and start the background service
echo "Loading and starting LaunchAgent..."
launchctl load -w "$PLIST_PATH"

# 6. Verify health
echo "Verifying server status on http://127.0.0.1:8000..."
ACTIVE=0
for i in {1..20}; do
    if curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:8000/" 2>/dev/null | grep -q "200\|303"; then
        ACTIVE=1
        break
    fi
    sleep 0.5
done

if [ $ACTIVE -eq 1 ]; then
    echo "✓ LinkedIn Connector Bot is RUNNING as a 24/7 background daemon!"
    echo "✓ LaunchAgent active: $PLIST_PATH"
    echo "✓ You can freely quit Antigravity and close your terminal; the bot will stay running."
    echo "✓ Every day at scheduled hours (default 9:00 AM), the bot will send your invitations automatically."
    echo "✓ Open http://127.0.0.1:8000 in your browser to view the live dashboard."
else
    echo "⚠️ Daemon loaded, but server did not respond on port 8000 within 10s. Check $SERVICE_DIR/bot.log."
fi

echo "=== Setup Complete! ==="
