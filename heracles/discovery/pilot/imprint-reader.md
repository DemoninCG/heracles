# D56 · Normalize the next basic block's address

[Lock](imprint.md). The first link reader
`b2111177fc6dcd97f020fb746546995f56ae6fbed3e498a67608bec105ea2d50`
stopped on C before booting either disk. The writer and all seven
calls including the arguments and cleanup matched. The reader also
compared 26 bytes **after** each call to catch the AB delayed cleanup.
The first Q site ends in `RTS` after 20. The *next* block begins
`2039 000f1e0c` in production, `2039 000f3078` in the lab. Both are
absolute loads from `g_ctx+36` (.bss relocations at `ec8e` and `ed12`).
The lab includes a private board.

Use the one mechanical correction. Check that address against the
symbol on each link and normalize just those four bytes. The check
program also recognizes the existing C diagnostic by manifest
`967a6750150d1d4db234682bfeff4b1ca4d6eb6223f6069ff414044e9b056941`
and resource fork
`05001bfc8ad475733fa3d45da0125ea79099c6082b21e7d1c913cd82d79d41da`.
Reuse it; new roots build as usual. The additional failed invocation
ran 25,600 host C cases, no guest work. The dry reader preflight also
corrected the board-load offset from 8 to 10 before this invocation.
