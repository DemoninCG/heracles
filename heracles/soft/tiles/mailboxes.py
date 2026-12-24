"""Diagnose the first v35 transplant without altering the benchmark driver."""
from contextlib import closing
import re

from lab_tiles import OUT, WIDE, digest, folder, gates, init, load, resources, save

driver = gates.plus.boot.mac_driver


class Snapshot(driver.HeraclesMacWorker):
    def _boot_and_find(self):
        assert self._cmd("RUN 2400").startswith("@@ OK")


def census(key):
    d = folder(WIDE, key)
    row = dict(disk=digest(d/"mac.dsk"), resources=resources(d, key.startswith("packed")))
    for core in ("jit", "interp"):
        with closing(Snapshot(str(d/"mac.dsk"), core=core)) as w:
            first = int(w._cmd("FIND "+driver.MAILBOX_MAGIC_HEX).split()[1], 16)
            raw = b"".join(w._peek_bytes(i, 4096) for i in range(0, 4*1024**2, 4096))
            assert len(raw) == 4*1024**2
            hits = [[m.start(), int.from_bytes(raw[m.start()+56:m.start()+60], "big")]
                    for m in re.finditer(bytes.fromhex(driver.MAILBOX_MAGIC_HEX), raw)]
            assert first == hits[0][0]
            expected = [0, 0, 2097152] if key in ("packed", "packed-mem") else [2097152]
            assert [tt for _, tt in hits] == expected
            row[core] = hits
    print(key, row, flush=True)
    return row


if __name__ == "__main__":
    init()
    data = {k: census(k) for k in ("lean", "packed", "packed-mem", "packed1", "packed1-mem")}
    path = OUT/"mailboxes.json"
    if not path.exists():
        save(path, data)
    assert load(path) == data
