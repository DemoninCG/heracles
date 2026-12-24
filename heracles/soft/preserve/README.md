# P12 · Recompute the register contract after every caller change

**Keep the existing saves.** On H64 [P8](../ports/README.md),
416,252,400 variable register-preservation clocks looked removable
in principle. A conservative caller analysis proved exemptions worth
only 23,470,400 clocks, about 190 ticks with free wiring. The panel
threshold was 303. Transferring even one of these exemptions by
register name to [P9](../callers/README.md) would be unsafe.

[Plan](plan.md) · [walkthrough](ledger.md) · [executed challenge](paths.md)
· [results](evidence/result.json)

## Which registers does the caller still need?

[Recover](demand.py) each private MOVEM mask and all 17 actual
call sites, including unused sites. Track low byte, next byte and
upper word separately for D2–D7/A2–A4. Check backward demand
against forward search for an unoverwritten read. Calls, indirect
jumps, exits and unknown instructions demand all tracked inputs.
Count 8+8 clocks per exempted register. No mask common to every
caller helped. Per-caller exemptions captured almost all the
per-site opportunity. [Relaxing barriers](relax.py) gives a
sensitivity estimate, not permission to clobber the registers.

P8 AB make no longer needs D5. Recompile the caller in P9: now
it's **D6**. The static search for D5 stops at `jmp %a0@`. Trace
the actual continuation with a [private interpreter](paths.py);
after a rejected move, `cmpal %d5,%a4` was the first D5 use after
dispatch **54,893 times**. Both outcomes of the following branch
occurred. This is an executed refutation, stronger than reaching
an opaque instruction in a static analysis.

## Can the return value select a cheaper convention?

On 392,646 private returns in the P9 short trace, the static site
price was 2,747,152 clocks. [Splitting by result](answer.py)
raises that to 3,257,152: **26.33** tick equivalents against a
nominal 34, even with free dispatch and advance knowledge. Knowing
the whole executed path to the next barrier gives 67.87 ticks.
Neither the recorded dead sets nor knowledge of a future path is
a general contract. No player change.

With [the guarded launcher](../regions/README.md#reproduce), replay
the six [sealed files](evidence/hashes.json) offline:

```sh
run heracles/soft/preserve/seal_demand.py
```

The observer used the P9 short panel, not full suites. The audit
checks every recorded edge, computed destination, answer split,
site frequency and both directions of the demand calculation.
