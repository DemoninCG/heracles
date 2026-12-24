# P12 · Let a continuation price its predecessor's save set

After P8 and P9, the named private kernels still spend over half a
billion H64 panel clocks in register preservation, including a small
public component. Which registers should they preserve for **this**
caller? Avoid inventing another ABI on the strength of gross traffic.
Start with a mechanical estimate on fixed code. No player credit here.

## Development census

Use the sealed P8 `three` H64 full panel PC trace. Take every direct
private call in the linked engine, including compiler duplications and
unreached calls. Extract the actual MOVEM mask, split each private
entry at its first save, account for any early returns that precede
that save. Derive the required live-out set from the caller, not the
set used by the callee. Include D2 (saved despite the public C ABI)
and exclude A5–A7 from negotiation. Assume opaque calls may read
everything. Handle restored registers, divergent paths and partial
overwrites explicitly; never infer a kill from a dynamic trace.

Compare four permission levels on the *same* executions:

1. Keep every save. Price only the 8+8 clocks per register actually
   transferable, separate from fixed MOVEM and JSR costs.
2. One reduced mask per primitive, common across all incoming calls.
3. One per caller and primitive, registering a different contract for
   each group.
4. A separate mask per actual machine callsite. Do not assume the
   compiler will accept different inline-assembly constraints at
   machine sites derived from a shared source expression.

Reconcile complete counts against prologues, exits and public users.
Report useful work *certified* by this analysis, unknown cases and
residual overhead separately. Charge at least the surviving MOVEM
overhead, keep the public entry. Check portability of chosen masks
on the **different** P9 `77` caller using only its 1/8 traces, after
freezing the analysis on P8. If the common or per-caller opportunity
misses 0.2%, decline that level as a stand-alone backend and measure
the limitation before proposing a more expensive language. These are
fixed-code feasibility results, not a lower bound on a future player.

The experimenter supplied the sites' class, grammar and tiering. Only
the masks, regions, weights and intersection policy are mechanical.
Private builds in `build/soft/preserve`; P2 power, CPU and thermal
limits. No new games, model or guest runs in this stage.
