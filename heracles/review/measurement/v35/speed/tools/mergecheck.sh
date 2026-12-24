#!/bin/bash
# mergecheck.sh COMMIT NAME: fast-forward the exact line to Astra's COMMIT, then 299 emulator searches and the host checks at the same time
set -e; export SUITES=/home/corban/heracles/heracles/build/fast35/suites-c3q.json; S=/tmp/claude-1000/s/700687860480/scratchpad; P=/home/corban/chessmaster/.venv/bin/python; cd /home/corban/heracles/heracles/build/fast35/work
git fetch -q ../astra '+refs/heads/*:refs/remotes/astra/*'; git log --oneline HEAD..$1; git merge -q --ff-only $1; git log --oneline -1
cd /home/corban/heracles/heracles/review/measurement/v35/speed; $P -B hostcheck.py > $S/hc_$2.txt 2>&1 & h=$!
cd /home/corban/heracles/heracles/review/measurement/v35/speed; $P -B build.py $2 --bench all -j 3 2>&1 | tail -2
cd /home/corban/heracles/heracles/build/fast35; E=work/heracles/engine; $P -B work/heracles/mac/nnue_lanes.py $E/nnue_data_v33.h --verify $E/nnue_lanes.h
wait $h; tail -1 $S/hc_$2.txt
