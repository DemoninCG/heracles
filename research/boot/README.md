# Booting the Plus with room for more knowledge

**Rule from 27 December 2026:** the game must boot an unmodified 7.8336 MHz Macintosh Plus with 4 MiB of RAM from one 800 KiB floppy and play unaided. It can use a smaller system, supply its own runtime or use the machine's built-in ROM directly. Everything else needed to boot and play belongs on that disk. The requirement to carry System 6 and the Finder has been lifted.

## First measurement

I kept the released Heracles 3.6 application byte for byte. In a temporary copy of its HFS image I made Heracles the shell as well as the startup application, removed Finder and Desktop, and repacked the System resource fork. I kept Chicago, Geneva, Monaco and the simple beep, dropped the other font families, extra alert sounds and seven desk accessories, and retained the System patches and boot code.

| Allocated bytes | Release | Test |
|---|---:|---:|
| Heracles | 152,064 | 152,064 |
| System, both forks | 539,136 | 390,144 |
| Finder | 109,568 | 0 |
| Desktop | 6,656 | 0 |
| Boot and filesystem overhead | 6,656 | 6,656 |
| **Free** | **5,120** | **270,336** |

That is **259 KiB recovered, 264 KiB free**. For current planning use the [finished ROM-only disk](#current-research-baseline), which leaves 677 KiB free.

Both images booted from the same Plus ROM on the Max Plus interpreter and JIT. All four runs produced identical initial screen pixels (PBM SHA-256 `320cae3cf8c32e83cb8d9d4d86cc98831da08e8e95bcc0c3380c6f292e63de1b`), allocated the full 1 MiB transposition table, counted 8,902 legal move sequences at depth three, and played `1...d5` after `1.e4` at 4,096 counts (depth 5, score −23).

This was a boot and play check. Physical hardware, menu and quit behavior, long games, and loading a new model into the space remain untested. The reduced image is a temporary research fixture tied to the exact release layout. The release and normal build are unchanged.

## RAM is a separate experiment

The [current application](../../heracles/mac/main_mac.c#L1110-L1143) requests up to 1 MiB for the transposition table. Dropping to 512 KiB would release 512 KiB. In the [earlier fixed-count experiment](../../heracles/review/measurement/v35/s13_tt_curve/summary.json), 512 KiB and 1 MiB scored +4.58 [−4.95, +14.12] and +4.24 [−5.64, +14.13] self-play Elo respectively **against 2 MiB** at 98,304 counts. At 200,000 counts only 1 MiB was tested against 2 MiB: −7.47 [−25.77, +10.80].

The relevant price is 512 KiB versus 1 MiB in the new player at tournament time. Measure that change separately, then with the knowledge it funds. Check peak use during startup and verify that the other accelerators still allocate.

## Reproduce

From the repository root with the [normal Max Plus prerequisites](../../docs/WINDOWS.md), the release disk and Python:

```sh
python -B research/boot/probe.py
```

[probe.py](probe.py) checks the release digest before manipulating its known catalog layout. It creates disposable images and uses the project's [mailbox driver](../../heracles/match/mac_driver.py). No modified system image is distributed.

## Current research baseline

Use the [finished minimal build](../../floppy/README.md) for packing and memory estimates. The original 3.6 release remains the opponent. The [final manifest](../../floppy/Heracles-3.6-minimal.json) identifies the tested raw disk by SHA-256 `4e9add712c05479f3f1c2716711d26be09b196ede53dbab03f286671a15edc1a`.

- **125,862 bytes used**, 246 sectors occupied. There are **677 KiB (693,248 bytes)** of whole sectors available. This is the same sector count as the interim `a77021fe…` build. The [loader's scratch area](../../floppy/boot.S#L23-L26) has moved; the earlier seven-sector growth constraint in the literature notes no longer applies. The [builder](../../floppy/build.py#L179-L186) now checks the disk size and the end of the expanded image separately.
- On disposable copies I confirmed **318,978 bytes free on the application heap**, a 1 MiB transposition table and readiness at tick 3,047 on both Max Plus cores. Both passed start-position perft 4 (197,281) and the 51 special searches (move, score, completed depth and count). I used [the longer startup wait](../../floppy/check.py) because the usual driver allows only 2,400 ticks. The floppy project's README reports the full suite and MAME checks separately. Physical hardware remains untested.
- Allow roughly **188,000 additional resident bytes** before risking the optional caches, per the floppy developer's estimate. Measure actual allocation order, largest available block, stack and expansion peak for each port. A compressed model and its expanded tables can both remain resident. The extra disk space is much larger than this memory allowance.
