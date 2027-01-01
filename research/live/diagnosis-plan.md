# Where did the opportunities go?

Development follow-up · after observing switches and before receiving external grades

On 512 development turns, 63 moves changed on replay under the eight-key returned-range intervention, two when the same keys were used in the second half of a doubled search. The unmodified forward control consulted just 1,517 out of 31,889 selected stand-pat keys at 64 slots. Before drawing conclusions about what to buy, distinguish:

1. **The board disappears.** At double work the search visits neither the chosen board nor a transposition with a different halfmove clock.
2. **The job changes.** The board returns but is now a positive-depth decision, or a TT cutoff or heuristic answers the question without using that static score. Check both immediately after the completed attempt and at the original hard stop. Separate exact key matches from halfmove-clock changes. Verify forward overlap against the no-change replay.
3. **The question was detectable too late.** For a single selected occurrence in the previous completed attempt, rerun at its exact request count, change the score there and nowhere else (teacher, plus 48 cp and minus 48 cp). Verify the untouched prefix, board and raw score. Compare the six rules on identical budgets and a single intervention. This measures hindsight sensitivity. Rerunning the entire earlier search is costly; availability will be tested separately.
4. **A simpler cue suffices.** Characterize how often a key in the top eight was already recognizable from the incoming window, position in the iteration or distance to the preceding iteration's score. A non-PV scout need not have the same threshold as its true rivals.

Use the same 512 development histories. Retain both directions of harm in grading. Do not count repeated perturbations, mirrored signs or multiple policies as independent positions.
