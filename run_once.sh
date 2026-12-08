#!/usr/bin/env bash
set -u

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] ERROR: Failed to enter directory $SCRIPT_DIR" >> etl.log
  exit 1
}

# If you use a virtual environment, uncomment and point to its python.exe:
# PYTHON_BIN="$SCRIPT_DIR/.venv/Scripts/python.exe"
PYTHON_BIN="${PYTHON_BIN:-python}"

LOCK_DIR="$SCRIPT_DIR/.weather_etl.lock"
if ! mkdir "$LOCK_DIR" 2>/dev/null; then
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] SKIP: Previous Weather ETL run is still in progress." >> etl.log
  exit 0
fi

trap 'rm -rf "$LOCK_DIR" 2>/dev/null' EXIT INT TERM

START_TS=$(date '+%Y-%m-%d %H:%M:%S')
echo "[$START_TS] Scheduled run started..." >> etl.log

"$PYTHON_BIN" -u main.py >> etl.log 2>&1
EXIT_CODE=$?

END_TS=$(date '+%Y-%m-%d %H:%M:%S')
if [ "$EXIT_CODE" -eq 0 ]; then
  echo "[$END_TS] Scheduled run finished successfully." >> etl.log
else
  echo "[$END_TS] ERROR: main.py exited with status $EXIT_CODE." >> etl.log
fi

exit "$EXIT_CODE"