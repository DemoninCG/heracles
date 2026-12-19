#!/bin/sh
# F2 (plan.md): the 16k stage, then the 98k stage, each on P12 under the multi-core guard.
set -e
cd "$(dirname "$0")"
PY=/home/corban/chessmaster/.venv/bin/python
G=../../throughput/mguard.py
for stage in 16k 98k; do
  powerprofilesctl launch -p power-saver -r "Heracles F2 $stage" -- \
    $PY -B $G 1200 logs/F2-$stage.tsv $PY -B ../factorial.py run F2-$stage.json F2-$stage.jsonl
  $PY -B ../factorial.py analyze F2-$stage.json F2-$stage.jsonl F2-$stage-result.json
done
