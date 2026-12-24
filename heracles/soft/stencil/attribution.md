# P19b · Check the price of the emitted program

The development objective prices ordered directions independently.
Can that model predict **executions and clocks per emitted instruction**
on the real linked player? Use the three H64 implementations from
[P19](plan.md) and their frozen traffic. No new candidates or gate
decisions. Use P6's private execution counters on the *actual*
production disks. Do not use its prices for promotion. Compare per
subset and in aggregate, including zeros on unused instructions.

* Take the 68000 words from P19's independent encoding. Trace each
  direction as a small state machine over the portable first-contact
  rows. Predict instruction counts and branch outcomes. Charge the
  simple 68000 prices independently of `lower19.price`. A shortcut
  that reuses eager prices at deferred hits must disagree somewhere.
* Check those predictions against the counters. Include dispatch,
  widened and outer branches, setup and all direction bodies in the
  aggregate forecast. Check all engine clocks outside the cut against
  each other. Report residuals against both the clock model and the
  stock tick differences. If exact, quantify how much implementation
  and search contribute *inside this cut* at every feasible budget
  of the chosen grammar. Distinguish modeled variants from actual
  linked and timed players.
* No further width selection. Use the same shared guard (60% worker,
  100% shared, pause at 80°C), power-saver, nice 15 and private output.
