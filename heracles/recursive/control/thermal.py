"""Linux laptop guard for fixed-work research. No privileged or global settings.

Use: python3 -B thermal.py run COMMAND [ARGS...]
      python3 -B thermal.py watch heracles-recursive-live.scope
      python3 -B thermal.py status

The monitor runs outside the research cgroup. The kernel enforces a shared
one-logical-CPU ceiling even if the monitor exits. Never freeze the desktop.
"""
import os
from pathlib import Path
import re
import signal
import subprocess as sp
import sys
import time
from datetime import datetime

SLICE="heracles-recursive.slice"
HIGH=82_000
LOW=78_000
PERIOD=2
COOL_SAMPLES=3
LOG=Path(__file__).resolve().parents[2]/"build/recursive/thermal"


def temperature():
    """Use the hotter CPU/ACPI reading. Require a real CPU sensor."""
    cpu=[]
    board=[]
    for h in Path("/sys/class/hwmon").glob("hwmon*"):
        kind=(h/"name").read_text().strip()
        if kind in ("k10temp","coretemp","acpitz"):
            for path in h.glob("temp*_input"):
                value=int(path.read_text())
                if not 0<value<140_000:
                    raise ValueError(f"invalid sensor {path}")
                (board if kind=="acpitz" else cpu).append(value)
    if not cpu:
        raise ValueError("no CPU temperature sensor")
    return max(cpu+board)


def systemctl(*args):
    return sp.check_output(["systemctl","--user",*args],text=True).strip()


def limit():
    systemctl("set-property","--runtime",SLICE,"CPUQuota=100%","CPUWeight=15")


def group(unit,starting=False):
    if not re.fullmatch(r"heracles-recursive-[a-z0-9-]+\.scope",unit):
        raise ValueError("expected a dedicated Heracles scope")
    name=systemctl("show","-p","ControlGroup","--value",unit)
    if starting:
        # StartTransientUnit queues a job. Its first ControlGroup read
        # can be empty, especially when systemd also starts the slice.
        # The child remains SIGSTOPped throughout setup.
        deadline=time.monotonic()+5
        while not name and time.monotonic()<deadline:
            time.sleep(.05)
            name=systemctl("show","-p","ControlGroup","--value",unit)
    path=Path("/sys/fs/cgroup"+name)
    if path.name!=unit or path.parent.name!=SLICE:
        raise RuntimeError(f"unexpected cgroup: {path}")
    maximum,period=(path.parent/"cpu.max").read_text().split()
    if maximum=="max" or int(maximum)>int(period):
        raise RuntimeError("missing shared CPU quota")
    return path


def next_state(paused,cool,value):
    if value is None or value>=HIGH:
        return True,0
    if not paused:
        return False,0
    cool=cool+1 if value<=LOW else 0
    return (True,cool) if cool<COOL_SAMPLES else (False,0)


def watch(unit):
    path=group(unit)
    LOG.mkdir(parents=True,exist_ok=True)
    log=LOG/(unit+".tsv")
    peak=cool=samples=0
    last=None
    print(f"CPU cap 100% shared; pause {HIGH/1000:g}C, resume {LOW/1000:g}C; {log}",flush=True)
    with log.open("a",buffering=1) as stream:
        while True:
            try:
                status=dict(line.split() for line in (path/"cgroup.events").read_text().splitlines())
            except FileNotFoundError:
                break
            if status["populated"]=="0":
                break
            try:
                value=temperature()
            except (ValueError,OSError):
                value=None
            peak=max(peak,value or 0)
            paused=status["frozen"]=="1"
            hold,cool=next_state(paused,cool,value)
            if hold!=paused:
                systemctl("freeze" if hold else "thaw",unit)
            state="missing" if value is None else "cooling" if hold else "running"
            line=f"{datetime.now().astimezone().isoformat(timespec='seconds')}\t{value}\t{state}"
            print(line,file=stream)
            if state!=last:
                print(line,flush=True)
                last=state
            samples+=1
            time.sleep(PERIOD)
        print(f"Finished: {samples} readings; peak {peak/1000:.1f}C",flush=True)


def status():
    print(f"CPU/ACPI now {temperature()/1000:.1f}°C")
    for log in sorted(LOG.glob("*.scope.tsv")):
        unit=log.stem
        try:
            path=group(unit)
        except RuntimeError:
            continue
        events=dict(s.split() for s in (path/"cgroup.events").read_text().splitlines())
        if events["populated"]=="0":
            continue
        rows=[s.split() for s in log.read_text().splitlines()[-30:]]
        valid=[int(r[1])/1000 for r in rows if len(r)==3 and r[1]!="None"]
        state="cooling" if events["frozen"]=="1" else "running"
        print(f"{unit}: {state}; shared cpu.max = {(path.parent/'cpu.max').read_text().strip()}")
        if valid:
            print(f"Last {len(valid)} readings: mean {sum(valid)/len(valid):.1f}°C, peak {max(valid):.1f}°C")


def run(args):
    if not args:
        raise SystemExit("expected COMMAND [ARGS...]")
    temperature()
    limit()
    unit=f"heracles-recursive-job-{os.getpid()}.scope"
    child=os.fork()
    if child==0:
        os.kill(os.getpid(),signal.SIGSTOP)
        os.execvp(args[0],args)
    managed=False
    try:
        if not os.WIFSTOPPED(os.waitpid(child,os.WUNTRACED)[1]):
            raise RuntimeError("child did not stop")
        sp.run(["busctl","--user","call","org.freedesktop.systemd1","/org/freedesktop/systemd1",
                "org.freedesktop.systemd1.Manager","StartTransientUnit","ssa(sv)a(sa(sv))",unit,
                "fail","3","Slice","s",SLICE,"CPUQuotaPerSecUSec","t","1000000",
                "PIDs","au","1",str(child),"0"],check=True,stdout=sp.DEVNULL)
        managed=True
        path=group(unit,starting=True)
        if str(child) not in (path/"cgroup.procs").read_text().split():
            raise RuntimeError("job missing from its scope")
        systemctl("freeze",unit)
        if "frozen 1" not in (path/"cgroup.events").read_text().splitlines():
            raise RuntimeError("scope did not freeze before launch")
        os.kill(child,signal.SIGCONT)
        watch(unit)
    except BaseException:
        # A failed launch or interruption must not strand frozen workers.
        if managed:
            sp.run(["systemctl","--user","kill","--signal=KILL",unit],check=False)
        try:
            if not os.waitpid(child,os.WNOHANG)[0]:
                os.kill(child,signal.SIGKILL)
                os.waitpid(child,0)
        except ChildProcessError:
            pass
        raise
    return os.waitstatus_to_exitcode(os.waitpid(child,0)[1])


if __name__=="__main__":
    if sys.argv[1:2]==["run"]:
        sys.exit(run(sys.argv[2:]))
    if sys.argv[1:2]==["watch"] and len(sys.argv)==3:
        watch(sys.argv[2])
    elif sys.argv[1:]==["status"]:
        status()
    else:
        raise SystemExit(__doc__)
