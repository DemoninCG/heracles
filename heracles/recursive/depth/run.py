"""One process at a time after capture.py fit tune check."""
import subprocess as sp
import sys

from depth_io import scope


if __name__=="__main__":
    scope()
    for args in (("budget.py","train","fit","tune","check"),("compile_depth.py",),
                 ("deploy_depth.py",),("guest.py",)):
        sp.run([sys.executable,"-B",*args],check=True)
