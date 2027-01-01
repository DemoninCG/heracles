"""Read what the minimal disk needs from an ordinary Heracles boot floppy."""
from struct import unpack_from

PRINTABLE = range(0x20, 0x7F)


def resource_fork(disk, name):
    """Resource fork of the named file on an HFS volume, for example b"System"."""
    mdb = disk[1024:1536]
    if mdb[:2] != b"BD":
        raise ValueError("Expected an HFS floppy image")
    size, first = unpack_from(">I4xH", mdb, 20)

    def extents(record, at, length):
        out = b""
        for i in range(3):
            start, count = unpack_from(">HH", record, at + 4 * i)
            out += disk[(first * 512 + start * size):][:count * size]
        if len(out) < length:
            raise ValueError(f"{name!r} has more than three extents")
        return out[:length]

    catalog = extents(mdb, 150, unpack_from(">I", mdb, 146)[0])
    node, = unpack_from(">I", catalog, 14 + 10)     # first leaf
    while node:
        leaf = catalog[node * 512:][:512]
        for i in range(unpack_from(">H", leaf, 10)[0]):
            at, = unpack_from(">H", leaf, 510 - 2 * i)
            data = at + (leaf[at] + 2 & ~1)
            if leaf[data] == 2 and leaf[at + 7:at + 7 + leaf[at + 6]].lower() == name.lower():
                return extents(leaf, data + 86, unpack_from(">I", leaf, data + 36)[0])
        node, = unpack_from(">I", leaf, 0)
    raise ValueError(f"No file {name!r} on this disk")


def command_keys(menu):
    """Characters that select an item of a MENU resource together with Command."""
    keys, at = set(), 14 + 1 + menu[14]
    while menu[at]:
        at += 1 + menu[at]
        keys.add(menu[at + 1])
        at += 4
    return keys - {0}


def subset_font(font, keep):
    """Limit a fixed-width FONT to printable ASCII. Blank the characters not in keep."""
    head = list(unpack_from(">13H", font))
    _, first, last, _, _, _, _, height, _, _, _, _, words = head
    bitmap = font[26:26 + 2 * words * height]
    locations = unpack_from(f">{last - first + 3}H", font, 26 + len(bitmap))
    widths = unpack_from(f">{last - first + 3}H", font, 16 + 2 * head[8])
    rows = [int.from_bytes(bitmap[r * 2 * words:][:2 * words], "big") for r in range(height)]
    out, place, table = [0] * height, [], []
    used = 0
    for code in (*PRINTABLE, None):                 # None: the symbol for a missing character
        i = last - first + 1 if code is None else code - first
        width = locations[i + 1] - locations[i]
        place.append(used)
        table.append(widths[i])
        for r in range(height):
            glyph = rows[r] >> (16 * words - locations[i + 1]) & (1 << width) - 1
            out[r] = out[r] << width | (glyph if code in keep else 0)
        used += width
    place.append(used)
    table.append(0xFFFF)
    new = (used + 15) // 16
    body = b"".join((r << 16 * new - used).to_bytes(2 * new, "big") for r in out)
    head[0] &= ~3                                   # no optional height and width tables
    head[1], head[2], head[12] = PRINTABLE[0], PRINTABLE[-1], new
    head[8] = (len(body) + 2 * len(place) + 10) // 2    # from the owTLoc field itself
    words = lambda values: b"".join(v.to_bytes(2, "big") for v in values)
    return words(head) + body + words(place) + words(table)
