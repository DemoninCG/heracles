# Secondary comparisons · before opening either M8 ledger

All methods were frozen before games. Four extra diagnostics to interpret
them, not revisions to the two primary tests:

1. Given the 100 shots, how large a nominal winner should we expect
   by chance? Use the eight independent pooled-response SEs. Assume
   normal errors and calibrate the maximum absolute z over the **fixed**
   sign vectors under zero response. Draw 100,000 sets of eight standard
   normals with a fixed seed. This preserves shared game noise; the
   100 selectors do not get 100 independent game results. Also report
   the omnibus sum of squares. Approximate, conditional on the menu.
2. Can predicting a magnitude beat predicting zero? [scale.py](scale.py)
   fits one nonnegative slope through zero on each rule's four signed
   M4 contrasts with M8's weights and tests on the eight new ones.
   Compare mean squared loss in pp². Keep the scale frozen even though
   the sample of four edits is small and at twice the work.
3. How do actual short games compete on the **same 98k transfer test**?
   Choose by the sign of the 32-pair-per-axis short direct matchup,
   ties by coin. Also integrate over uniform subsets of 1/2/4/8/16
   short pairs per axis **exactly**, using the observed counts of pair
   margins. Price short play by measured wall time per count in the
   short tournament. Include a comparator using all 1,024 short pairs
   on the eight directions and the same M8 mixture. Report transfer
   and paired differences, not a new short primary.
4. Estimate sensitivity to a generic directional bias: what if every
   hand-coded target should be turned down? Report always taking the
   negative sign as another descriptive comparator. Calculate the
   effects of omitting each one of the directions for both primaries.
