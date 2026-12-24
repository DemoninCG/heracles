#!/bin/bash
# assemble the core alone: asmcheck.sh  -> size and undefined symbols
cd /home/corban/heracles/heracles/build/fast35/work/heracles
podman run --rm --network none -v "$PWD":/src:ro,Z -v /home/corban/heracles/heracles/build/fast35/scratch/asm:/out:Z ghcr.io/autc04/retro68 bash -c 'B=/Retro68-build/toolchain/bin/m68k-apple-macos; rm -f /out/core.o; $B-gcc -m68000 -c /src/mac/core68k.S -o /out/core.o 2>&1 | grep -v multiversal | head -60; $B-size /out/core.o; $B-nm -u /out/core.o | tr -s " \n" " "; $B-objdump -d /out/core.o > /out/core.dis'
