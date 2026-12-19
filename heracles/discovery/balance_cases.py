"""D49. Independent geometric oracle and packed, reproducible guest inputs."""
from collections import Counter
from functools import lru_cache
import hashlib
import random
import struct

VALUES = (0,100,320,330,500,950,20000)
SQUARES = [16*r+f for r in range(8) for f in range(8)]
SEED = 321249


def arithmetic():
    n = stops = equal = 0
    for bit in (0,1):
        for swap in range(20001):
            t = swap+(1-bit)
            for v in VALUES[1:6]:
                new = v-swap
                threshold = (v+1)-t
                assert (new<1-bit)==(threshold<=0) and threshold==new+bit
                assert -32768<=threshold<=32767
                n += 1
                stops += threshold<=0
                equal += new==1-bit
    initial = []
    for a in VALUES[1:]:
        for v in VALUES:
            for m in ((0,-80,-160,-240,-320) if v else (-50,-100,-150,-200)):
                if v>=a:
                    continue
                assert (a+1)-(v+1)+m==a-(v-m)
                initial.append(a-v+m)
    # t=20001 with swap=20000,bit=0 is outside the production domain.
    assert max(initial)==19950 and max(VALUES[1:6])+1<20001
    assert all(v+1<=20001 for v in VALUES[1:])
    for side in (0,1):
        for n_saved in range(1,19):
            scan = side^(n_saved&1)
            for hit in (0,1):
                assert (scan^side^hit)==(1^((n_saved-1+hit)&1))
    return dict(states=n,stops=stops,equality=equal,initial=len(initial),
                maximum=max(initial),parities=72,sentinel=20001)


def sq(name):
    return ord(name[0])-97+16*(int(name[1])-1)


@lru_cache(None)
def ray(s,t,p):
    """None for impossible geometry, otherwise the open interval."""
    x,y = (t&7)-(s&7),(t>>4)-(s>>4)
    a,b = abs(x),abs(y)
    if s==t:
        return None
    k = p&7
    if k==1:
        return () if a==1 and y==(1 if p<8 else -1) else None
    if k==2:
        return () if sorted([a,b])==[1,2] else None
    if k==6:
        return () if max(a,b)==1 else None
    if (a==b and k in (3,5)) or (min(a,b)==0 and k in (4,5)):
        return tuple(range(s+(t-s)//max(a,b),t,(t-s)//max(a,b)))
    return None


def reference(pieces,side,f,t,margin,flags,cap=18,king_first=True):
    board = dict(pieces)
    if flags&2048:
        return 1,"castle",0
    swap = VALUES[board.pop(f)&7]-VALUES[board.get(t,0)&7]+margin
    if swap<=0:
        return 1,"initial",0
    def pick(color):
        attackers = []
        for i,(s,p) in enumerate(pieces):
            if p>>3!=color or s not in board:
                continue
            between = ray(s,t,p)
            if between is not None and not any(q in board for q in between):
                # Pawn precedence: magnitude 17 before 15, either side.
                attackers.append((p&7,-abs(t-s) if p&7==1 else i,s))
        return min(attackers,default=None)
    bit = 1
    for n in range(2,cap+1):
        side ^= 1
        a = pick(side)
        if not a:
            return bit,"absent",n-1
        bit ^= 1
        pt,_,s = a
        del board[s]
        if pt==6 and (n<cap or king_first):
            reply = pick(side^1) is not None
            return bit^reply,("covered" if reply else "bare"),n
        swap = VALUES[pt]-swap
        if swap<bit:
            return bit,"material",n
    return bit,"limit",cap


def patterns():
    def example(text,move,margin,flags=32768):
        pieces = [(sq(p[1:])," PNBRQK".index(p[0].upper())+(8 if p[0].islower() else 0))
                  for p in text.split()]
        return pieces,0,sq(move[:2]),sq(move[2:]),margin,flags
    # SF, Splus, LF, Lplus: check the submitted examples as written.
    for text,move,margin,want in (
        ("Ka1 ke5 Qd1 nd4 Bf6","d1d4",0,1),
        ("Ka1 kh8 Rd1 Pc3 Pe3 pd4 be5 nf5","d1d4",0,0),
        ("Ka1 kh8 Rd1 Pc3 Pe3 pd4 be5 nf5","d1d4",-80,1),
        ("Ka1 kh8 Rd1 pd4 Pc3 rd6 rd8","d1d4",0,1),
        ("Ka1 kh8 Rd1 pd5 Pc4 nf6","d1d5",-80,1),
        ("Ka1 kh8 Rd1 pd5 Pc4 nf6","d1d5",0,0)):
        case = example(text,move,margin)
        assert reference(*case)[0]==want
        yield "authors",case
    for order,want in (("rd5 re4",1),("re4 rd5",0)):
        case = example(f"Ka1 kh8 Bc3 Rd6 Rd7 {order}","c3d4",-50,0)
        assert reference(*case)[0]==want
        yield "tie",case
    knights = "nb3 Nb5 nc2 Nc6 ne2 Ne6 nf3 Nf5"
    rooks = "rd3 Rd2 rd1 Rd5 rd6 Rd7 rd8 Rc4"
    for king in (False,True):
        text = f"Ka1 {'ke4' if king else 'kh8'} Bc3 {knights} {rooks} Rf4"
        case = example(text if king else text+" re4","c3d4",-50,0)
        answer,reason,n = reference(*case)
        assert n==18 and reason==("covered" if king else "limit")
        assert answer!=reference(*case,cap=18 if king else 19,king_first=not king)[0]
        yield "king18" if king else "normal18",case
    for side in (0,1):
        home = side*112
        for flag,target in ((2048,6),(2056,2)):
            yield "castle",([(4,6),(116,14),(home+(7 if target==6 else 0),4+8*side)],
                            side,home+4,home+target,-50,flag)
        for i in range(8):
            start,end = (96+i,64+i) if side else (16+i,48+i)
            yield "double",([(4,6),(116,14),(start,1+8*side)],side,start,end,-50,8)
        for t in SQUARES:
            for s in SQUARES:
                if s==t:
                    continue
                for pt in range(1,7):
                    p = pt+8*(side^1)
                    path = ray(s,t,p)
                    used = {t,s,*(path or ())}
                    f = next(q for q in SQUARES if q not in used and ray(q,t,6)==())
                    pieces = [(f,6+8*side)]
                    if pt!=6:
                        k = next(q for q in SQUARES if q not in used and q!=f and ray(q,t,6) is None)
                        pieces.append((k,6+8*(side^1)))
                    pieces.append((s,p))
                    yield "geometry",(pieces,side,f,t,-50,0)
                    if path:
                        yield "blocked",(pieces+[(path[len(path)//2],2+8*side)],side,f,t,-50,0)
    rng = random.Random(SEED)
    for j in range(8192):
        side = rng.randrange(2)
        squares = rng.sample(SQUARES,32)
        t,f = squares[:2]
        a = rng.randint(2,6) if j%2 else rng.randint(1,6)
        pieces = [(f if a==6 and side==c else squares[2+c],6+8*c) for c in range(2)]
        if a!=6:
            pieces.append((f,a+8*side))
        if j%2:
            pieces.append((t,rng.randint(1,a-1)+8*(side^1)))
            m = rng.choice((0,-80,-160,-240,-320))
        else:
            m = rng.choice((-50,-100,-150,-200))
        # Up to 16 original nonpawns per side, no constraints on pins.
        for i,q in enumerate(squares[4:rng.randint(4,32)]):
            pieces.append((q,8*(i%2)+rng.randint(1,5)))
        yield "mixed",(pieces,side,f,t,m,32768*(j%2))


@lru_cache(None)
def panel():
    groups,totals,depths = Counter(),Counter(),Counter()
    packets = [bytearray()]
    for group,case in patterns():
        pieces,side,f,t,m,flags = case
        assert len(dict(pieces))==len(pieces) and f!=t
        for c in (0,1):
            np = [p&7 for _,p in pieces if p>>3==c and p&7!=1]
            assert 1<=len(np)<=16 and np[0]==6 and np.count(6)==1
        v,reason,depth = reference(*case)
        groups[group] += 1
        totals[reason] += 1
        depths[str(depth)] += 1
        record = struct.pack(">HhBBB",f+(t<<8)+flags,m,side,v,len(pieces))+bytes(x for a in pieces for x in a)
        if len(packets[-1])+len(record)>131072:
            packets.append(bytearray())
        packets[-1].extend(record)
    packets = tuple(map(bytes,packets))
    n = sum(groups.values())
    assert n>=20000 and all(totals[k] for k in ("limit","bare","covered","material","absent"))
    return dict(seed=SEED,count=n,groups=dict(groups),stops=dict(totals),depths=dict(depths),
                packets=[dict(size=len(b),sha=hashlib.sha256(b).hexdigest()) for b in packets]),packets
