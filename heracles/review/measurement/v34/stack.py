"""Check actual Plus stack use on the same 299 fixed-work submissions."""
from contextlib import closing
import hashlib
import json
import sys

from lab import OUT, digest, guarded
from v34.bench import guest, trace


class Watermark(guest.HeraclesMacWorker):
    def mark(self):
        # System 6: keep the original 8 KiB below CurrentA5 intact. Only
        # fill the 48 KiB explicitly reserved by main_mac.c, above ApplLimit.
        def pointer(address):
            return int.from_bytes(self._peek_bytes(address, 4), "big")

        self.limit = pointer(0x130)
        self.a5 = pointer(0x908)
        assert 0 < self.limit == pointer(0x114) and self.a5 < 4194304
        assert self.a5-self.limit == 56*1024
        self.start = self.limit+16
        self.pattern = hashlib.shake_128(b"Heracles 3.4 stack").digest(48*1024-16)
        for i in range(0, len(self.pattern), 512):
            self._poke_bytes(self.start+i, self.pattern[i:i+512])
        assert self._cmd("SAVE 0").startswith("@@ OK")

    def search(self, *args, **kwargs):
        r = super().search(*args, **kwargs)
        # The stack grows down. Stop at the first byte touched, even if
        # only a small area was used far below the rest of the frame.
        for i in range(0, self.minimum, 4096):
            expected = self.pattern[i:min(i+4096, self.minimum)]
            seen = self._peek_bytes(self.start+i, len(expected))
            if seen != expected:
                self.minimum = i+next(j for j, pair in enumerate(zip(seen, expected)) if pair[0] != pair[1])
                break
        return r


def inspect(name):
    guarded()
    folder = OUT/name
    jit = json.loads((folder/"jit.json").read_text())
    assert jit["disk"] == digest(folder/"mac.dsk") and jit["host"] == digest(folder/"probe")
    report = dict(disk=jit["disk"], remaining={})
    with closing(Watermark(str(folder/"mac.dsk"))) as w:
        w.mark()
        report.update(appl_limit=w.limit, current_a5=w.a5, marked=len(w.pattern))
        for suite, nodes, lines, _ in guest.check.suites():
            ref = jit["suites"][suite]
            rows = trace(folder/"probe", nodes, lines)
            assert hashlib.sha256("\n".join(rows).encode()).hexdigest() == ref["trace"]
            guest.REF[suite] = rows
            w.minimum = len(w.pattern)
            assert guest.drive(w, suite, nodes, lines) == ref["ticks"]
            report["remaining"][suite] = w.minimum
    assert min(report["remaining"].values()) > 0
    print(name, report, flush=True)
    (folder/"stack.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    for player in sys.argv[1:]:
        inspect(player)
