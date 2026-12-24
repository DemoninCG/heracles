# P8 · Can the optimizer choose and open a call boundary?

P6 measured enough traffic to guide a whole-engine pass. Its operator
still chose the region. Start instead with every executed transfer
to a named assembly primitive in the frozen P2a H64 profile. Rank
call **boundaries**, not functions. Find which ones join to source
calls, reconstruct the caller's outgoing stack, and follow shared
entry stubs into the actual consumer of the arguments. Charge only
the instructions on each edge, not a second copy of its callee.

## Exploratory observations before locking a selector

The hot search entry for make consists only of saves, a constant and
a jump. Looking inside its own symbol sees **zero** argument reads.
The sibling `make_move_fast` contains the real ones, including both
bytes of one argument, and a word test hundreds of bytes later.
1,576,426 direct search calls vs 1,581,110 visits to this common body.
Undo, SEE, tactical generation and evaluation have different sources
of pressure. The operator has seen counts. Treat this as development
of a mechanical selector; a retrospective rank isn't blind discovery.

## Permissions to price separately

* **Caller:** direct C sites in one translation unit, originally
  targeting a stack entry; retain the public ABI for every other user.
  Charge actual pushes and cleanup, including cleanup coalesced across
  calls, and estimate the required register moves rather than assuming
  free inputs. Reject missing or ambiguous stack maps.
* **Glue:** generate a private register entry into the same saved frame.
  Prefer reusing destination registers; no caller may assume that a
  volatile register survives a call. Keep unconsumed late arguments on
  the stack if necessary. Compare this to the compiler's own decisions.
* **Internals:** price transporting a later predicate in a dead part
  of an otherwise live register. Require all incoming and outgoing
  paths to agree, including the public entry, callbacks and rollback.
  Pay for encoding, testing, any width changes and duplicated setup.
  Treat a full-register sign test as a consumer of the sign bit only
  if all flags other than N are dead. A pre-existing word store can
  expose a byte that would otherwise need a shift.

An operator supplied this primitive vocabulary. Require the pass to
derive the graph, boundaries, site list, prices and legal placements.
Retain counterexamples and compare automatic choices with the best
measured member of the declared search space. Freeze implementation
and selection policy before Mac screens. A separate model experiment
can change the region, internal representation or operation vocabulary
only where there is a machine-checkable contract for that permission.

Use P2a `local` at H64 and the P6b matched lean control at H112.
Preserve all submission traces, public registers, complete board
and undo, lazy slots, king-check propagation, search charges and
poll opportunities. Require interpreter differential diagnostics
including invalid/undone moves. Price isolated children and joins
on the stock emulator. Same panel and full gates as [P2](../paths/plan.md),
H64 before H112, two independent resource limits. Use private builds
under `build/soft/ports`, guarded with power-saver, nice 15, shared
100% CPU and 80°C suspension. No games or Elo inference in this test.

## P8a · selection and mechanism study, after inspection

Three equal-budget selectors, given the same grammar and linked
counts: estimated savings (caller copies/cleanup plus first argument
load per slot above 4 clocks), gross entry symbol, gross including
directly shared entry bodies. Both gross orders use the same list
of eligible interfaces. Record best prices at 1, 2 and 3 nominations
as well as regret vs the best measured singleton. Don't count the
fifth, Q generator, as tested: no selector nominates it in three.
This compares rankings on known code; it isn't a blind test.

Generate one register interface per nominated boundary. Enumerate
the two data and two address placements, favoring eliminated copies,
then source order. Use a strict whole-function shape check for each
supported transport. For shared make, additionally compare glue only
(retain the late argument's original stack slot) with internal
transport (preserved upper register bits, with word/byte extraction
from a dominated store). Compare all three leading savings cuts
together, plus prefixes of length two. Attribute changes against the
standalone player; combined effects needn't be additive.

Price these seven H64 players exactly once each. Require actual
interpreter checks of both geometries of the shared entry, old vs
new calls, including dirty-register checks, near-threshold SEE,
the generator's scored and raw returns and the Lasso regression
positions. Share diagnostics only at equal linked kernel signatures.
Freeze the fastest qualifying individual and fastest qualifying
combination by panel ticks, installed bytes then key. Full-test and
transfer only the best individual, plus the combination if it
passes the incremental panel gate over the individual. The latter
must also pass the incremental full gate for independent credit.
H112 uses identical choices and the P6b matched baseline. No
reselection on transfer. Record compile failures and invalid arms.
