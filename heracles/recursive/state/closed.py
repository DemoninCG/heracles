"""R16 after R15's frozen machine; never run two lab jobs at once."""
import subprocess as sp
import sys

from inputs import scope


if __name__=="__main__":
    scope()
    for script in ("feedback.py","linked.py"):
        sp.run([sys.executable,"-B",script],check=True)
