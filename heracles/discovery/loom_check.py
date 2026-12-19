"""D36. Independent empty-board geometry and full signed-directory simulation."""
from collections import Counter
import gzip
import hashlib

import numpy as np

from edge_data import HOME, PILOT, SUITES, audit, digest, domain, load
from integer import arrays, decode

SQUARES = [16*r+f for r in range(8) for f in range(8)]
PIECES = [c+t for c in (0,8) for t in range(1,7)]


def geometry():
    ok = np.zeros((16,128,128),bool)
    promo = np.zeros_like(ok)
    for p in PIECES:
        for f in SQUARES:
            for t in SQUARES:
                if t==f:
                    continue
                a,b = f//16,t//16
                x,y = abs((f&7)-(t&7)),abs(a-b)
                straight,diagonal = not (x and y),x==y
                if p%8==1:
                    step = (b-a) if p<8 else (a-b)
                    if a in (0,7):
                        continue
                    if x<=1 and step==1:
                        (promo if b in (0,7) else ok)[p,f,t] = True
                    if not x and step==2 and a==(1 if p<8 else 6):
                        ok[p,f,t] = True
                else:
                    ok[p,f,t] = {2:x*y==2,3:diagonal,4:straight,
                                 5:straight or diagonal,6:max(x,y)==1}[p%8]
    assert np.array_equal(ok,domain()) and promo.sum()==44 and not (ok&promo).any()
    return ok,promo


def weights():
    d = load(PILOT/"joint/J.json")
    a = load(PILOT/"joint/J-audit.json")
    assert a["build"]==digest(PILOT/"joint/J.json") and d["slot"]=="J"
    for f in ("engine/nnue_data.h","trials/integer.py","trials/golden/AD.json"):
        assert digest(HOME/f)==a["files"][f]
    nn = arrays((HOME/"engine/nnue_data.h").read_text())
    nn.update({k:np.array(v) for k,v in load(HOME/"trials/golden/AD.json").items()})
    w = decode(nn)[:,d["columns"]]
    packed = (4*w[:,::2]+262144*w[:,1::2]).astype(">u4")
    old = a["boot"]["edge"]
    assert hashlib.sha256(packed.tobytes()).hexdigest()==old["weights"]
    return packed,old


def verify(layout):
    w,old = weights()
    ok,promo = geometry()
    width,offsets = layout["width"],layout["offsets"]
    assert len(offsets)==384 and min(offsets)==-1 and max(offsets)+120==width
    # Cell -128 begins a separate 128-long zero row; cell 0 starts
    # White. A signed 1-based vector ID models a signed pointer.
    plane = [0]*(2*width+128)
    owners = {}
    ptr = np.zeros(ok.shape,dtype=np.int32)
    starts,bad,examples = {},{},{}
    vectors = []
    for pi,p in enumerate(PIECES):
        for fi,f in enumerate(SQUARES):
            idx = (pi%6)*64
            off = offsets[idx+(fi if p<8 else 63-fi)]
            assert (off>=0)==bool(ok[p,f].any())
            start = (-128 if off<0 else off if p<8 else 2*width-120-off)
            starts[p,f] = start
            assert start==-128 or (0<=start and start+119<2*width)
            for ti,t in enumerate(SQUARES):
                if not ok[p,f,t]:
                    continue
                key = [p,f,t]
                cell = start+t
                assert cell>=0 and cell not in owners
                owners[cell] = key
                if p>=8:
                    assert owners[2*width-1-cell]==[p-8,119-f,119-t]
                    # Broken alternative: reflect offsets but not origins.
                    wrong = offsets[idx+fi]
                    if wrong>=0:
                        j = 2*width-120-wrong+t
                        if j in bad:
                            examples.setdefault("origin",dict(cell=j,first=bad[j],second=key))
                        bad[j] = key
                if p%8!=1 and f>t:
                    tag = -plane[128+starts[p,t]+f]
                    assert tag<0
                else:
                    a,b = pi*64+fi,pi*64+ti
                    vectors.append((a,b,(w[b]-w[a]).astype(">u4").tobytes()))
                    tag = len(vectors)
                plane[128+cell] = tag
    assert len(vectors)==3904 and len(owners)==2*layout["live"]==7572
    h = hashlib.sha256()
    for pi,p in enumerate(PIECES):
        for fi,f in enumerate(SQUARES):
            for ti,t in enumerate(SQUARES):
                tag = plane[128+starts[p,f]+t]
                ptr[p,f,t] = tag
                if promo[p,f,t]:
                    assert not tag and starts[p,f]==-128
                    if t in owners:
                        examples.setdefault("promotion",dict(cell=t,first=owners[t],second=[p,f,t]))
                if not ok[p,f,t]:
                    continue
                reverse = p%8!=1 and f>t
                assert tag and (tag<0)==reverse
                a,b,payload = vectors[abs(tag)-1]
                assert ((b,a) if reverse else (a,b))==(pi*64+fi,pi*64+ti)
                h.update(bytes([p,f,t,reverse])+payload)
    assert len(examples)==2 and h.hexdigest()==old["edges"]
    assert int((ptr[ok]<0).sum())==old["uses"]["minus"]==3668
    # Both independent mirror bits and view colors. Capture and EP use
    # the unaffected direct victim table. Every promoted type must miss.
    pairs = Counter()
    for p,f,t in zip(*np.nonzero(ok|promo)):
        mult = 1 if p%8==1 else 2
        if promo[p,f,t]:
            mult = 4
        elif p%8==1 and (f&7)!=(t&7) and f//16==(4 if p<8 else 3):
            mult += 1
        for wx in (0,7):
            for bx in (112,119):
                sig = ""
                for c,z in ((p,wx),(p^8,bx)):
                    i,j = f^z,t^z
                    tag = ptr[c,i,j]
                    assert (tag==0)==promo[p,f,t]
                    assert (tag<0)==(p%8!=1 and i>j)
                    sig += "0" if not tag else "-" if tag<0 else "+"
                pairs[sig] += mult
    assert sum(pairs.values())==60448 and pairs["00"]==704
    totals = audit()["totals"]
    traffic = {}
    for name in SUITES:
        raw = gzip.decompress((PILOT/"edges"/(name+".gz")).read_bytes())
        v = np.frombuffer(raw,"<u4").reshape(ok.shape)
        assert not v[~(ok|promo)].any()
        r = totals[name]
        minus = int(v[ptr<0].sum())
        assert minus==2*r["--"]+r["+-"]+r["-+"]
        misses = int(v[ptr==0].sum())
        assert misses==2*r["promotions"]
        traffic[name] = dict(plus=int(v[ptr>0].sum()),minus=minus,miss=misses)
        assert sum(traffic[name].values())==int(v.sum())
    return dict(vectors=len(vectors),uses=len(owners),edges=h.hexdigest(),pairs=dict(pairs),
                aliases_off_domain=int(np.count_nonzero(ptr[~ok])),bad_examples=examples,
                traffic=traffic,offset_bytes=2*len(offsets),table_bytes=8*width)
