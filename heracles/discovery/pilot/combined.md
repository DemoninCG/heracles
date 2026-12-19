# D16 · Add W2 to D11

After the D15b JIT, before building a combined image. The D15b preference
is W2. Require W2 interpreter parity before using it. Combine **only**
`d11-all` and `d15-W2`, including the underpromotion aliases, TT, fallback,
book, actual clock and all SprintAD search parameters. Predicted additive
savings vs `d03-ref` are 11,836 ordinary and 15,377 late, tolerance 0.05
percentage points. Predict little interaction as these scans and the
earlier kernels have no overlapping edits except boot initialization.

Require every D11 gate and all 203 JIT and interpreter submissions, at
least eight installed blocks free, full TT, same linked kernels, D15b
interpreter differential with forced-null fallback, actual table contents
checked at boot on the clean disk, and D11's second workload at identical
stops. Check the move transitions as well. Keep for **development** only
if >1.4% ordinary and late vs stock, >0.25% incremental ordinary vs D11,
no late loss and faster than D11 on the second workload. No retuning.

Do not spend unused optimization time inside an unchanged fixed-count
game; D17 will let the clock change the stops. Disk timestamps may change
between builds. Preserve application identity and the tested disk hash.
