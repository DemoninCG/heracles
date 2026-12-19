"""R13–14 serial entry point for a fresh workspace with exclusive outputs."""
import subprocess as sp
import sys


if __name__=="__main__":
    for cmd in ("disks.py","bench.py","price_guest.py","occupancy.py","reach.py"):
        sp.run([sys.executable,"-B",cmd],check=True)
