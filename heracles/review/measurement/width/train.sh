#!/bin/bash
# W1 training (plan.md): eight new nets, one at a time, six OpenMP threads.
# Same data, file order (so the same 95/5 split) and settings as BIG20_s1/s2.
# Run under the multi-core guard, e.g.
#   powerprofilesctl launch -p power-saver -r "W1 training" -- \
#     $py -B ../throughput/mguard.py 1200 LOG.tsv bash train.sh
set -euo pipefail
DATA=/home/corban/heracles-tune-data
Q=/home/corban/heracles_review_work/qq
OUT=$DATA/width/nets
STOCK=$DATA/train_nnue                      # sha256 c69397a2... (trained BIG20_s1/s2)
PATCHED=$DATA/width/trainer/train_nnue_w1   # + trainer-codebook.patch
mkdir -p "$OUT"
cd "$OUT"
COMMON=(--data "$Q/base_E.epd" --extra "$Q/targeted_E.epd" --extra "$Q/main_E.epd"
        --extra "$DATA/sf/big_avg_part00.epd" --extra "$DATA/sf/big_avg_part01.epd"
        --extra "$DATA/sf/big_avg_part02.epd" --matskip --epochs 40 --batch 16384 --wd 5e-5)

train() {   # NAME EXE SEED ARGS...
    local name=$1 exe=$2 seed=$3
    shift 3
    if [ -e "$name.bin" ]; then echo "skip $name (exists)"; return; fi
    echo "$(date -Is) start $name"
    OMP_NUM_THREADS=6 "$exe" "${COMMON[@]}" --seed "$seed" "$@" --save "$name.tmp.bin" > "$name.log" 2>&1
    [ -e "$name.tmp.bin.cb" ] && mv "$name.tmp.bin.cb" "$name.bin.cb"
    mv "$name.tmp.bin" "$name.bin"
    echo "$(date -Is) done $name: $(grep 'Float val MSE' "$name.log")"
}

for s in 1 2; do
    train "N40_s$s"  "$STOCK"   "$s" --H 40
    train "W64_s$s"  "$STOCK"   "$s" --H 64
    train "W64q_s$s" "$PATCHED" "$s" --H 64 --qat 10 --codebook 32
    train "W80q_s$s" "$PATCHED" "$s" --H 80 --qat 10 --codebook 32
done
echo "$(date -Is) all done"
sha256sum ./*.bin ./*.cb
