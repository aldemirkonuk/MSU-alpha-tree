#!/bin/sh
# Stops the market collector agent and removes its plist. Collected data, logs and the virtual
# environment stay where they are (remove ~/MSU-Alpha-3-private/venv-markets by hand to free the space).
set -eu
LABEL=com.msualpha.markets
TARGET="$HOME/Library/LaunchAgents/$LABEL.plist"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null && echo "stopped: $LABEL" || echo "was not loaded: $LABEL"
rm -f "$TARGET"
echo "removed: $TARGET"
