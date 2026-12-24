#!/bin/bash
# newnet.sh NET BASE NAME: network net/NET.net (gain and bonus as in trees/x1) in the tuned tree -> trees/NAME, out/NAME; reference from the switchboard source BASE with this network -> net/src/s_NAME, suites-NAME.json
set -e; cd /home/corban/heracles/heracles/build/fast35; P=/home/corban/chessmaster/.venv/bin/python; S=/home/corban/heracles/heracles/review/measurement/v35/speed; N=$1; B=$2; M=$3; test -s net/$N.net; test ! -e net/src/s_$M
(cd net && $P -B -c "import net10; net10.build('../trees/x1', [('$N', '$N.net')])" 2>&1 | grep -v warning | cut -c1-900)
cp -r net/src/$B net/src/s_$M; cp net/src/$N/nnue_data_v33.h net/src/s_$M/; mkdir -p approx/bin/s_$M
$P - $B $M $N <<'PY'
import sys, json, subprocess as sp; sys.path.insert(0, "/home/corban/heracles/heracles/review/measurement/v35/speed"); import build as B
b, m, n = sys.argv[1:]; j = json.load(open(f"approx/bin/{b}/bundle.json")); json.dump(j | {"base": b, "net": n}, open(f"approx/bin/s_{m}/bundle.json", "w"))
sp.run(["gcc", "-O3", "-std=c99", "-w", *B.FLAGS, "-DR1=2", f"-DRX_INIT={j['mask']}", "engine_unity.c", "uci.c", "-o", f"/home/corban/heracles/heracles/build/fast35/approx/bin/s_{m}/uci"], cwd=f"net/src/s_{m}", check=True)
PY
$P -B maclanes.py $M net/src/$N/nnue_data_v33.h | tail -n 4
(cd $S && $P -B oracle38.py s_$M suites-$M.json 2>&1 | tail -n 1)
export FAST_TREE=$PWD/trees/$M SUITES=$PWD/suites-$M.json; flock scratch/mac.lock $P -B $S/build.py $M --host --mem -j 6 2>&1 | grep -v warning | tail -n 1
$P -B $S/lab.py bench $PWD/out/$M/mac.dsk --suite all -j 6 2>&1 | tail -n 2
mkdir -p approx/bin/$M; gcc -O3 -std=c99 -w $($P -c "import sys; sys.path.insert(0,'$S'); import build; print(*build.FLAGS)") -o approx/bin/$M/uci trees/$M/heracles/engine/engine_unity.c trees/$M/heracles/engine/uci.c; ls -la approx/bin/$M/uci
