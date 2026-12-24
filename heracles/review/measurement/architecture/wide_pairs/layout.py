"""Restore S3 and permute only its quantized network, with Python 3.12 and Git."""
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[3]
OUT = LAB/"build/wide_pairs"
DATA = HERE/"evidence"
S3 = LAB/"soft/evidence/quiet"
sys.path.insert(0, str(LAB/"soft"))
from player import PLAYER, WIDE, control, digest, load
from materialize import apply

PINS = {
    PLAYER: "597ec1dc5d614d9543618cb74fb1f8908a48a289511e560cdc5be27bd150a891",
    WIDE: "6a0c7d9e8fb647e82f3ac72d27248314bdc13834a645a34a9b3fab8631824afb",
}
ARMS = ("identity", "orient", "match")
HEADER = "heracles/engine/nnue_data_v33.h"


def reference(name):
    path = S3/(name+".json")
    assert digest(S3/"hashes.json") == "471869c2260ecdf3c1c3035d84e3eb47c893aaa862fdcaea287b77a5bd93f2f6"
    assert digest(path) == load(S3/"hashes.json")[path.name]
    ref = load(path)
    assert ref["jit"]["disk"] == PINS[name] and ref["jit"]["arm"] == "quiet-joint"
    assert ref["guest_tables"] == control(name)["gate"]["tables"]
    return ref


def shuffle_planes(payload, order):
    """Copy variable-length Rice planes intact, including center, predictor and k."""
    bits = "".join(f"{x:08b}" for x in payload)
    pos, chunks = 0, []
    for squares in (48, 64, 64, 64, 64, 64)*2:
        planes = []
        for _ in order:
            start = pos
            k = int(bits[pos+10:pos+13], 2)
            pos += 13
            for _ in range(squares):
                pos = bits.index("1", pos)+1+k
            planes.append(bits[start:pos])
        chunks.extend(planes[i] for i in order)
    assert 0 <= len(bits)-pos < 8 and "1" not in bits[pos:]
    result = "".join(chunks)+bits[pos:]
    return int(result, 2).to_bytes(len(payload), "big")


def permute(text, order):
    width = len(order)
    assert sorted(order) == list(range(width))

    def transform(match):
        key, length, raw = match.groups()
        values = [int(x, 0) for x in raw.split(",") if x.strip()]
        assert len(values) == int(length)
        if key == "L0_COMP":
            data = shuffle_planes(values, order)
            items, step = [f"0x{x:02X}" for x in data], 16
        else:
            roles = 16 if key == "W1" else 1
            assert len(values) == roles*width
            items = [f"{values[r*width+i]:6d}" for r in range(roles) for i in order]
            step = 12
        body = "".join("    "+", ".join(items[i:i+step])+",\n" for i in range(0, len(items), step))
        return match.group().replace(raw, body)

    result, n = re.subn(r"NNUE_(L0_COMP|B0|W1)\[(\d+)\] = \{\n([^}]+)\}", transform, text)
    assert n == 3 and len(result) == len(text)
    return result


def materialize(name, arm, root):
    ref = reference(name)
    src, mac = apply(S3, name, root)
    header = root/HEADER
    assert digest(header) == control(name)["net"]["header"]
    if arm != "identity":
        fit = load(DATA/(name+"-fit.json"))
        assert fit["disk"] == ref["jit"]["disk"]
        layout = fit["arms"][arm]
        original = header.read_text()
        text = permute(original, layout["order"])
        assert permute(text, layout["inverse"]) == original
        header.write_text(text)
    return src, mac


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 3 or sys.argv[1] not in PINS:
        raise SystemExit("usage: python3 -B layout.py PLAYER EMPTY_DIRECTORY")
    name, root = sys.argv[1], Path(sys.argv[2]).resolve()
    winner = load(DATA/"decision.json")[name]
    src, flags = materialize(name, winner["arm"], root)
    assert digest(root/HEADER) == winner["header"]
    print("Verified sources:", src, winner["arm"])
    print("HERACLES_CFLAGS="+repr(" ".join(flags)))
