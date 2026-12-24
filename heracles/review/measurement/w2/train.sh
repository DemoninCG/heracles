#!/bin/bash
# BIG20, exactly the W1 stock trainer and order. Run under mguard.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
out=$here/../../../build/w2/nets
data=/home/corban/heracles-tune-data
q=/home/corban/heracles_review_work/qq
trainer=$data/train_nnue
[[ $(< /proc/self/cgroup) == *"/heracles-multi.slice/heracles-multi-job-"* ]]
echo "c69397a2e4907a7b0eb0580a05e44a10b571db5af42f32fa36befe7528957250  $trainer" | sha256sum -c -
mkdir -p "$out"
cd "$out"
inputs=(--data "$q/base_E.epd" --extra "$q/targeted_E.epd" --extra "$q/main_E.epd"
        --extra "$data/sf/big_avg_part00.epd" --extra "$data/sf/big_avg_part01.epd"
        --extra "$data/sf/big_avg_part02.epd")
if (( $# == 0 )); then set -- 80 96; fi
for width in "$@"; do
    [[ $width =~ ^(80|96|112|128)$ ]]
    for seed in ${W2_SEEDS:-1 2}; do
        [[ $seed == 1 || $seed == 2 ]]
        name=W${width}_s$seed
        if [[ ! -f $name.bin ]]; then
            echo "$(date -Is) start $name"
            OMP_NUM_THREADS=6 "$trainer" "${inputs[@]}" --matskip --epochs 40 \
                --batch 16384 --wd 5e-5 --seed "$seed" --H "$width" \
                --save "$name.tmp.bin" > "$name.log" 2>&1
            mv "$name.tmp.bin" "$name.bin"
        fi
        grep 'Float val MSE' "$name.log"
        sha256sum "$name.bin"
    done
done
