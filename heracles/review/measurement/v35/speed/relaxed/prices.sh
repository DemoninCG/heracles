#!/bin/bash
# prices.sh OUT "LABEL|K=V ..." ...: Mac ticks of tune.h variants, two at a time
o=$1; shift; : > $o; P=/home/corban/chessmaster/.venv/bin/python; cd /home/corban/heracles/heracles/build/fast35
printf '%s\0' "$@" | xargs -0 -P 2 -I{} bash -c 'a="{}"; '$P' -B varcheck.py "p_${a%%|*}" "${a#*|}" 2>&1 | tail -1 >> '$o'; rm -rf scratch/var_p_${a%%|*}'
sort $o
