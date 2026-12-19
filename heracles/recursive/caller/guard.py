"""Run the sealed shared monitor with an earlier trigger and shorter period."""
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"control"))
import thermal

if __name__=="__main__":
    if len(sys.argv)<2 or not __debug__:
        raise SystemExit("run with the research Python: python -B guard.py SCRIPT [ARGS...]")
    thermal.PERIOD=1
    thermal.HIGH=80000
    thermal.LOW=77000
    thermal.COOL_SAMPLES=4
    sys.exit(thermal.run([sys.executable,"-B",str(ROOT/"cool.py"),*sys.argv[1:]]))
