"""R15, from fresh inputs. Fit before held-out collection; one subprocess at a time."""
import subprocess as sp
import sys

from inputs import scope


if __name__=="__main__":
    scope()
    for args in (("record.py","fit"),("automata.py","train","fit"),("encode.py",),
                 ("record.py","tune","check"),("automata.py","tune","check"),("reuse.py",)):
        sp.run([sys.executable,"-B",*args],check=True)
