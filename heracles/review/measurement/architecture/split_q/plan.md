# Split Q · timing experiment

20 December 2026. After observing the [cache misses](offset.json), before
building or timing any of these disks. This is a cost experiment for 3.5.

Start from the [3.4 source delta](../../v34/final/README.md) in a private
directory. Give its two views 64 fast and 48 slow lanes each. To make the
two outputs equal, use the rematched H64 seed 2 inputs and copy the first
24 packed pairs into the last 24 pairs at load time. Set only the extra
output weights to zero. The 68000 kernels must still load, update, save,
test and look up the duplicate pairs whenever their width calls for them.
Keep direct input rows, P1 within groups, N1 fusion for eligible quiets,
QA128, all search settings, book, 2 MiB TT and 256 KiB evaluation cache.

Time four builds on Max Plus:

1. **wide**: update and read 112 in both searches, ordinary cache.
2. **tagged**: same, but give Q its own tag and XOR the index with 32768.
3. **read**: same tags, still update 112, read only 64 in Q.
4. **split**: same tags, update and read only the fast 64 in Q, lazy
   independent slow catch-up in main search. No fall-through from Q.

`wide` must match the qualified H64 traces. The other three must match
each other. Changing cache hits can change the Q2 parent shortcut and
collisions, even though the heads agree, so compare with `wide` by
ticks/count and give the exact matched-tree differences separately. Use
all ordinary, late and second searches; the 51 specials check parity.
Report costs even if the changes lose. Also check the split with **live**
slow weights: use the original 3.4 H112 in a separate correctness build
and compare to a host that updates everything. Its untrained prefix
has no standing as an evaluation of playing strength.

The padded disk measures runtime, not the storage requirement of a new
trained net. A player still needs its own compression, installation,
arithmetic bounds, memory checks, host strength tests and equal clocks.
