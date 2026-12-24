"""S2: move a history write across the gate into the live part of main search.

The low half of the existing argument is an encoding, not a Boolean ABI.
The high half must still carry any excluded move. The only other original
observation of the argument is its truth value. Q does not consume it.
"""
from itertools import product

from player import edit

KINDS = ("root", "real", "null", "exclude")
NEED = (False, True, False, False)
TAGS = (1, 2, 4, 8, 16, 32, 64, 128, 256)
TESTS = {  # register test clocks (not counting branches), C expression, function
    "byte": (4, "(uint8_t)allow_null", lambda x: x & 255),
    "word": (4, "(uint16_t)allow_null", lambda x: x & 65535),
    **{f"bit{n}": (10, f"(allow_null & {1 << n})", lambda x, n=n: x & (1 << n))
       for n in range(9)},
}


def truth(root, real, test, ply):
    """All tests see only the low 16 bits. Exclusion has zero there by construction."""
    return tuple(bool((not ply or i) and TESTS[test][2](v))
                 for i, v in enumerate((root, real, 0, 0)))


def propose():
    # Keeping only the original argument cannot possibly work, regardless
    # of the downstream grammar: the consumer needs different answers for 1.
    conflict = dict(left=["root", 1, False], right=["real", 1, True])
    assert all(truth(1, 1, t, False) != NEED for t in TESTS)
    requests = {"grow": [], "repair": [], "both": []}
    for root, real in product(TAGS, repeat=2):
        for test, ply in product(TESTS, (False, True)):
            # Existing producers + a new consumer, or separate conflicting
            # observations at their producers. Retry both in the hybrid.
            proposal = root, real, test, ply
            if root == real == 1:
                requests["grow"].append(proposal)
            if root != real and not ply:
                requests["repair"].append(proposal)
            requests["both"].append(proposal)

    def rank(code):
        root, real, test, ply = code
        # Prefer fewer tests and fewer edits of the hot recursive calls.
        # TAGS fit a signed immediate. Reprice complete builds on the guest.
        return TESTS[test][0]+4*ply, real != 1, root != 1, root, real, test

    results = {}
    for mode, menu in requests.items():
        solutions = [c for c in menu if truth(*c) == NEED]
        root, real, test, ply = best = min(solutions, key=rank)
        assert real == 1  # current emitter need only change the cold caller
        # Check all excluded moves, including ones whose top bit is set.
        for move in range(1, 65536):
            arg = move << 16
            assert (arg >> 16) == move and not TESTS[test][2](arg)
        for old, new in zip((1, 1, 0), (root, real, 0)):
            assert (new >> 16) == 0 and bool(old) == bool(new)
        guard = ("ply && " if ply else "")+TESTS[test][1]
        results[mode] = dict(tried=len(menu), verified=len(solutions), root=root, real=real,
                             guard=guard, register_test=rank(best)[0])
    return dict(conflict=conflict, kinds=KINDS, require=NEED, results=results)


def install(src, mode):
    plan = propose()["results"][mode]
    search = src/"engine/search.c"
    # Three cases: the caller has already written zero for a null; an
    # exclusion inherits this ply's state; a real child can reconstruct
    # the post-promotion destination from its still-current accumulator.
    edit(search, "sc = via_gate(b, alpha, beta, 0, d, root_chk, 1);",
         f"sc = via_gate(b, alpha, beta, 0, d, root_chk, {plan['root']});")
    edit(search, "static int16_t continuation[2][32768];", """static int16_t continuation[2][32768];
#ifdef SOFT_CHECK
static uint16_t eager_dest[MAX_PLY+2];
static unsigned eager_count, deferred_count, exclusion_count, null_count;
#endif""")
    edit(search, """                g_ctx.move_stack[ply] = m;
#ifdef C3
                corr_push(b, ply);
#endif""", """                g_ctx.move_stack[ply] = m;
#ifdef SOFT_CHECK
                ++eager_count;
                eager_dest[ply+2] = (b->acc->mv_to_pc << 6) | SQ64_TBL[b->acc->mv_to];
#endif""")
    edit(search, "            correction.dest[ply+2] = 0;", """            correction.dest[ply+2] = 0;
#ifdef SOFT_CHECK
            eager_dest[ply+2] = 0;
#endif""")
    edit(search, """    if (in_chk) {
        static_eval = SCORE_NONE;""", f"""    /* C3=3: Q and TT cutoffs do not consume a destination. The
     * dispatcher passes {plan['root']} at root, 1 after a real move, 0 on null;
     * same-ply exclusion passes only the upper half. */
    if ({plan['guard']}) corr_push(b, ply-1);
#ifdef SOFT_CHECK
    if ({plan['guard']}) ++deferred_count;
    if (excl) ++exclusion_count;
    if (!allow_null) ++null_count;
    if (eager_dest[ply+1] != correction.dest[ply+1] ||
        eager_dest[ply] != correction.dest[ply]) abort();
#endif
    if (in_chk) {{
        static_eval = SCORE_NONE;""")
