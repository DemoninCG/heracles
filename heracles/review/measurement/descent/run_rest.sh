#!/bin/bash
# Same stages as run_all.sh, reordered after calib-short so the selected
# calibration arm is confirmed before G8's deep stage. Every stage still runs.
set -euo pipefail
cd "$(dirname "$0")"
py=/home/corban/chessmaster/.venv/bin/python
guard=../../../recursive/caller/guard.py
stage() { "$py" -B "$guard" play.py "$@" > "logs/$1.log" 2>&1; echo "$(date -Is) done $1"; }
tail --pid="$1" -f /dev/null      # the mid stage started by run_all.sh
[ -f mid.json.gz ] || { echo "$(date -Is) mid stage did not finish"; exit 1; }
echo "$(date -Is) done mid"
arm=$(awk '{print $NF}' logs/calib-selection.txt)
stage calib-mid calib-mid.json.gz "$arm"
stage calib-deep calib-deep.json.gz "$arm"
stage deep deep.json.gz
