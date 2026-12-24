"""Separate writes during first drawing from the stack used by searches."""
from contextlib import closing
import hashlib
import sys

from wide import HERE, I1, OUT, digest, guarded, lab, load, save
from v34.bench import guest, trace
from v34.stack import Watermark
import mac_driver


class Publication(mac_driver.HeraclesMacWorker):
    """Record the first 120-tick sample with the TT published, even for a late disk."""
    def _boot_and_find(self):
        for self.chunks in range(1, 26):
            assert self._cmd("RUN 120").startswith("@@ OK")
            found = self._cmd("FIND "+mac_driver.MAILBOX_MAGIC_HEX).split()
            if len(found) == 2 and found[1] != "NONE":
                self.mb_addr = int(found[1], 16)
                self.tt_bytes = int.from_bytes(self._peek_bytes(self.mb_addr+0x38, 4), "big")
                if self.tt_bytes:
                    return
        raise RuntimeError(f"No TT publication on {self.disk_path}")


def budget(names):
    """Diagnostic only. Actual searches and games keep the 20-chunk driver."""
    guarded()
    path = HERE/"evidence/startup.json"
    report = load(path) if path.exists() else dict(driver=digest(mac_driver.__file__), limit=2400, disks={})
    assert report["driver"] == digest(mac_driver.__file__)
    for name in names:
        folder = lab.OUT/name if name == "integrated" else OUT/name
        disk = folder/"mac.dsk"
        record = dict(disk=digest(disk))
        if name == "integrated":
            assert record["disk"] == I1["disk"]
        for mode in ("jit", "interp"):
            with closing(Publication(str(disk), core=mode)) as w:
                assert w.tt_bytes == 2097152
                record[mode] = 120*w.chunks
        print(name, record, flush=True)
        report["disks"][name] = record
    save(path, report)


def changes(w):
    seen = b"".join(w._peek_bytes(w.start+i, len(w.pattern[i:i+4096]))
                    for i in range(0, len(w.pattern), 4096))
    ix = [i for i, (a, b) in enumerate(zip(w.pattern, seen, strict=True)) if a != b]
    return dict(first=ix[0], last=ix[-1], changed=len(ix)) if ix else None


def audit(name):
    guarded()
    disk = OUT/name/"mac.dsk"
    result = dict(disk=digest(disk))
    with closing(Watermark(str(disk))) as w:
        w.mark()
        assert changes(w) is None
        w._cmd("RUN 120")
        result["idle"] = changes(w)
        w.mark()
        assert changes(w) is None
        w.reset_snapshot()
        w.new_game()
        result["new_game"] = changes(w)
        w.minimum = len(w.pattern)
        w.search(0, 0, max_nodes=16384)
        result["startpos"] = changes(w)
        if result["idle"]:
            # Same searches, but a fresh marker installed *after* the idle
            # interval above. Tick phase can differ; price the original run.
            folder = disk.parent
            jit = load(folder/"jit.json")
            assert jit["disk"] == result["disk"] and jit["host"] == digest(folder/"probe")
            result.update(remaining={}, ticks={})
            for suite, nodes, lines, _ in guest.check.suites():
                ref = jit["suites"][suite]
                rows = trace(folder/"probe", nodes, lines)
                assert hashlib.sha256("\n".join(rows).encode()).hexdigest() == ref["trace"]
                guest.REF[suite] = rows
                w.minimum = len(w.pattern)
                result["ticks"][suite] = guest.drive(w, suite, nodes, lines)
                result["remaining"][suite] = w.minimum
            assert min(result["remaining"].values()) > 0
    print(name, result, flush=True)
    save(OUT/name/"boot.json", result)


if __name__ == "__main__":
    if sys.argv[1:2] == ["budget"]:
        budget(sys.argv[2:])
    else:
        for name in sys.argv[1:]:
            audit(name)
