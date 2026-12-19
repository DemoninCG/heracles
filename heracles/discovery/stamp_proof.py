"""D55. Exhaust selection in the finite quotient; check the numeric predicates separately."""
from itertools import product


def choose(bucket,key,move,limit,fast):
    # In this quotient a nonzero tag is 1 (current) or 5 (old).
    # A vacant way has no move and zero depth even when its key matches.
    a,b = bucket
    if fast:
        i = 0 if key==a[0] else 1 if key==b[0] else None
        if i is None:
            if not a[1] or not b[1]:
                return int(bool(a[1])),False,move
            x,y = a[1]<4,b[1]<4
            return int(x if x!=y else a[2]>b[2]),False,move
        _,tag,depth,old = bucket[i]
        return i,tag<4 and depth>limit,move or old
    for i,(k,tag,depth,old) in enumerate(bucket):
        if tag&3 and k==key:
            return i,(tag>>2)==0 and depth>limit,old if not move else move
    # Vacant before expired before current, then shallower; min keeps ties.
    i = min(range(2),key=lambda j:((0 if not bucket[j][1]&3 else
                                    1 if bucket[j][1]>>2 else 2),bucket[j][2]))
    return i,False,move


def theorem():
    keys = range(3)
    shapes = {(None,None)}
    empty = (0,0,0,0)
    def domain(key):
        return [empty] if key is None else product([key],(1,5),(0,3),(0,29))
    transitions = false_hits = protected = 0
    todo = list(shapes)
    while todo:
        a,b = todo.pop()
        assert b is None or (a is not None and a!=b)
        for u,v,k,m,d in product(domain(a),domain(b),keys,(0,17),(0,1,2,3,4)):
            bucket = (u,v)
            i,keep,actual = choose(bucket,k,m,d,False)
            assert (i,keep,actual)==choose(bucket,k,m,d,True)
            after = (a,k) if i else (k,b)
            if after not in shapes:
                todo.append(after)
                shapes.add(after)
            transitions+=1
            protected+=keep
            false_hits+=k==bucket[i][0] and not bucket[i][1]
    assert len(shapes)==10 and protected and false_hits
    hole = (empty,(0,1,3,29))
    witness = [list(choose(hole,0,0,0,f)) for f in (False,True)]
    assert witness==[[1,True,29],[0,False,0]]

    tags = depths = mates = 0
    for age,old,flag in product(range(64),range(64),(1,2,3)):
        tag = 4*old+flag
        assert 0<tag<=255 and bool(tag)==bool(tag&3)
        assert ((tag^(4*age))<4)==(old==age)
        tags+=1
    for old,new,flag in product(range(65),range(65),(1,2,3)):
        threshold = new+2*(flag>1)
        assert threshold<128 and (old>threshold)==(new<old if flag==1 else new+2<old)
        depths+=1
    for s,ply in product(range(-32768,32768),(0,62)):
        out = s+ply if s>28872 else s-ply if s< -28872 else s
        pair = 0xa1730000 | (s&65535)
        if (s+28872)&65535>57744:
            pair = (pair&0xffff0000) | ((pair+(-ply if pair&32768 else ply))&65535)
        assert pair==0xa1730000|(out&65535)
        if abs(s)<=30000:
            assert -32768<=out<32768
        mates+=1
    return dict(shapes=len(shapes),transitions=transitions,false_hits=false_hits,protected=protected,
                hole=witness,tags=tags,depths=depths,scores=mates)
