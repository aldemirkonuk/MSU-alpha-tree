#!/bin/sh
# Starts the market collector (python -m msu_alpha.markets "$@") from its own small virtual environment.
# The CBBD key is read from the macOS login keychain into the environment of this one process and nowhere
# else: it is never written to a file, a log, the plist or this repository, and it is never printed.
#   keychain item: account "msu-alpha", service "CBBD_API_KEY"
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../.." && pwd)
PRIVATE="${MSU_PRIVATE_ROOT:-$HOME/MSU-Alpha-3-private}"
PY="$PRIVATE/venv-markets/bin/python"
if [ ! -x "$PY" ]; then
    echo "virtual environment missing: run tools/markets/install_agent.sh" >&2
    exit 78
fi
if [ -z "${CBBD_API_KEY:-}" ]; then
    if KEY=$(/usr/bin/security find-generic-password -a msu-alpha -s CBBD_API_KEY -w 2>/dev/null) && [ -n "$KEY" ]; then
        CBBD_API_KEY=$KEY
        export CBBD_API_KEY
    else
        echo "CBBD key not readable from the keychain (item missing or keychain locked): cbbd waits for it" >&2
    fi
    unset KEY
fi
# TLS certificates are checked against the system's own bundle (the python.org build ships none).
if [ -z "${SSL_CERT_FILE:-}" ] && [ -r /etc/ssl/cert.pem ]; then
    SSL_CERT_FILE=/etc/ssl/cert.pem
    export SSL_CERT_FILE
fi
PYTHONPATH="$REPO/src"
PYTHONUNBUFFERED=1
export PYTHONPATH PYTHONUNBUFFERED
cd "$REPO"
exec "$PY" -m msu_alpha.markets "$@"
