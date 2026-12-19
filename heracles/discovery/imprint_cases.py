"""D56. Expected bytes independent of either assembly or host tt_store."""
from collections import Counter
from functools import lru_cache
import hashlib
from itertools import product
import random
import struct

import numpy as np

SEED = 321256
COUNT = 25600
BATCH = 1280


def packed():
    # Sign is immaterial only after checking the low-byte freshness.
    tags = np.array([4*a+f for a,f in product(range(64),(1,2,3))])
    assert np.array_equal((tags[:,None]^tags)<4,tags[:,None]//4==tags//4)
    d = np.arange(65)
    adjusted = d[:,None,None]*256-512*((tags&2)!=0)
    assert adjusted.min()==-512 and adjusted.max()==16384
    incoming = d[:,None]*256+tags
    test = adjusted.astype(np.int16)>incoming.astype(np.int16)
    assert np.array_equal(test,d[:,None,None]>d[:,None]+2*((tags&3)!=1))
    return dict(freshness=tags.size**2,protect=test.size,hits=int(test.sum()))


def resolve(ways,key,age,d,f,m,s,p,c,h,game,start,mask,seen):
    if not mask:
        seen["null"]+=1
        return ways
    live = [i for i,w in enumerate(ways) if w[4]%4]
    matches = [i for i in live if ways[i][0]==key]
    assert len(matches)<=1
    if matches:
        j, = matches
        _,old,_,depth,tag,_ = ways[j]
        seen[f"hit{j}"]+=1
        if not m and old:
            m = old
            seen["carry"]+=1
        if tag//4==age and (depth>d if f==1 else depth>d+2):
            seen["protect"]+=1
            ways[j] = (key,m,*ways[j][2:])
            return ways
    elif len(live)<2:
        j = len(live)
        seen["vacant_zero" if key==0 else "vacant"]+=1
    else:
        rank = [(int(tag//4==age),depth,i) for i,(_,_,_,depth,tag,_) in enumerate(ways)]
        if rank[0][:2]==rank[1][:2]:
            seen["tie"]+=1
        j = min(rank)[2]
        seen[f"victim{j}"]+=1
    if abs(s)>28872:
        seen["mate"]+=1
        s+=p if s>0 else -p
    if not h and c>0xf001:
        c = 0xf001
    if start>game:
        c = 0xf200+h
    if mask!=65535 or h>=100:
        c = 0xffff
    seen["proof_"+("dirty" if c==65535 else "pass" if start>game else "reset" if c==0xf001 else "normal")]+=1
    ways[j] = (key,m,s,d,age*4+f,c)
    return ways


def record(r,i,seen):
    mask = r.choice([0,1023,4095,8191,16383,32767]) if i%5==0 else 65535
    ix = r.choice([0,1,32767,32768,65534,65535,r.getrandbits(16)])
    k = r.choice([0,1,0xffffffff,0xffff0000,0x0000ffff,r.getrandbits(32)])
    a = r.randrange(64)
    d = r.choice([0,1,2,3,62,63,64,r.randrange(65)])
    f = r.randint(1,3 if d else 2)
    m = r.choice([0,0,r.randint(1,65535)])
    s = r.choice([-30000,-28873,-28872,-1,0,1,28872,28873,30000,r.randint(-30000,30000)])
    ply = r.choice([0,1,62,r.randrange(63)])
    c = r.choice([0,0x1111,0xf000,0xf001,0xf002,0xf104,0xf2ff,0xffff,r.getrandbits(16)])
    h = r.choice([0,0,1,99,100,255])
    game = r.choice([0,1,511,512,32767,32768,65534])
    start = r.choice([0,game,game+1])
    n,hit = r.choice([(0,-1),(1,0),(1,-1),(2,0),(2,1),(2,-1),(2,-1)])
    ways = [(0,)*6]*2
    for j in range(n):
        key = k if j==hit else k^(1<<(16*j))
        old = r.choice([a,0,63,(a-1)%64,a])
        depth = r.choice([0,d,min(d+1,64),min(d+2,64),min(d+3,64),64])
        flag = r.randint(1,3 if depth else 2)
        ways[j] = (key,r.getrandbits(16),r.randint(-30000,30000),depth,4*old+flag,r.getrandbits(16))
    expected = resolve(ways.copy(),k,a,d,f,m,s,ply,c,h,game,start,mask,seen)
    header = struct.pack(">13H",k>>16,ix,k&65535,mask,m,s&65535,256*d+f,ply,c,h,game,start,a)
    seen[f"mask{mask}"]+=1
    seen["wrap"]+=a==0
    return header+b"".join(struct.pack(">IHhBBH",*w) for w in ways+expected)


@lru_cache(maxsize=1)
def panel():
    rng = random.Random(SEED)
    seen = Counter()
    raw = b"".join(record(rng,i,seen) for i in range(COUNT))
    assert len(raw)==74*COUNT and not COUNT%BATCH
    assert all(seen[k]>0 for k in ("null","vacant_zero","protect","hit0","hit1","tie","carry",
                                   "victim0","victim1","wrap","mate","proof_pass","proof_dirty",
                                   "proof_normal","proof_reset"))
    size = 74*BATCH
    return (dict(seed=SEED,count=COUNT,sha=hashlib.sha256(raw).hexdigest(),seen=dict(seen)),
            [raw[i:i+size] for i in range(0,len(raw),size)])
