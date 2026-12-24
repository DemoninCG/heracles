# P10 · Remove the intermediate answer

P8 abstracted the entrances to public primitives. Look inside the
linked program for a cheaper **exit** contract. A leaf may materialize
a result that the caller immediately tests; a second caller may use the
same result arithmetically. Reconnect a separate continuation for each
terminal, without assuming anything about chess legality or the state
of an earlier board. Charge the bytes of any duplicated instructions.

## Scope before code generation

Use [P8 `three`](../ports/plan.md) as parent on both widths, contingent
on qualification. On the H64 P8 profile, rank all executed direct
subroutine calls whose target is inside the same sized function. Exclude
recursive entry points, try local leaves: no stack use, computed targets,
external branches, calls or writes except to registers. The inventory
already shows one such candidate called 1,466,980 times, 1,213,033 for
legality and 253,947 for check. This is a test of the **rewriter and its
contract inference** on a known example, not blind region discovery.

* **Clone**: remove the stack return, preserve the original Boolean
  and its flags at the caller. Keep the original shared version as
  control. Account for replacement branches and branch displacement.
* **Route**: specialize constant terminal answers into their immediate
  consumers. Merge equivalent continuations. Look through the return
  into the caller's register uses to remove the temporary save for
  values only needed by one caller. The full list and exact occupancy
  still govern every check; no king, alignment or history shortcuts.
* **Guard**: separately price an alternative to carrying a new tag
  through the entire maker. Mechanically mine masked equality runs with
  the same target. Enumerate exact subset guards over the tested bits
  to reject common cases before the expensive tests. Keep a fallback
  for all 65,536 move words, even the flags no generator emits. Use
  counts only to weight the choices, never as a validity argument.
* Also test **both** route and guard. Compare these four H64 panels
  by ticks, then installed bytes and name. Advance the best qualifying
  single and a faster combination only if it passes the incremental
  panel gate. Repeat on full, then transfer each qualified choice
  unchanged to H112. Report the clone comparison even if below gate;
  a program win over P8 need not establish a win over simple inlining.

Require checkable control-flow witnesses for the opaque loop and
exit substitutions, exhaustive guard equivalence, verified private
and public interpreter calls with a copy of the parent on the same
disk, P8's propagated-check and dirty-register cases, exact linked
kernels, stock submissions, both capacity checks and [P2
gates](../paths/plan.md). No model credit. Use private builds under
`build/soft/returns`, power-saver, nice 15, shared 100% CPU, 80°C guard.
