"""Independent S3 list tests on the interpreter, with linked routine identity."""
from contextlib import closing
import hashlib
import subprocess as sp
from unittest.mock import patch

from player import HERE, OUT, PLAYER, TRANSFER, W2, WIDE, build_name, digest, edit, load, save


def diagnostic(src):
    search = src/"engine/search.c"
    edit(search, '#include "continuation.h"', '#include "continuation.h"\n'+(HERE/"lists.c").read_text())
    edit(src/"mac/main_mac.c", "        uint64_t nodes = perft(&g_board, (int)g_mailbox.arg_depth);",
         """        extern uint32_t check_lists(int);
        uint64_t nodes = check_lists((int)g_mailbox.arg_depth);""")
    # The isolated test disk does not play. Make room for the independent C scorer.
    book = src/"engine/book.c"
    edit(book, book.read_text(), """#include "book.h"
void book_seed(uint32_t seed) { (void)seed; }
void book_set_mode(int mode) { (void)mode; }
int book_get_mode(void) { return BOOK_MODE_OFF; }
HMove book_probe_mode(Board *b, int mode) { (void)b; (void)mode; return MV_NONE; }
HMove book_probe(Board *b) { (void)b; return MV_NONE; }
uint32_t book_entry_count(void) { return 0; }
""")


def routine(folder):
    """The only permissible difference is the relocated address of quiet_mid."""
    elf = folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    section, = [s.split() for s in sp.check_output(["objdump", "-h", elf], text=True).splitlines()
                if " .code00002 " in s]
    offset = int(section[5], 16)-int(section[3], 16)
    row, = [s for s in sp.check_output(["nm", "-Sn", elf], text=True).splitlines()
            if s.endswith(" T partition_ch")]
    start, n = (int(s, 16) for s in row.split()[:2])
    body = bytearray(elf.read_bytes()[offset+start:offset+start+n])
    relocations = sp.check_output(["readelf", "-Wr", elf], text=True)
    refs = []
    for entry in relocations.split("'.rela.code00002'")[1].split("\n\n")[0].splitlines()[2:]:
        pc, _, kind, addr, symbol, sign, addend = entry.split()
        i = int(pc, 16)-start
        if 0 <= i < n:
            assert (kind, symbol, sign, int(addend, 16)) == ("R_68K_32", "quiet_mid", "+", 0)
            assert int.from_bytes(body[i:i+4], "big") == int(addr, 16)
            body[i:i+4] = bytes(4)
            refs.append(i)
    ref, = refs
    return dict(bytes=n, quiet_mid=ref, normalized=hashlib.sha256(body).hexdigest())


def run():
    from disks import bench, build, inputs, plus
    inputs()
    record = load(OUT/"quiet.json")
    test = build("list-check", "list-check")
    lab = OUT/"list-check"
    signature = routine(lab)
    assert record["advances"] and record["choice"] == "quiet-joint"
    disks, banks = {}, {}
    for player in (PLAYER, WIDE, *TRANSFER):
        folder = build_name(player, record["choice"])
        assert routine(OUT/folder) == signature
        disks[folder] = digest(OUT/folder/"mac.dsk")
        # The new prefix LUT moves global data. Verify the installed row
        # pointers, signed differences and fallback paths after relocation.
        reference = load(W2/"evidence"/(player+".json"))
        save(OUT/folder/"net.json", reference["plus"]["net"])
        with patch.object(plus.bank, "OUT", OUT):
            plus.bank.inspect(folder)
        banks[folder] = load(OUT/folder/"bank.json")
        assert banks[folder] == dict(reference["bank"], disk=disks[folder])
    result = {}
    with closing(bench.guest.HeraclesMacWorker(str(lab/"mac.dsk"), core="interp")) as mac:
        assert mac.tt_bytes == 2097152
        for mode, path in enumerate(("installed", "fallback"), 1):
            n, _, _ = mac.perft(mode)
            assert n == 24576//128 + 7*218, (path, n)
            result[path] = n
    report = dict(build=test, source=digest(HERE/"lists.c"), kernel=signature, disks=disks, banks=banks, **result)
    save(OUT/"lists.json", report)
    print(report)


if __name__ == "__main__":
    run()
