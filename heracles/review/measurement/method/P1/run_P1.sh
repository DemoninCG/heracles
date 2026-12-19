#!/bin/sh
# P1 (plan.md): proxy runs with the 16k screens' wall times as budgets, then the kill-rule evaluation.
set -e
cd "$(dirname "$0")"
PY=/home/corban/chessmaster/.venv/bin/python
G=../../throughput/mguard.py
# P1-F2's budget = F2-16k's game wall time, from its run log (plan: equal cost).
$PY - <<'PYEOF'
import json, re
t = open("../F2/logs/F2.out").read()
s = float(re.search(r"F2-16k: finished \d+ pairs in (\d+) s", t)[1])
d = json.load(open("P1-F2.json"))
assert d["budget_s"] in (None, s), d["budget_s"]
d["budget_s"] = s
json.dump(d, open("P1-F2.json", "w"), indent=1)
print("P1-F2 budget", s, "s")
PYEOF
for tag in F1 F2; do
  powerprofilesctl launch -p power-saver -r "Heracles P1 $tag" -- \
    $PY -B $G 1200 logs/P1-$tag.tsv $PY -B ../proxy.py run P1-$tag.json P1-$tag.jsonl
done
$PY -B ../proxy.py evaluate P1-result.json P1-F1.json P1-F1.jsonl P1-F2.json P1-F2.jsonl
