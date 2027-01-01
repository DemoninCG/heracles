# How recent mathematical breakthroughs happened

Start with the first example if you feel stuck. It gives a concrete reason to take an ambitious idea seriously, and an equally good reason to be precise when writing down why an attempt failed.

## Find the limit of one approach, then leave it

In eleven dimensions, how many equal spheres can touch a central sphere of the same size without overlapping? [AlphaEvolve (2025)](https://arxiv.org/abs/2506.13131) raised the known lower bound from 592 to 593. In [Chung, Du and Wesley's 2026 study, §6.3](https://arxiv.org/html/2608.23691v2#S6.SS3), research agents proved that one familiar family of constructions could reach at most **582**. They changed constructions and found **604**. The exact maximum is a separate question.

The study also describes agents passing along an overbroad version of the 582 limit. **Keep the assumptions attached to every negative result.** A limit on engines that evaluate each child separately still leaves room for a machine that evaluates a set of children together.

## Borrow the right structure from a distant field

For nearly 80 years, the square grid shaped expectations about how many pairs of points in the plane could be exactly one unit apart. In 2026 [an OpenAI model used algebraic number theory](https://openai.com/index/model-disproves-discrete-geometry-conjecture/) to construct examples that beat the conjectured growth rate by a polynomial factor. [Mathematicians' commentary and proof](https://cdn.openai.com/pdf/74c24085-19b0-4534-9c90-465b8e29ad73/unit-distance-remarks.pdf).

What does a chess position look like to someone who studies scheduling, program synthesis or distributed systems? Pick one field and translate a specific theorem's assumptions into chess. Find the first assumption that fails.

## Study the hardest possible counterexample

[Hong Wang and Joshua Zahl (2025)](https://arxiv.org/abs/2502.17655) proved that a set in three dimensions containing a unit segment in every direction must have full Hausdorff and Minkowski dimension. A key step was showing that a near-worst arrangement of thin tubes would have structure across many scales. [Guth, Wang and Zahl's shorter proof (2026)](https://arxiv.org/abs/2601.14411) makes the reduction easier to study.

What would a position have to look like to force your player to examine every reply? Try to construct it. The constraints you discover may suggest a way to recognize the difficult positions cheaply.

## Make repeated refinement affordable

The Kannan–Lovász–Simonovits conjecture asks whether a geometric bound can hold uniformly as dimension grows. [Song and Zhang (2026)](https://arxiv.org/abs/2610.01447) describe how they used AI to explore arguments and then made the costs of successive refinements decay fast enough to sum to a constant. [Bizeul, Klartag and Lehec](https://arxiv.org/abs/2610.05474) give another proof.

When refining a chess analysis, what work survives from the previous pass? Try to bound the total cost of revisions over a game.

## Make a bold claim independently checkable

In September 2026, OpenAI [announced a proof of finite-time breakdown for three-dimensional Navier–Stokes with smooth forcing](https://openai.com/index/navier-stokes-solution/) and released a [Lean formalization](https://github.com/openai/NavierStokesAndEuler). The forcing assumption matters. The announcement and [Clay's prize process](https://www.claymath.org/millennium-problems/) are separate.

Can you make a chess claim equally specific? A small independent checker that accepts a proof or returns a legal refutation lets the next researcher test a surprising idea immediately.
