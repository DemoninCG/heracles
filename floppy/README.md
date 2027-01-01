# Heracles on an otherwise empty floppy

`Heracles-3.6-minimal.dsk` boots a 4 MB Macintosh Plus straight into Heracles 3.6. It uses **125,862 of 819,200 bytes and leaves 693,248 free**, compared with 5,120 on the release floppy. There is no System file, Finder or file system. The boot blocks load Heracles from the first 246 sectors, and it runs on the ROM alone.

**The image is not in the repository**, because it contains the letters of Apple's Monaco 9 font. Build it from the release floppy as shown below.

The engine and UI are the machine code of the 3.6 release. Only the addresses that its relocation tables name differ, and five unused functions are blank.

| | Release floppy | This floppy |
|---|---:|---:|
| Free on disk | 5,120 bytes | **693,248 bytes** |
| Free memory once running | 178,658 bytes | **318,978 bytes** |
| Release search suite | 299 exact | 299 exact, 0.2% faster |
| Boot blocks to a ready engine (MAME) | **33.5 s** | 51.9 s |

Starting takes about 18 seconds longer because the 68000 spends about half a minute on decompression.

## Build and check

```powershell
python floppy/build.py      # also writes .dc42 and a .json report
python floppy/check.py      # needs maxplus and vMac.ROM, like the other guest tests
```

This needs GCC, Python and the Retro68 container, which only assembles `boot.S` and `start.S`. For a new engine, run `make mac`, then:

```powershell
python floppy/build.py --elf heracles/build/cmake/Heracles.code.bin.gdb --app heracles/build/Heracles.bin -o new.dsk
```

An engine that is too big for the System 6 floppy makes `make mac` stop at its last step. The two files used here have been written by then.

To write a real floppy, use the `.dc42` with Disk Copy 4.2 as described in the [engine README](../heracles/README.md). Another Mac will call the finished disk unreadable and offer to initialize it. **Choose Eject.**

## What is different in use

* **Quit** ejects the disk and restarts the Mac, since there is no Finder.
* Desk accessories are gone from the Apple menu. Heracles never opened them.
* The Command-Shift keys (eject, screenshot) are off, and inserting another disk does nothing.
* Open menus are a few pixels narrower, because the ROM draws them.

## How it works

| File | Purpose |
|---|---|
| `link.py` | Links the release ELF to a fixed address. This replaces the resource fork, Segment Loader and runtime relocation. |
| `pack.c` | Compressor, with a reference decoder that checks every result |
| `boot.S` | Boot blocks: 468 bytes to load and decompress |
| `start.S` | Sets up what System 6 and Retro68 normally would, then calls `main()` |
| `mac.py` | Reads the menus, Monaco 9 and the desktop pattern from existing files |

| On the disk | Bytes |
|---|---:|
| Loader | 468 |
| Code, 119,880 bytes before compression | 39,356 |
| Tables, menus and font | 14,129 |
| Network, output curves and opening book hashes, stored as they are | 71,909 |

## Room to grow

* **Memory is now the tighter limit.** About 188 KB more can be used before the optional caches in `init_edges()` start to drop out.
* The loader can handle a full disk. I tested it with 150 KB of extra data.
* Add large tables that are already compressed to `RAW` in `build.py`, and to the list at the end of `start.S`. Decompressing 150 KB of random data added 68 seconds to the start. Raw tables only take the time to read them.
* Entropy coding the prefixes of the network's Rice codes would save an estimated 1.2 KB more, for about 11 seconds at every start. I left that out.

## Checked

* **Max Plus, both cores:** all 299 release searches, move generation, and the same pixels as the release floppy after mouse moves, menu commands and buttons. Three 70-move sessions with pondering lost no memory.
* **MAME 0.277 with original ROMs v1, v2 and v3:** boot from the simulated drive, move generation, four searches and Quit.
* **Not tested:** a physical Mac, or any other model. The release floppy and this one both fail to start with 2.5 MB in MAME.

`heracles/match/mac_driver.py` gives up after 2,400 ticks and this disk needs about 3,050. To use it with `sprt.py`, `lab.py` or `bench_68k.py`, raise `range(20)` in `_boot_and_find`. `check.py` has its own longer wait.
