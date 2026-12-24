#!/bin/bash
# two chains of four networks each
export OMP_NUM_THREADS=3; cd /home/corban/heracles/heracles/build/fast35/net; P=/home/corban/chessmaster/.venv/bin/python
$P -B net10.py train 0 4 & a=$!; $P -B net10.py train 4 8 & b=$!; wait $a && wait $b
