#!/usr/bin/env bash
set -euo pipefail

if [[ $# != 2 ]]; then
    echo "Usage: bash $0 FATHOM_CHECKOUT OUTPUT_DIR" >&2
    exit 2
fi

trial_dir="$(cd "$(dirname "$0")" && pwd)"
engine_dir="$(cd "$trial_dir/../../engine" && pwd)"
fathom="$1/src"
out="$2"
mkdir -p "$out"/{base,root5,bound5,small}
sources=("$engine_dir"/{board,movegen,nnue,eval,tt,book,search,uci}.c)
options=(-O3 -std=c99 -Wall -Wextra -I"$engine_dir")
host_wdl=(-DHERACLES_HOST_WDL -I"$trial_dir" -I"$fathom"
          "$trial_dir/host_wdl.c" "$fathom/tbprobe.c" -pthread)

"${CC:-cc}" "${options[@]}" "${sources[@]}" -o "$out/base/heracles"
"${CC:-cc}" "${options[@]}" "${sources[@]}" "${host_wdl[@]}" -o "$out/root5/heracles"
"${CC:-cc}" "${options[@]}" "${sources[@]}" "${host_wdl[@]}" \
    -DHERACLES_WDL_CUTOFF -o "$out/bound5/heracles"
"${CC:-cc}" "${options[@]}" "${sources[@]}" -DHERACLES_SMALL_WDL \
    -DHERACLES_WDL_CUTOFF -o "$out/small/heracles"
