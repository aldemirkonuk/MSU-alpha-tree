#!/bin/sh
# Installs the market collector as a launchd user agent (label com.msualpha.markets) that keeps
# `python -m msu_alpha.markets run` alive: started at login, restarted after a crash or a reboot.
#   tools/markets/install_agent.sh            prepare the environment, write the plist, load the agent
#   tools/markets/install_agent.sh --no-load  prepare everything, write the plist next to the data only
# No key and no private path is stored in this repository; paths are worked out from $HOME at install time.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
PRIVATE="${MSU_PRIVATE_ROOT:-$HOME/MSU-Alpha-3-private}"
ROOT="$PRIVATE/markets"
VENV="$PRIVATE/venv-markets"
LABEL=com.msualpha.markets
TARGET="$HOME/Library/LaunchAgents/$LABEL.plist"

mkdir -p "$ROOT/logs" "$ROOT/launchd"
if [ ! -x "$VENV/bin/python" ]; then
    uv venv --quiet --python 3.12 "$VENV"
fi
uv pip install --quiet --python "$VENV/bin/python" "pyyaml>=6" "pyarrow>=15"
"$VENV/bin/python" -c "import yaml, pyarrow"
if [ ! -f "$ROOT/host.yaml" ]; then
    printf '%s\n' "# Which sources this Mac collects. Only \`enabled\` can be set here; the decision text lives in" \
        "# config/markets.yaml, and a source whose decision is pending or blocked stays refused." \
        "sources: {}" > "$ROOT/host.yaml"
fi
sed -e "s|@LAUNCHER@|$HERE/run_collector.sh|g" -e "s|@REPO@|$REPO|g" -e "s|@LOGS@|$ROOT/logs|g" \
    "$HERE/$LABEL.plist.template" > "$ROOT/launchd/$LABEL.plist"
plutil -lint "$ROOT/launchd/$LABEL.plist" >/dev/null
chmod +x "$HERE/run_collector.sh"
if [ "${1:-}" = "--no-load" ]; then
    echo "prepared, not loaded: $ROOT/launchd/$LABEL.plist"
    exit 0
fi
mkdir -p "$HOME/Library/LaunchAgents"
cp "$ROOT/launchd/$LABEL.plist" "$TARGET"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$TARGET"
sleep 2
launchctl print "gui/$(id -u)/$LABEL" | grep -E "^[[:space:]]*(state|pid|last exit code) =" || true
echo "loaded: $LABEL. Log: $ROOT/logs/collector.log"
