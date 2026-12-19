#!/bin/sh
# After F1 (already running as PID $1): F2, then C. Each stage logs to its own folder.
cd "$(dirname "$0")"
tail --pid="$1" -f /dev/null
F2/run_F2.sh > F2/logs/F2.out 2>&1
C/run_C.sh > C/logs/C.out 2>&1
