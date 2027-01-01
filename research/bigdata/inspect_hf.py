"""Inspect and download curated subsets of HuggingFace chess datasets (sf-searchtree-bt4 & official-stockfish/master-binpacks)."""
import json
import sys
import urllib.request
from pathlib import Path

REPOS = ["xushawn/sf-searchtree-bt4", "official-stockfish/master-binpacks"]


def list_tree(repo, subdir=""):
    url = f"https://huggingface.co/api/datasets/{repo}/tree/main" + (f"/{subdir}" if subdir else "")
    req = urllib.request.Request(url, headers={"User-Agent": "heracles-research"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())


def read_readme(repo):
    url = f"https://huggingface.co/datasets/{repo}/raw/main/README.md"
    req = urllib.request.Request(url, headers={"User-Agent": "heracles-research"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.read().decode("utf-8", errors="replace")[:3500]
    except Exception as e:
        return f"(no README: {e})"


def main():
    for repo in REPOS:
        print("=" * 60)
        print("REPO:", repo)
        items = list_tree(repo)
        for it in items[:40]:
            sz = it.get("size", 0)
            print(f"  {it['type']:9s} {sz/1e6:9.1f} MB  {it['path']}")
        if len(items) > 40:
            print(f"  ... ({len(items)} total items)")
        for it in items:
            if it["type"] == "directory":
                sub = list_tree(repo, it["path"])
                print(f"  -- subdir {it['path']}/ ({len(sub)} items):")
                for s in sub[:15]:
                    print(f"     {s['type']:9s} {s.get('size',0)/1e6:9.1f} MB  {s['path']}")
        print("\n--- README preview ---")
        print(read_readme(repo))


if __name__ == "__main__":
    main()
