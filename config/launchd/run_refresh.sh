#!/bin/bash
# Entry point of the hourly launchd agent.
# It runs the scheduled refresh and shows a macOS notification on the first failure of the day.
# Later failures that day only go to the logs.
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
    today=$(date '+%Y-%m-%d')
    notified=logs/last_failure_notified
    [ "$(cat "$notified" 2>/dev/null)" = "$today" ] && exit "$code"
    osascript -e 'on run argv' \
        -e 'display notification (item 1 of argv) with title "strava-running-analysis"' \
        -e 'end run' "$reason" && mkdir -p logs && echo "$today" > "$notified"
fi
exit "$code"
