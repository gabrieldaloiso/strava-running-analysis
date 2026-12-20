#!/bin/bash
# Entry point of the hourly launchd agent.
# It runs the scheduled refresh and shows a macOS notification on any failure.
# This includes the case where Python itself cannot start.

cd "$(dirname "$0")/../.." || exit 1
out=$(mktemp)
trap 'rm -f "$out"' EXIT

.venv/bin/python -m running.pipeline --scheduled | tee "$out"
code=${PIPESTATUS[0]}

if [ "$code" -ne 0 ]; then
    # The pipeline prints its own reason. Without one, it never started or it crashed.
    reason=$(grep -E '^(refresh failed|no network)' "$out" | tail -1)
    reason=${reason:-"refresh could not start or crashed, exit code $code"}
    echo "$(date '+%Y-%m-%d %H:%M:%S') $reason" >&2
    osascript -e 'on run argv' \
        -e 'display notification (item 1 of argv) with title "strava-running-analysis"' \
        -e 'end run' "$reason"
fi
exit "$code"
