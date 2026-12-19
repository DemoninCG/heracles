"""Public rehearsal menus. Keep the curator observations off the request until bought.

Each item is (proposal, evidence from one desk check, disposition). 'open'
means untested, NOT inferior; 'witness' denotes the prechosen historical path.
"""

GOALS = {
    "A": "Improve deployed scorer fidelity to its fixed float model on a base 68000. "
         "No retraining; keep search time about flat and fit 15 KiB spare disk. "
         "48 units/view, 2 views, squared activation, 8 phase buckets.",
    "B": "Reduce total search time at identical decisions and counts on a base 68000. "
         "Move application must preserve legality, check, list order, history and undo. "
         "68000 helper calls can clobber D0-D2 and A0-A1."
}

SLATES = {
    "A-region": [
        ("Accumulator update (7.95% PC): replace sums by clipped running totals.",
         "With clip at 63, 70 then -10 gives 60, but clipping at each step gives 53. No recovery data.", "broken"),
        ("Final bias and rounding (11.22% readout): tune the last rounding rule.",
         "Arithmetic shift rounds negative totals down. A half-unit correction is feasible; error benefit unknown.", "open"),
        ("Input export and boot representation: change the grid used before addition, then adapt the readout.",
         "736x48 active weights occupy 25,678 compressed bytes. A finer grid with byte codes can fit; check the indexed loads.", "witness"),
        ("Endgame scaling: change the factor applied after scoring.",
         "The comparison endpoint is before endgame scaling. This has zero effect on that endpoint.", "broken"),
    ],
    "A-plan": [
        ("Double the 64 levels in consecutive rows of signed words; adjust just the cap, step and shared base.",
         "Origins 256 bytes apart cannot share a signed d8 base with the same unscaled index convention.", "broken"),
        ("Wider rows with a separate pointer advance per lane; next let both lanes share a level stride, changing producers too.",
         "Two indexed loads can use the same base at offsets 4q and 4r+2. All 256 word starts are distinct and even; rescale both weights and bias.", "witness"),
        ("Use a 128-level grid, four-byte index units for weights, and reuse existing doubled biases.",
         "A bias of one and zero active feature sum gives byte offset two rather than four. No correction in this plan.", "broken"),
        ("Keep 64 levels and optimize input rounding per feature via offline reconstruction error.",
         "No extra runtime lookup required; aggregate error under correlations between features is unmeasured.", "open"),
    ],
    "B-region": [
        ("Alpha-beta (23.79% PC): prune an extra late quiet when history is weak.",
         "This deletes a legal child and changes counted work. No certificate of equivalence.", "broken"),
        ("Neural readout (11.15% PC): reverse one hot branch and place a rare path out of line.",
         "Branch changes preserve arithmetic if short displacements fit. No path frequencies measured here.", "open"),
        ("Attack scan (6.00% PC): only test whether the moved piece attacks the opposing king.",
         "Uncover a rook by moving a blocker. A discovered check would be reported as quiet.", "broken"),
        ("Move application and undo (15.79% PC combined): inspect saved fields and downstream tests together.",
         "All three search paths recompute child check immediately on legal moves. The called routine already decodes the move and has the board.", "witness"),
    ],
    "B-plan": [
        ("Return legality and child check together. Reuse decoded fields after the own-king filter and keep a boolean entry for other callers.",
         "The filter overwrites from and to on some paths. Recover from the preserved move, read the final piece, handle special moves and keep the full scan on possible hits.", "witness"),
        ("Place the running hash in D1:D2 through promotion and castling calls, write once on success.",
         "Those C helpers modify the board key and can overwrite both registers. A quiet promotion loses a key delta.", "broken"),
        ("Reorder the undo record, copying the same fields in fewer grouped moves.",
         "18 state bytes are already grouped as four longs plus a word. Savings require a verified new layout; unknown.", "open"),
        ("Drop capture-list restoration indices by appending the captured piece on rollback.",
         "Removing the first of three entries swaps in the last; appending changes the order and can break move ties.", "broken"),
    ]
}
