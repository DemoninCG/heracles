"""Measure a smaller boot environment using temporary copies of the 3.6 disk.

Only for the exact released HFS layout. No source disk or ROM is written.
"""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
from struct import pack_into, unpack_from
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from heracles.mac.mac_rsrc import build_rsrc_fork, parse_rsrc_fork
from heracles.match.mac_driver import HeraclesMacWorker

DISK = ROOT / "heracles/releases/3.6/Heracles-3.6.dsk"
SHA = "910df3fd7a2b59aafe7f39a79ec918884f0c3260fae4648709bc91379db2bbdb"
BLOCK = 512


def keep(tag, number):
    if tag == b"FONT":
        return number // 128 in (0, 3, 4)  # Chicago, Geneva, Monaco
    if tag == b"FOND":
        return number in (0, 3, 4)
    if tag == b"DRVR":
        return number not in range(12, 19)  # desk accessories
    if tag == b"snd ":
        return number == 1  # Simple Beep
    return True


def reduced(original):
    if sha256(original).hexdigest() != SHA:
        raise ValueError("Expected the released 3.6 raw disk")
    disk = bytearray(original)
    # Same shell and startup application. Keep the release's boot code.
    disk[0x1A:0x2A] = disk[0x5A:0x6A]
    mdb = disk[1024:1536]
    blocks, size, first = unpack_from(">HI4xH", mdb, 18)
    assert size == BLOCK and first == 4

    def release(start, count):
        for i in range(start, start + count):
            pos, bit = 1536 + i // 8, 128 >> (i % 8)
            assert i < blocks and disk[pos] & bit
            disk[pos] ^= bit
        a = (first + start) * BLOCK
        disk[a:a + count * BLOCK] = bytes(count * BLOCK)

    # The first key of each leaf stays put, so the index needs no changes.
    catalog = []
    for off in range(150, 162, 4):
        start, count = unpack_from(">HH", mdb, off)
        catalog.extend((first + i) * BLOCK for i in range(start, start + count))
    removed = set()
    for leaf in (1, 4, 2):
        base = catalog[leaf]
        node = disk[base:base + BLOCK]
        count, = unpack_from(">H", node, 10)
        offsets = [unpack_from(">H", node, -2 * (j + 1))[0] for j in range(count + 1)]
        records = []
        for a, b in zip(offsets, offsets[1:]):
            rec = node[a:b]
            data = (rec[0] + 2) & ~1
            parent, = unpack_from(">I", rec, 2)
            name = bytes(rec[7:7 + rec[6]])
            kind = rec[data]
            if kind == 1:  # directory: remove one child from each folder
                pack_into(">H", rec, data + 4, unpack_from(">H", rec, data + 4)[0] - 1)
            if kind == 4 and parent in removed:
                continue  # file thread
            if kind == 2 and name in (b"Desktop", b"Finder"):
                removed.add(unpack_from(">I", rec, data + 20)[0])
                for off in range(data + 74, data + 98, 4):
                    release(*unpack_from(">HH", rec, off))
                continue
            if kind == 2 and name == b"System":
                start, count_blocks = unpack_from(">HH", rec, data + 86)
                pos = (first + start) * BLOCK
                rf = original[pos:pos + unpack_from(">I", rec, data + 36)[0]]
                attrs, items = parse_rsrc_fork(rf)
                kept = [item for item in items if keep(*item[:2])]
                new = build_rsrc_fork(attrs, kept)
                new = new[:16] + rf[16:256] + new[256:]
                assert parse_rsrc_fork(new) == (attrs, kept)
                used = (len(new) + BLOCK - 1) // BLOCK
                assert 0 < used < count_blocks
                disk[pos:pos + len(new)] = new
                release(start + used, count_blocks - used)
                pack_into(">II", rec, data + 36, len(new), used * BLOCK)
                pack_into(">H", rec, data + 88, used)
            records.append(rec)
        key_size = node[14] + 1
        assert records[0][:key_size] == node[14:14 + key_size]
        node[14:] = bytes(BLOCK - 14)
        pack_into(">H", node, 10, len(records))
        pos = 14
        for j, rec in enumerate(records):
            pack_into(">H", node, -2 * (j + 1), pos)
            node[pos:pos + len(rec)] = rec
            pos += len(rec)
        pack_into(">H", node, -2 * (len(records) + 1), pos)
        disk[base:base + BLOCK] = node

    assert removed == {18, 19}
    pack_into(">I", disk, catalog[0] + 20, 7)  # 11 leaf records minus two files and threads
    free = sum(not (disk[1536 + i // 8] & (128 >> (i % 8))) for i in range(blocks))
    pack_into(">H", mdb, 12, 0)  # root file count
    pack_into(">I", mdb, 84, 2)  # volume file count
    pack_into(">H", mdb, 34, free)
    disk[1024:1536] = disk[-1024:-512] = mdb
    assert len(disk) == len(original)
    return disk


def test(path, core):
    with closing(HeraclesMacWorker(str(path), core=core)) as mac:
        assert mac.tt_bytes == 1024 * 1024
        mac._cmd("RUN 300")
        screen = path.with_suffix(".pbm")
        screen.unlink(missing_ok=True)
        mac.snap_pbm(screen)
        pixels = screen.read_bytes()
        assert pixels.startswith(b"P4\n512 342\n")
        mac.new_game()
        nodes, _, _ = mac.perft(3)
        assert nodes == 8902
        mac.play_move("e2e4")
        reply = mac.search(3600, 3600, max_nodes=4096)
        mac.play_move(reply["move"])
        return sha256(pixels).hexdigest(), nodes, reply["move"], reply["score"], reply["depth"], reply["nodes"]


if __name__ == "__main__":
    original = DISK.read_bytes()
    images = {"release": original, "reduced": reduced(original)}
    with TemporaryDirectory() as d:
        reference = None
        for name, image in images.items():
            path = Path(d) / (name + ".dsk")
            print(name, "free bytes:", BLOCK * unpack_from(">H", image, 1024 + 34)[0])
            for core in ("jit", "interp"):
                path.write_bytes(image)
                result = test(path, core)
                print(core, "screen, perft, reply, score, depth, counts:", result)
                if reference is None:
                    reference = result
                assert reference == result
