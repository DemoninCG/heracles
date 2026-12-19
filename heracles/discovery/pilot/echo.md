# D44 · Is the gateway saving specific to one emulator?

While D43 is running, before these replays. [D40](threshold/result.json)
`7c768ce6259f2e11d945350fc516e1946ca525c28aeca25d84847afb27f7e514`
replaced an AB call and return with a shared entry and tail jump at
the unchecked horizon. This changes the mix of stack traffic, instruction
fetches and taken branches. Recheck that particular effect with the
original G and its **same-wire, no-bypass W**. Reuse earlier observations
of SprintAD (R) and J on their actual shared cases. No variant selection.

* [D30](cross.md) strict Max Plus at .95, all 203 submissions **plus**
  the 96 second-workload submissions at their original cap. Keep the
  bank and the full 1,572,864-byte TT. Confirm live D37 packing by both
  b1–c3 knight row bases, signed inverse tags and bounds on both emulators.
* [Same MAME](cross/result.json), same 13 commands timed, plus eight
  cold second-workload searches, indices `range(0,96,12)`, cap 65,536.
  The host at index 12 finds mate after just 43 counts; allow a zero
  internal tick only there. Keep it in sums and signs. One boot per disk,
  120 frames to settle after discovery. Report mailbox delivery and frame
  drift. Use real PLAY_MOVE history and NEW_GAME resets. Require all
  move, score, depth and count fields against the frozen SprintAD host.
  Log raw observations before scoring. Stop on error, no timing retry.
* Require G faster than W in each suite on strict and MAME and within
  0.50 percentage points of the production saving on **matching indices**.
  Require the same against J and R where strict and MAME data exist.
  Treat an inconsistency as a reason to investigate timing before
  relying on this ranking. No physical-machine or player inference.
* **Method replication.** The D30 multiplier was fitted on four R
  searches and checked on J in D32. Test it without refitting on both
  new programs, including the previously unmeasured second subset.
  Require lower summed absolute tick error than **both** 1 and 0.95
  for each arm and each subset. Also test the cheaper way to estimate
  an **increment**, scaling the production W−G difference directly
  instead of scaling each elapsed time for separate absolute estimates.
  Compare the absolute error of the difference by subset with using
  the unscaled production difference. Retain scaled increments only if
  they halve pooled error and help in each subset. Never change match clocks.
