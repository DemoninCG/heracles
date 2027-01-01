# Heracles releases

| Version | Disk image | FIDE estimate at 40/2: today (1986) | Record |
|---|---|---|---|
| **3.6** (final) | `3.6/Heracles-3.6.dsk` | 2626 ± 60 (2681 ± 48); CCRL 2697 ± 20; +330.9 self-play Elo over 3.3 | [`final33/plan.md`](../review/measurement/v35/speed/final33/plan.md) |
| 3.5 | `3.5/Heracles-3.5.dsk` | about 2495 (2590), from +164.4 over 3.3 | [`v35/final`](../review/measurement/v35/final/README.md) |
| 3.4 | `3.4/Heracles-3.4.dsk` | about 2440 (2550), from +94.8 over 3.3 | [`v34/final`](../review/measurement/v34/final/README.md) |
| 3.3 | `3.3/Heracles-3.3.dsk` | 2366 ± 57 (2499 ± 43); CCRL 2312 ± 22 | [`method/v33`](../review/measurement/method/v33/README.md) |
| 1.0 to 3.2 | `older/` | see the [engine README](../README.md) | |

How these are estimated: [`rating/README.md`](../rating/README.md).

`.dsk` is the bootable 800K floppy, `.dc42` the same disk for Apple Disk Copy 4.2, `.elf` the linked program with symbols, `uci` the engine for Linux, `probe` the C reference that replays searches. Each `-source.tar.gz` holds the complete `engine/` and `mac/` folders.

## Heracles 3.6, locked in on 2026-12-25

890.17 counts/s on the emulated Mac Plus, +78.2% over 3.5. The engine is the one that played the match against 3.3 except for the version digit (`589158e`), verified across 299 searches on both emulator cores, 2,000 held-out and 9,673 stress searches, every evaluation-cache write in 2,299 searches, four kinds of memory failure, move generation, boot, memory and disk space. The Mac UI was subsequently polished with native 1:1 `28×28` Staunton pieces, crisp `7×9` coordinates, and optional pondering (off by default and disabled in mailbox evaluations), leaving `heracles/engine/` and the 68000 assembly cores untouched and re-verified on all 299 suite searches (1,381,606 main ticks, 890.17 counts/s, 5,120 bytes free on the 800K floppy). Checksums are in `3.6/engine.json`.

Build from this repository with GCC and GNU Make. The Mac disk build runs Retro68 via Podman on Linux or Docker Desktop on [Windows](../../docs/WINDOWS.md).

    make host
    make mac

The host engine is `heracles/engine/heracles_uci` (`.exe` on Windows). The disk build uses a copy of the release floppy unless you set `SYS6_BASE` to another raw bootable 800 KiB System 6 image. It writes `heracles/build/heracles_boot_800k.dsk` and `.dc42`. The current build scripts set the three 3.6 compiler flags automatically. To build from the historical source archive on Linux, set them by hand:

    HERACLES_CFLAGS="-DHERACLES_V33 -DC3=3 -DQ_MARGIN=31" SYS6_BASE=/path/to/sys6_800k.img bash mac/build_mac.sh
    cd engine && gcc -O3 -std=c99 -DHERACLES_V33 -DC3=3 -DQ_MARGIN=31 engine_unity.c uci.c -o uci

The commit history of the speed work, all branches, is in [`work_history.bundle`](../review/measurement/v35/speed/patches/); 3.6 is `589158e`.

## Cleanup of 2026-12-25

The experiment builds in `heracles/build/` and the work trees next to the repository were deleted. All historical development and research branches have also been removed so only `master` remains; findings from the three unmerged research branches (`approx/v3.2`, `method/m1`, `review/search-ideas`) are summarized in [`docs/ARCHIVED_BRANCHES.md`](../../docs/ARCHIVED_BRANCHES.md). Sources, patches, notes and results from those folders are in `heracles/build/archive/experiments-2026-12-25.tar.xz` and the trained networks in `networks-2026-12-25.tar.xz` beside it; both are ignored by git, and paths inside start at the former parent folder. Raw data over 100 KB of the experiments in `discovery/` and `recursive/` was removed from the repository and remains in commit `bb20b45`. Older documents and scripts still name the deleted folders, including the `R*-audit.zip` packages, whose files are all in git or in that archive.
