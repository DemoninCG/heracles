#!/bin/sh
# F1 (plan.md): the 16k stage, then the 98k stage, each on P12 under the multi-core guard.
set -e
cd "$(dirname "$0")"
PY=/home/corban/chessmaster/.venv/bin/python
G=../../throughput/mguard.py
for stage in 16k 98k; do
  powerprofilesctl launch -p power-saver -r "Heracles F1 $stage" -- \
    $PY -B $G 1200 logs/F1-$stage.tsv $PY -B ../factorial.py run F1-$stage.json F1-$stage.jsonl
  $PY -B ../factorial.py analyze F1-$stage.json F1-$stage.jsonl F1-$stage-result.json
done
