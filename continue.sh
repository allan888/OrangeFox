#!/usr/bin/env bash
# Wait for the initial repo process if one is already running.
set -e
cd "$HOME/pd2339-fox"
here=$(cd "$(dirname "$(realpath "$0")")" && pwd)
exec 8>pipeline.lock
flock -n 8 || exit 2
trap 'echo "exit=$?" >> pipeline.log' EXIT
exec >>pipeline.log 2>&1
date
if [[ ${1:-} =~ ^[0-9]+$ ]]; then
    echo "Waiting for initial repo sync PID $1"
    while [ -r "/proc/$1/cmdline" ] && grep -aqF "$PWD/src/.repo/repo/main.py" "/proc/$1/cmdline"; do
        sleep 15
    done
    if grep -qF 'repo sync has finished successfully' sync.log; then
        touch base-ready
    fi
fi
echo "Starting build.sh"
env -i HOME="$HOME" USER="$USER" LANG=C.UTF-8 PATH=/usr/local/bin:/usr/bin:/bin bash "$here/build.sh"
echo "Layout check passed"
