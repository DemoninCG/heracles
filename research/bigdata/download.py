"""Resumable downloader for curated HuggingFace chess datasets (sf-searchtree-bt4 & master-binpacks)."""

import argparse
from pathlib import Path
import sys
import time
import urllib.request

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"

FILES = [
    (
        "sf-searchtree-000.v6.binpack",
        "https://huggingface.co/datasets/xushawn/sf-searchtree-bt4/resolve/main/sf-searchtree-n200k.000.relabel-BT4-tf13tune.v6.binpack",
    ),
    (
        "test80-2022-08-aug-16tb7p.v6-dd.min.binpack",
        "https://huggingface.co/datasets/official-stockfish/master-binpacks/resolve/main/test80-2022-08-aug-16tb7p.v6-dd.min.binpack",
    ),
]


def download_one(name, url):
    DATA.mkdir(parents=True, exist_ok=True)
    dest = DATA / name
    part = DATA / (name + ".part")

    # HEAD to get expected content-length
    head_req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "heracles-research"})
    with urllib.request.urlopen(head_req, timeout=30) as r:
        total = int(r.headers.get("Content-Length", 0))

    if dest.exists() and (total == 0 or dest.stat().st_size == total):
        print(f"[SKIP] {name} already complete ({dest.stat().st_size / 1e9:.2f} GB)", flush=True)
        return

    existing = part.stat().st_size if part.exists() else 0
    if total and existing == total:
        part.rename(dest)
        print(f"[DONE] {name} renamed from complete .part ({total / 1e9:.2f} GB)", flush=True)
        return

    headers = {"User-Agent": "heracles-research"}
    if existing > 0:
        headers["Range"] = f"bytes={existing}-"
        print(f"[RESUME] {name} from {existing / 1e9:.2f} / {total / 1e9:.2f} GB", flush=True)
    else:
        print(f"[START] {name} ({total / 1e9:.2f} GB)", flush=True)

    req = urllib.request.Request(url, headers=headers)
    t0 = time.monotonic()
    last_print = t0
    done = existing
    mode = "ab" if existing > 0 else "wb"
    with urllib.request.urlopen(req, timeout=60) as resp, part.open(mode) as out:
        while True:
            chunk = resp.read(4 * 1024 * 1024)
            if not chunk:
                break
            out.write(chunk)
            done += len(chunk)
            now = time.monotonic()
            if now - last_print >= 15.0:
                rate = (done - existing) / max(now - t0, 0.1) / 1e6
                pct = 100.0 * done / total if total else 0.0
                print(f"  {name}: {done / 1e9:.2f} / {total / 1e9:.2f} GB ({pct:5.1f}%) @ {rate:5.1f} MB/s", flush=True)
                last_print = now

    if total and done != total:
        raise RuntimeError(f"Short read on {name}: got {done}, expected {total}")
    part.rename(dest)
    dt = time.monotonic() - t0
    rate = (done - existing) / max(dt, 0.1) / 1e6
    print(f"[DONE] {name} ({done / 1e9:.2f} GB in {dt:.0f}s, {rate:.1f} MB/s)", flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("which", nargs="*", help="Optional substring filter")
    a = ap.parse_args()
    for name, url in FILES:
        if a.which and not any(w in name for w in a.which):
            continue
        download_one(name, url)


if __name__ == "__main__":
    main()
