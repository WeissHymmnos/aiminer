#!/bin/bash
# Consolidated AIMiner status check
# Usage: bash scripts/check_status.sh [log_path]
#        bash scripts/check_status.sh --require-running [log_path]
# If log_path omitted, uses the latest hermes_*.log
#
# Exit codes:
#   0 - a manager process is running (or --require-running was not given)
#   1 - --require-running was given and no manager process was found
set -uo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

require_running=0
if [[ "${1:-}" == "--require-running" ]]; then
    require_running=1
    shift
fi

# Match every documented launch path: `python -m aiminer.manager`, the legacy
# `python manager.py`, and the installed `aiminer-manager` console script.
main_pid=$(
    pgrep -f 'aiminer\.manager|aiminer-manager|python[0-9.]* .*manager\.py' \
        | head -1
)

if [ -z "$main_pid" ]; then
    echo "NOT_RUNNING"
    python scripts/hermes_auto_runner.py status 2>&1 || true
    if [ "$require_running" -eq 1 ]; then
        exit 1
    fi
    exit 0
fi

# Process info
ps -o pid,%cpu,%mem,rss,etime -p "$main_pid" --no-headers 2>/dev/null

# Total resource usage across all children
pstree -p "$main_pid" 2>/dev/null | grep -oP '\d+' | sort -u | while read -r p; do
    ps -o rss= -p "$p" 2>/dev/null
done | awk '{s+=$1} END{print NR, "procs,", s/1024, "MB"}'

# Iteration progress
log="${1:-$(ls -t logs/hermes_*.log 2>/dev/null | head -1)}"
if [ -n "$log" ] && [ -f "$log" ]; then
    echo "---ITER---"
    grep -oP 'iteration \d+' "$log" | sort -t' ' -k2 -n | uniq -c | sort -rn
    echo "---ERR---"
    grep -ciE 'Request timed out|error|traceback|warning|failed' "$log" 2>/dev/null || echo "0"

    # Auto-append errors to daily error log
    errlog="results/error_log_$(date +%Y%m%d).txt"
    new_errors=$(grep -iE 'error|traceback|warning|failed|timeout' "$log" \
        | grep -v 'INFO' || true)
    if [ -n "$new_errors" ]; then
        existing_count=0
        if [ -f "$errlog" ]; then
            existing_count=$(wc -l < "$errlog")
        fi
        echo "$new_errors" | while read -r line; do
            grep -qF -- "$line" "$errlog" 2>/dev/null \
                || echo "$line" >> "$errlog"
        done
        new_count=$(wc -l < "$errlog")
        echo "ERR_LOG: $errlog ($new_count lines, was $existing_count)"
    fi
fi
