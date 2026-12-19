#!/bin/bash
# D1 and D1b in priority order, each stage under the thermal guard.
set -euo pipefail
cd "$(dirname "$0")"
py=/home/corban/chessmaster/.venv/bin/python
guard=../../../recursive/caller/guard.py
stage() { "$py" -B "$guard" play.py "$@" > "logs/$1.log" 2>&1; echo "$(date -Is) done $1"; }
stage short short.json.gz
stage calib-short calib-short.json.gz
arm=$("$py" -B -c "import sys; sys.path.insert(0, '.'); from play import selected; print(selected())")
echo "$(date -Is) calib arm by plan-b.md rule: $arm" | tee logs/calib-selection.txt
stage mid mid.json.gz
stage calib-mid calib-mid.json.gz "$arm"
stage deep deep.json.gz
stage calib-deep calib-deep.json.gz "$arm"
