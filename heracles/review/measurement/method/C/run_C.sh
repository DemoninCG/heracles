#!/bin/sh
# Confirmation C (F2 plan, decision 4): the package of 98k candidates against X01, P12.
cd "$(dirname "$0")"
PY=/home/corban/chessmaster/.venv/bin/python
G=../../throughput/mguard.py
$PY -B make_C.py C.json
rc=$?
if [ $rc -eq 3 ]; then echo "no candidates: C does not run"; exit 0; fi
[ $rc -eq 0 ] || exit $rc
powerprofilesctl launch -p power-saver -r "Heracles C" -- \
  $PY -B $G 1200 logs/C.tsv $PY -B ../confirm.py run C.json C.jsonl
$PY -B ../confirm.py decide C.json C.jsonl C-result.json
