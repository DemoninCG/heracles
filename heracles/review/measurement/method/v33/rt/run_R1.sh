#!/bin/sh
# R1 (plan.md): lite vs X01, then full vs X01, cyclic 40/2 on Max Plus, P12, one power-saver hold.
cd "$(dirname "$0")/.."
PY=/home/corban/chessmaster/.venv/bin/python
G=../../throughput/mguard.py
$PY -B $G 1200 rt/R1-lite.tsv $PY -B rt_match.py run R1-lite /home/corban/heracles-method/heracles/build/tune/lite/mac.dsk /home/corban/heracles-method/heracles/build/tune/x01chk/mac.dsk 27000 27500 rt/R1-lite.jsonl
$PY -B $G 1200 rt/R1-full.tsv $PY -B rt_match.py run R1-full /home/corban/heracles-method/heracles/build/tune/v33b/mac.dsk /home/corban/heracles-method/heracles/build/tune/x01chk/mac.dsk 27000 27500 rt/R1-full.jsonl
