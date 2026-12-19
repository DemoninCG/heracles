# D44b · Which copy of the mailbox is live?

The [W MAME launch](echo/W-mame.json)
`6b93748aca3713057e5686c26215b3eb4d04ce9ec12a4a39686393fd6b602c96`
stopped at `cross.lua:9`, **before BOOT or any command**. The other
three D44 jobs were launched concurrently. Preserve every file. The
original driver and [D44 gates](echo.md) remain frozen. A Python
configuration dry run before launch also caught the MAME-only commands
formatter trying to print strict's null settle field; no guest involved.

W's only on-disk signature is at 808,940, offset 492 of sector 1,579;
G's at 809,484, offset 12 of sector 1,581 (zero based). The D30 reader
accepted `HRC1MAIL`, version 1, any nonzero 32-bit field at +56; `live()`
then required 1,572,864. The W sector contains the version but **not**
the size. Hypothesis: a disk read buffer in the Mac's RAM happens to
have nonzero bytes off the end. This isn't a license to ignore an
actual fallback or to wait until a preferred measurement.

1. One **read-only** W boot, same MAME, ROM, disk and 120-frame scan
   cadence, up to frame 4,080. Issue no command. Log each signature
   location, its version, status, candidate size, whether the entire
   aligned-to-disk sector matches W's bytes and whether the initial
   mailbox outside the published field is intact. Search RAM rather
   than a hard-coded address. Require the first old match to be the
   tail of an exact copy of W's sector with an **impossible** size,
   and a later unique initialized mailbox with the actual full TT and
   packed bank. Check all possible allocation outcomes including the
   tiny fallback. Stop on any ambiguity or real allocation discrepancy.
2. Only if established, issue the missing W series once using the same
   driver with a stronger locator. A complete newly published mailbox
   has version one, a size the allocator can produce and bytes 12–55
   and 60–255 zero. Require a unique match and the full size, signed
   cells and pointers as originally locked. Fail on a smaller live
   table. Keep **exactly** the original command stream, settlement,
   parity checks, comparison and pricing. No repeats of any search,
   no replacement of evidence. Keep the locator correction only if
   it eliminates the demonstrated false positive, keeps the unique
   live one on the passive trace and passes every W search.
