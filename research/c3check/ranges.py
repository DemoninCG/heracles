"""Exact-integer checks for the played C3 settings. No lane generation or timing."""
import argparse
import json
import re
import sys
from pathlib import Path
from inputs import HERE, ROOT, ENGINE, F3, NET, LANES, ZRT, OUT, digest, settings

sys.path[:0]=[str(ROOT/"heracles/mac"),str(HERE.parent/"readout")]
import nnue_lanes
import numpy as np
import bounds


def div(n,d):
    """C signed division, including the negative nonmultiples."""
    return (1 if n>=0 else -1)*(abs(n)//d)


def signed_word(x):
    return (x+32768)%65536-32768


def limits(x):
    return [int(np.min(x)),int(np.max(x))]


def search(p):
    assert p["rc"]==p["ph"]==p["frc"]==p["qcorr"]==p["lfl"]==p["zrt"]==1
    assert not any(p[k] for k in ("slot4","wc4","wmaj","wkk","wmat","lph","transfer","sib",
                                     "evh","hnd","refb","ccnt","tthb","capr","probc","dser"))
    weights=[p["wp"],p["wmi"],p["wnp"],p["wnp"],p["wc2"],p["wone"]]
    assert weights==[13,11,13,13,11,8]
    peak=sum(weights)*1024
    changes=[div(x*p["cgain"],256)>>8 for x in range(-peak,peak+1)]
    assert limits(changes)==[-311,310]
    assert all(x<=y for x,y in zip(changes,changes[1:]))
    gain=p["cgain"]
    # Fusing the divide and the shift changes negative near-boundary scores.
    fused=sum((x*gain>>16)!=a for x,a in zip(range(-peak,peak+1),changes))
    # The three examples are cell configurations, not claims of simultaneous
    # reachability. Search instrumentation independently tracks actual values.
    same=500*sum(weights)
    assert (div(same*gain,256)>>8)==151
    factors=[150,186,140]
    q=p["cclamp"]
    bonuses=[div(q*m,128) for m in factors]
    assert bonuses==[346,430,323]
    for b in range(-430,431):
        old=np.arange(-1024,1025,dtype=np.int64)
        new=old+b-((old*abs(b))>>10)
        assert new.min()>=-1024 and new.max()<=1024 and (np.diff(new)>=0).all()
    # Depth cannot grow by more than two per ply (double singular + check).
    # Same-ply exclusion halves depth; ply 63 returns before extensions.
    max_depth=63+1+2*62
    hb=np.minimum(p["hbm"]*np.arange(max_depth+1,dtype=np.int64)**2,p["hbx"])
    malus=hb*p["malus"]//4
    cb=malus*p["contb"]//4
    assert (hb.max(),malus.max(),cb.max())==(1459,2188,3829)
    assert cb.max()*8==30632
    assert (hb[7:]==1459).all()
    smax=8000*(p["butter"]+2)+8000*p["phw"]//4
    divisor=p["hdiv"]-1+1
    assert smax==32000 and divisor==6
    quiet=[div(i,divisor) for i in range(-smax,smax+1)]
    assert limits(quiet)==[-5333,5333]
    log=list(map(int,re.findall(r"\d+",F3.read_text().split("log256[] = {")[1].split("};")[0])))
    assert len(log)==64 and max(log)==1061
    lmr=[(p["lmrb"]+a*b//p["lmrd"])>>8 for a in log for b in log]
    assert max(lmr)<128
    rfp=[d*p["rfp"]-d*(d-1)//2*p["rfpc"] for d in range(1,7)]
    assert all(0<=m-p["rfpi"]<=m<=32767 for m in rfp)
    assert max_depth*(max_depth-1)//2*p["rfpc"]>32767
    out=dict(weights=weights,weighted_peak=peak,scaled_product=peak*gain,
             scaled_peak=div(peak*gain,256),change=limits(changes),fused_mismatches=fused,
             all_500=[div(x*gain,256)>>8 for x in (same,signed_word(same))],
             learning_products=[q*m for m in factors],bonuses=bonuses,
             learn_error_limit=2*(28872-1),learn_product_limit=2*28871*(max_depth+1)*p["cstep"],
             correction_decay_max=1024*max(bonuses),depth_limit=max_depth,
             history_preclamp=p["hbm"]*max_depth**2,history_decay_max=8000*int(cb.max()),
             quiet_num=smax,quiet=limits(quiet),lmr_log=max(log)**2,lmr_base=limits(lmr),
             lmr_hist_raw=8000*p["lmrh"],lmr_hist_blended=max(quiet)*p["lmrh"],
             rfp=rfp,improving=[m-p["rfpi"] for m in rfp])
    print(json.dumps(out,indent=1),flush=True)
    return out


def network(header,lanes,correction):
    net=nnue_lanes.Network(header)
    assert net.curves
    q=np.arange(128,dtype=np.int64)
    terms=[net.w1[...,None]*q*q,net.u1[...,None]*128*q,net.h1[...,None]*np.maximum(q-64,0)**2]
    numerator=sum(terms)
    assert sum(np.abs(t) for t in terms).max()+8192<2**31
    lut=np.sign(numerator)*((np.abs(numerator)+8192)>>14)
    assert np.array_equal(net.cost,np.stack([-lut.min(axis=2),lut.max(axis=2)]).reshape(32,112).T)
    lo,hi,folds=nnue_lanes.verify(net,lanes.read_text(encoding="utf8"))
    # Accumulator on the host uses 4x values. The Mac packs 4x/8x in a
    # different order; verify() checks this actual schedule's shifted lanes.
    host=[int(net.lo.min()*4),int(net.hi.max()*4)]
    assert host[0]>=-32767 and host[1]<=32767
    phase=list(map(int,re.findall(r"\d+",(ENGINE/"nnue.c").read_text().split("NNUE_PHASE_BKT[25] = {")[1].split("};")[0])))
    assert [max(i for i,v in enumerate(phase) if v==k) for k in range(8)]==[0,3,6,9,12,15,19,24]
    assert list(bounds.MAX_PHASE)==[0,3,6,9,12,15,19,96]
    assert re.search(r"PHASE_WT\[8\] = \{ 0, 0, 1, 1, 2, 4, 0, 0 \}",(ENGINE/"board.c").read_text())
    _,mat,material_phase=bounds.materials()
    assert mat.max()==11247 and material_phase.max()==44
    static=bounds.score_bounds(net,net.b1,lut)
    zrt=ZRT.read_text().split("ZRT14_W[8][14] = {")[1].split("};")[0]
    w=np.array(list(map(int,re.findall(r"-?\d+",zrt)))).reshape(8,14)
    # Each side has <=15 non-king targets and <=10 knights each with <=8 edges.
    # Attacks by one side have a common sign; there cannot be two additive
    # groups of the same sign from opposing sides.
    assert (w[:,[0,1,2,3,8,9,10]]>=0).all() and (w[:,[4,5,6,7,11,12,13]]<=0).all()
    zrt_peak=15*np.abs(w[:,:8]).max(axis=1)+80*np.abs(w[:,8:]).max(axis=1)
    assert zrt_peak.max()<32768
    z=np.minimum(320,zrt_peak)
    # If ZRT raises our score, a non-pawn on the opposing side must
    # be a victim (at least a knight, worth 338). This more than pays
    # for the +320 clamp. The argument is symmetric on a negative result.
    # Use the better of this independent bound and the material-specific
    # score proof with a separate ZRT allowance.
    rows=[]
    for i,(a,b) in enumerate(static):
        heads=lut[2*i:2*i+2]
        acc=[int(net.b1[i]+f(heads,axis=2).sum()) for f in (np.min,np.max)]
        assert min(acc)>-2**31 and max(acc)<2**31
        skip=int(mat[material_phase<=bounds.MAX_PHASE[i]].max())
        raw=[max(a-int(z[i]),(acc[0]>>4)-skip),
             min(b+int(z[i]),(acc[1]>>4)+skip)]
        final=[raw[j]+correction[j] for j in (0,1)]
        rows.append(dict(bucket=i,wide_sum=acc,network=static[i],zrt=int(z[i]),cached=raw,corrected=final))
        print(rows[-1],flush=True)
    data=dict(network=digest(header),lanes=digest(lanes),host_activation=host,
              mac_activation=[lo,hi],folds=folds,curve_terms=[limits(t) for t in terms],
              numerator=limits(numerator),lut=limits(lut),zrt_before_clamp=zrt_peak.tolist(),rows=rows)
    print({k:v for k,v in data.items() if k!="rows"})
    assert all(min(r["cached"])>=-32768 and max(r["cached"])<=32767 for r in rows)
    assert all(max(map(abs,r["corrected"]))<28872 for r in rows), "need tighter bound or preserve mate clamp"
    return data


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--model",type=Path,help="alternate *.nnue_data_v33.h with matching lane header")
    opt=parser.parse_args()
    assert __debug__
    h=opt.model or NET
    l=h.with_name(h.name.removesuffix(".nnue_data_v33.h")+".nnue_lanes.h") if opt.model else LANES
    result=search(settings())
    result["evaluation"]=network(h,l,result["change"])
    OUT.mkdir(exist_ok=True)
    (OUT/(h.stem+".json")).write_text(json.dumps(result,indent=2))
