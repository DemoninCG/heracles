"""Multi-core thermal guard for throughput work.

The pause rule is the one in recursive/caller/guard.py, unchanged: read the
hotter CPU/ACPI sensor every second, freeze the whole job at 80 C or on sensor
loss, and thaw only after four consecutive readings at or below 77 C. The
sensor reading and the pause rule are imported from the sealed
recursive/control/thermal.py, not copied.

What differs is the CPU ceiling. The sealed guard allows one logical CPU in
total. Here the ceiling is a parameter: the job runs in its own transient
scope in heracles-multi.slice, and both the scope and the slice carry the same
kernel quota, so the ceiling holds even if this monitor dies. CPUWeight=15
keeps the desktop ahead of research work, as before.

Each one-second reading also logs package power (amdgpu PPT), fan speeds, CPU
clocks, the job's CPU time and the platform power profile, so the same log
serves as the throughput test's telemetry.

Use: python -B mguard.py QUOTA LOG.tsv COMMAND [ARGS...]
     QUOTA is the job's total CPU ceiling in percent of one logical CPU:
     60 reproduces the current single slot, 600 allows six full CPUs.
"""
from datetime import datetime
import os
from pathlib import Path
import signal
import subprocess as sp
import sys
import time

CONTROL = Path(__file__).resolve().parents[3]/"recursive/control"
sys.path.insert(0, str(CONTROL))
import thermal  # noqa: E402  (sealed; reused, never edited)

# Same settings as recursive/caller/guard.py.
thermal.PERIOD = 1
thermal.HIGH = 80_000
thermal.LOW = 77_000
thermal.COOL_SAMPLES = 4

SLICE = "heracles-multi.slice"
PERIOD_US = 20_000
COLUMNS = ("time", "mono", "temp", "state", "tctl", "ppt_w", "fan1", "fan2",
           "mhz_mean", "mhz_max", "usage_s", "profile")


def systemctl(*args):
    return sp.check_output(["systemctl", "--user", *args], text=True).strip()


def hwmon(name):
    for h in Path("/sys/class/hwmon").glob("hwmon*"):
        if (h/"name").read_text().strip() == name:
            return h
    return None


AMDGPU, K10, ASUS = hwmon("amdgpu"), hwmon("k10temp"), hwmon("asus")
FREQS = sorted(Path("/sys/devices/system/cpu").glob("cpu[0-9]*/cpufreq/scaling_cur_freq"))
PROFILE = Path("/sys/firmware/acpi/platform_profile")


def number(path):
    try:
        return int(path.read_text())
    except (OSError, ValueError, AttributeError, TypeError):
        return None


def telemetry(path):
    mhz = [number(p) or 0 for p in FREQS]
    usage = None
    try:
        usage = int(dict(s.split() for s in (path/"cpu.stat").read_text().splitlines())["usage_usec"])
    except (OSError, KeyError, ValueError):
        pass
    tctl = number(K10/"temp1_input") if K10 else None
    ppt = number(AMDGPU/"power1_input") if AMDGPU else None
    try:
        profile = PROFILE.read_text().strip()
    except OSError:
        profile = "?"
    return (None if tctl is None else round(tctl/1000, 2),
            None if ppt is None else round(ppt/1e6, 2),
            number(ASUS/"fan1_input") if ASUS else None,
            number(ASUS/"fan2_input") if ASUS else None,
            round(sum(mhz)/len(mhz)/1000), round(max(mhz)/1000),
            None if usage is None else round(usage/1e6, 3), profile)


def ceiling(path, quota):
    """Refuse to run unless the kernel enforces at most QUOTA% on this cgroup."""
    maximum, period = (path/"cpu.max").read_text().split()
    if maximum == "max" or int(maximum)*100 > quota*int(period):
        raise RuntimeError(f"missing CPU quota on {path}: {maximum} {period}")


def scope(unit, quota, starting=False):
    name = systemctl("show", "-p", "ControlGroup", "--value", unit)
    deadline = time.monotonic()+5
    while starting and not name and time.monotonic() < deadline:
        time.sleep(.05)
        name = systemctl("show", "-p", "ControlGroup", "--value", unit)
    path = Path("/sys/fs/cgroup"+name)
    if path.name != unit or path.parent.name != SLICE:
        raise RuntimeError(f"unexpected cgroup: {path}")
    ceiling(path, quota)
    ceiling(path.parent, quota)
    return path


def watch(unit, path, log):
    cool = samples = frozen = 0
    peak, last = 0, None
    fresh = not log.exists()
    print(f"CPU ceiling {path.parent.name}: {(path/'cpu.max').read_text().strip()}; "
          f"pause {thermal.HIGH/1000:g}C, resume {thermal.LOW/1000:g}C; {log}", flush=True)
    with log.open("a", buffering=1) as stream:
        if fresh:
            print("\t".join(COLUMNS), file=stream)
        while True:
            try:
                status = dict(s.split() for s in (path/"cgroup.events").read_text().splitlines())
            except FileNotFoundError:
                break
            if status["populated"] == "0":
                break
            try:
                value = thermal.temperature()
            except (ValueError, OSError):
                value = None
            peak = max(peak, value or 0)
            paused = status["frozen"] == "1"
            hold, cool = thermal.next_state(paused, cool, value)
            if hold != paused:
                systemctl("freeze" if hold else "thaw", unit)
            state = "missing" if value is None else "cooling" if hold else "running"
            frozen += hold
            row = (datetime.now().astimezone().isoformat(timespec="seconds"),
                   round(time.monotonic(), 2), value, state, *telemetry(path))
            print("\t".join(map(str, row)), file=stream)
            if state != last:
                print(row[0], value, state, flush=True)
                last = state
            samples += 1
            time.sleep(thermal.PERIOD)
    print(f"Finished: {samples} readings, {frozen} paused; peak {peak/1000:.1f}C", flush=True)


def run(quota, log, args):
    if not (0 < quota <= 100*os.cpu_count()) or not args:
        raise SystemExit(__doc__)
    thermal.temperature()
    # A plain SIGTERM would end this monitor without the cleanup below and leave
    # the job running unguarded (found 2026-12-19 when stopping R1). Turn it into
    # SystemExit so the except clause kills the whole scope.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    systemctl("set-property", "--runtime", SLICE, f"CPUQuota={quota}%",
              f"CPUQuotaPeriodSec={PERIOD_US//1000}ms", "CPUWeight=15")
    unit = f"heracles-multi-job-{os.getpid()}.scope"
    child = os.fork()
    if child == 0:
        os.kill(os.getpid(), signal.SIGSTOP)
        os.execvp(args[0], args)
    managed = False
    try:
        if not os.WIFSTOPPED(os.waitpid(child, os.WUNTRACED)[1]):
            raise RuntimeError("child did not stop")
        sp.run(["busctl", "--user", "call", "org.freedesktop.systemd1", "/org/freedesktop/systemd1",
                "org.freedesktop.systemd1.Manager", "StartTransientUnit", "ssa(sv)a(sa(sv))", unit,
                "fail", "4", "Slice", "s", SLICE, "CPUQuotaPerSecUSec", "t", str(quota*10_000),
                "CPUQuotaPeriodUSec", "t", str(PERIOD_US), "PIDs", "au", "1", str(child), "0"],
               check=True, stdout=sp.DEVNULL)
        managed = True
        path = scope(unit, quota, starting=True)
        if str(child) not in (path/"cgroup.procs").read_text().split():
            raise RuntimeError("job missing from its scope")
        systemctl("freeze", unit)
        if "frozen 1" not in (path/"cgroup.events").read_text().splitlines():
            raise RuntimeError("scope did not freeze before launch")
        os.kill(child, signal.SIGCONT)
        watch(unit, path, log)
    except BaseException:
        # A failed launch or an interruption must not strand frozen workers.
        if managed:
            sp.run(["systemctl", "--user", "kill", "--signal=KILL", unit], check=False)
        try:
            if not os.waitpid(child, os.WNOHANG)[0]:
                os.kill(child, signal.SIGKILL)
                os.waitpid(child, 0)
        except ChildProcessError:
            pass
        raise
    return os.waitstatus_to_exitcode(os.waitpid(child, 0)[1])


def inside():
    """For jobs: assert this process runs under mguard; return its ceiling in CPUs."""
    line = Path("/proc/self/cgroup").read_text().strip()
    assert line.startswith("0::"), line
    path = Path("/sys/fs/cgroup"+line[3:])
    assert path.parent.name == SLICE and path.name.startswith("heracles-multi-job-"), path
    maximum, period = (path/"cpu.max").read_text().split()
    assert maximum != "max", "no CPU ceiling"
    return int(maximum)/int(period)


if __name__ == "__main__":
    if len(sys.argv) < 4 or not __debug__:
        raise SystemExit(__doc__)
    sys.exit(run(int(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]))
