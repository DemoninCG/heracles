"""Finite optimizers for the R10 signed loss tables. All sums in 1/4096 units."""
from itertools import combinations, combinations_with_replacement

import numpy as np

UNIT=4096
TAX=UNIT//8


def lattice():
    # R>0, R>1 and R>2 form a descending chain of upper sets. Every
    # upper set is described by its four nonincreasing left boundaries.
    steps=np.array(list(combinations_with_replacement(range(5),4)))[:,::-1]
    sets=(np.arange(4)>=steps[:,:,None]).reshape(-1,16).astype(np.int64)
    includes=(steps[:,None,:]<=steps).all(2)
    chains=np.argwhere(includes[:,:,None]&includes[None,:,:])
    ranks=sets[chains].sum(1)
    idx=np.lexsort(ranks.T[::-1])
    assert (len(sets),len(idx))==(70,24696)
    return sets,chains[idx],ranks[idx]


SETS,CHAINS,RANKS=lattice()
VECTORS=(np.arange(16)[:,None]>>np.arange(4))&1
BOOKS=np.array([(0,*v) for v in combinations(range(1,16),3)])


def numerical(values,rank=None):
    """Exact over all isotone 4x4 ranks, or refit thresholds of a frozen rank."""
    v=values.reshape(16 if rank is None else len(rank),-1)
    optimize=rank is None
    if rank is None:
        score=np.maximum(0,SETS@v)
        # No need to materialize a 24,696 x 4 x 16 x 16 truth table.
        a,b,c=CHAINS.T
        total=np.maximum(np.maximum(score[a],score[b]),score[c]).sum(1)
        i=total.argmax()
        rank=RANKS[i].tolist()
    gains=(np.arange(3,-1,-1)[:,None]<rank)@v
    threshold=3-gains.argmax(0)
    best=int(gains.max(0).sum())
    if optimize:
        assert best==total[i]
    return dict(rank=rank,threshold=threshold.tolist(),objective=best)


def exact(matrix):
    """Factor the actual Boolean response if nested; else exhibit a 2x2 obstruction."""
    sets=[set(np.flatnonzero(row).tolist()) for row in matrix]
    for i,x in enumerate(sets):
        for j,y in enumerate(sets[:i]):
            if x-y and y-x:
                return dict(cross=[i,j,min(x-y),min(y-x)])
    levels=sorted(set(map(frozenset,sets)),key=len)
    ranks=[levels.index(x) for x in sets]
    thresholds=[sum(c not in v for v in levels)-1 for c in range(matrix.shape[1])]
    assert np.array_equal(np.greater.outer(ranks,thresholds),matrix)
    return dict(rank=ranks,threshold=thresholds)


def general(values):
    gains=values.reshape(16,4)@VECTORS.T
    pool=gains.T[BOOKS]
    i=pool.max(1).sum(1).argmax()
    inner=pool[i].argmax(0)
    outer=VECTORS[BOOKS[i]]
    return dict(inner=inner.tolist(),outer=outer.ravel().tolist(),
                objective=int(pool[i].max(0).sum()),factor=exact(outer[inner]))


def table(p):
    if "rank" in p:
        return np.greater.outer(p["rank"],p["threshold"]).astype(int).ravel()
    r=np.array(p["outer"])
    return r.reshape(4,4)[p["inner"]].ravel() if "inner" in p else r
