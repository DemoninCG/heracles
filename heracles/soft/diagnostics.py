"""Replay S1's Q eviction in context and check how concentrated the result is."""
import gzip
import numpy as np

import policy
from player import load


def analyze(folder):
    screen = load(folder/"policy.json")
    program = screen["rules"]["full"]["rule"]
    raw, corrected = np.indices((26, 26))
    bins = dict(raw=raw, corrected=corrected)
    visits = gzip.decompress((folder/"visits.gz").read_bytes())
    rows = np.frombuffer(visits, dtype="<u4").reshape(64, 26, 26, 3)

    def counts(rule):
        return rows[:, policy.observations(rule, bins)].sum(axis=1, dtype=np.int64)

    def fit(rule):
        return policy.metrics(counts(rule)[:32].sum(axis=0))

    # One frozen context. Replacing the corrected leaf by a raw predicate
    # is well defined, and simplifies to a single raw threshold.
    assert program[0] == "or" and program[2][0] == "and"
    high, low, discarded = program[1], program[2][1], program[2][2]
    assert high[0] == low[0] == "raw" and discarded[0] == "corrected"
    local = fit(discarded)
    replacements = []
    for margin in range(0, 97, 4):
        rival = ("raw", margin)
        alone = fit(rival)
        if alone["loss"] <= local["loss"] and alone["skips"] >= local["skips"] and (
                alone["loss"] < local["loss"] or alone["skips"] > local["skips"]):
            joined = ("or", high, ("and", low, rival))
            simple = ("raw", min(high[1], max(low[1], margin)))
            assert np.array_equal(policy.observations(simple, bins), policy.observations(joined, bins))
            replacements.append(dict(rule=rival, fit=alone, joined=fit(joined)))
    assert replacements and all(r["joined"]["loss"] > fit(program)["loss"] or
                                r["joined"]["skips"] < fit(policy.BASE)["skips"] for r in replacements)
    changes = (counts(program)-counts(policy.BASE))[32:]
    loss = changes[:, 1]+9*changes[:, 2]
    return dict(discarded=discarded, fit=local, replacements=replacements,
                check=dict(openings=len(loss), lower_loss=int((loss < 0).sum()),
                           higher_loss=int((loss > 0).sum()), more_skips=int((changes[:, 0] > 0).sum()),
                           lower_severe=int((changes[:, 2] < 0).sum()),
                           higher_severe=int((changes[:, 2] > 0).sum()),
                           deltas=changes.tolist()))
