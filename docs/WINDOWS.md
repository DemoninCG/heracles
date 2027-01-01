# Heracles on Windows

Run these commands in **PowerShell from the repository root**. The host programs run natively on x86-64 Windows. Only the optional Macintosh cross-build needs a Linux container.

## Build and verify

Use 64-bit MinGW-w64 GCC, native GNU Make and Python 3.10 or later on `PATH`. The JIT needs a CPU with MOVBE and POPCNT and permission to allocate executable memory. The host suite uses only the Python standard library.

```powershell
gcc -dumpmachine                 # x86_64-w64-mingw32
make --version
python --version
make -j4 check
```

If your GNU Make executable is `mingw32-make.exe`, substitute `mingw32-make` for `make`. With MSYS2, install `mingw-w64-ucrt-x86_64-gcc` and `mingw-w64-ucrt-x86_64-make` and add `C:\msys64\ucrt64\bin` to your PowerShell `PATH`. Use a native Windows Python interpreter.

`make -j4 host` builds the following without running the tests:

| File | Purpose |
|---|---|
| `heracles\engine\heracles_uci.exe` | Heracles 3.6 C engine for a UCI client or host matches |
| `heracles\engine\probe.exe` | Fixed-work replay with a 1 MiB transposition table |
| `maxplus.exe` | Headless Macintosh Plus emulator, including native x86-64 JIT and interpreter |

`make check` runs 11 perft cases, UCI and JIT smoke tests, a synthetic 68000 program on the interpreter and both JIT settings, and 11,972 full search traces against the recorded 3.6 results. No Apple firmware is needed. The trace test is for the release configuration; a research variant can legitimately choose different moves. Run `make clean` before changing compiler flags. It preserves Mac builds and named experiment results under `heracles\build`.

## Host experiments

```powershell
make -C heracles/engine bench
python -m pip install chess
$engine = ".\heracles\engine\heracles_uci.exe"
python heracles/match/node_match.py $engine $engine --nodes 1500 --workers 2 --max-pairs 3 --fresh-games
```

This plays six games with colors reversed for each opening. Substitute a second executable to compare two engines. Use `--results path.json` for a machine-readable record. Fixed node limits compare search decisions; use emulated Mac time for hardware performance.

For architecture experiments, `make simple` builds [Heracles 3.6 Simple](../research/simple/README.md). Omit the second executable to play against it. `make check-simple` replays the recorded searches through its UCI interface.

For the optional NNUE and tuning tools:

```powershell
python -m pip install numpy scipy
python heracles/mac/nnue_lanes.py heracles/engine/nnue_data_v33.h --verify heracles/engine/nnue_lanes.h
make -j4 tuners
```

The last command builds `train_nnue.exe`, `texel_tune.exe` and `gen_kpk.exe` under `build\win64`. It needs GCC with OpenMP and pthreads. These historical trainers require separate data. Use explicit output paths outside the engine sources: for example, `.\build\win64\gen_kpk.exe build\win64\kpk_raw.h` generates the expanded bitbase, while the release uses a compressed header.

## Macintosh application and disk

Start Docker Desktop in Linux container mode. To use Podman instead, set `$env:CONTAINER_ENGINE = "podman"`.

```powershell
make mac
```

The first build downloads `ghcr.io/autc04/retro68`. The build compiles the C and assembly, compresses CODE 2, and checks the application against the one on a temporary copy of the shipped 3.6 floppy. If the payload differs, it replaces the application and reads it back to verify the installation. This keeps the original disk intact and avoids using another HFS sector when the payload already matches. Set `SYS6_BASE` to use a different raw 800 KiB bootable HFS System 6 disk with a `System Folder`. `AUTOLAUNCH=0` selects Finder on the supplied 3.6 disk.

Under `heracles\build`, the outputs are `Heracles.bin`, `cmake\Heracles.code.bin.gdb`, `heracles_boot_800k.dsk` and `heracles_boot_800k.dc42`. Compare the printed application hash (excluding the MacBinary header) with `application` in [engine.json](../heracles/releases/3.6/engine.json). Disk timestamps can change when a new application is installed.

To save a named build with its host executables, disk, ELF, flags and manifest:

```powershell
python heracles/review/measurement/v35/speed/build.py baseline --host
```

Results go to `heracles\build\fast35\out\baseline`. Use a different name for each experiment. The script uses this checkout unless `FAST_TREE` or the historical `heracles\build\fast35\work` tree is present. Mac builds share a CMake directory per checkout; run them sequentially. The C probe and Mac search use different implementations, so check any changed parameters on both targets.

## Run the Mac engine

Provide your own **128 KiB Macintosh Plus ROM**. Max Plus looks for `vMac.ROM` in the repository root. To use an existing ROM elsewhere, set `$env:MAXPLUS_ROM = "C:\Mac files\vMac.ROM"`. You can use the shipped disks without Docker.

If you have MAME's `macplus.zip`, put it in the repository root and run:

```powershell
python heracles/mac/make_rom.py
```

This interleaves `342-0341-c.u6d` and `342-0342-b.u8d`, verifies the Macintosh Plus v3 checksum `4D1F8172`, and writes `vMac.ROM`. It preserves the ZIP and refuses to overwrite a different ROM. Git ignores both files in the repository root.

To test the engine with the ROM:

```powershell
$disk = "heracles/releases/3.6/Heracles-3.6.dsk"
python heracles/match/bench_68k.py $disk
python heracles/match/bench_68k.py $disk --core interp
python heracles/review/measurement/v35/speed/lab.py bench $disk --suite all -j 2
python heracles/match/sprt.py --base $disk --test heracles/build/heracles_boot_800k.dsk --workers 2 --max-games 4 --no-sprt
```

The benchmark runs guest perft and six timed searches. `lab.py` checks the 299 release searches and reports counts per second. `sprt.py` requires `chess`. `MAXPLUS_EXE` overrides the emulator path. The mailbox driver leaves `--fast-smc` off for System 6 boot. `JIT_STATS=1` enables emulator statistics; the optional `JIT_PROF` signal sampler is Linux-only.

The `tests/bench_macplus.py` and `tests/check_cm2000_accuracy.py` workflows specifically need a Chessmaster 2000 disk (`CM2000_DISK` or `game.dc42` in the repository root). Optional tools can use `CHESSMASTER_ROOT`, `STOCKFISH`, `PATRICIA`, `LICHESS_OPENINGS` and `SYZYGY_PATH` for external installations and datasets. Archived research scripts may still depend on the original Linux environment, external projects or deleted work trees.

New style analyses default to `heracles\build\style_analysis` and `heracles\build\style_supplement` to protect the archived 3.2 results. `style_posthoc.py` still reads the archive by default; use `--results` and `--supp-results` to select new JSON files.
