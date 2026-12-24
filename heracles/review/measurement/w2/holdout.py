"""Measure deployed QA128/K90T8 validation loss, not the trainer's QA64 diagnostic."""
import hashlib
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from wide import HERE, I1, OUT, REV, digest, guarded, load, save

DEST = HERE/"evidence"


def validate(batches):
    guarded()
    meta = load(DEST/"models.json")
    ref = meta["players"]["W96_s2-host"]
    model = OUT/"nets/W96_s2.bin"
    assert digest(model) == ref["net"]["model"]
    paths = [Path(r.split()[2].rstrip(":")) for r in meta["data"][:6]]
    for p in paths:
        with p.open("rb") as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == meta["inputs"][p.name]
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as tmp:
        tmp = Path(tmp)
        trainer = tmp/"train_nnue.c"
        trainer.write_bytes(sp.check_output(["git", "show", REV+":heracles/tuner/train_nnue.c"], cwd=HERE))
        exe, deck = tmp/"verify", tmp/"holdout.epd"
        cmd = ["gcc", "-O3", "-std=c99", HERE/"holdout.c", "-o", exe, "-lm"]
        sp.run([*cmd, "-I", tmp, "-DEXTRACT", "-march=native", "-fopenmp"], check=True)
        with deck.open("wb") as output:
            r = sp.run([exe, model, *paths], stdout=output, stderr=sp.PIPE, check=True)
        control = dict(zip(("Float", "8-bit LUT"), map(float, r.stderr.split()), strict=True))
        assert control == ref["validation"], control
        record = dict(trainer_source=digest(trainer), evaluator=digest(HERE/"holdout.c"),
                      deck=digest(deck), positions=1036576, control=control)
        dest = DEST/"holdout.json"
        if dest.exists():
            previous = load(dest)
            assert all(v == previous[k] for k, v in record.items())
            record = previous
        values = record.setdefault("players", {})
        for batch in batches:
            for name, info in load(DEST/(batch+".json"))["players"].items():
                engine = OUT/name/"heracles/engine"
                man = load(OUT/name/"manifest.json")
                assert man["uci"] == info["gate"]["uci"] and man["flags"] == I1["flags"]
                assert all(digest(OUT/name/key) == sha for key, sha in man["source"].items())
                assert digest(engine/"nnue_data_v33.h") == info["net"]["header"]
                sp.run([*cmd, "-I", engine, *I1["flags"]], check=True)
                with deck.open("rb") as rows:
                    mse = float(sp.check_output([exe], stdin=rows))
                values[name] = dict(mse=mse, header=info["net"]["header"])
                print(name, mse, flush=True)
        save(dest, record)


if __name__ == "__main__":
    validate(sys.argv[1:] or ["models", "models112", "models128"])
