"""Effect sizes vs no swap, horizon re-pricing, and concrete R11 witnesses."""
import sys

import chess
import chess.pgn
import numpy as np
from scipy.stats import t

from base import OUT, ROOT, digest, lab, load, save
from synthesize import Data, MODEL


def interval(values,pairs):
    x=np.array(values)
    g=len(set(pairs))
    mu=x.mean()
    residual=np.bincount(pairs,weights=x-mu)
    se=np.linalg.norm(residual)*np.sqrt(g/(g-1))/len(x)
    r=t.ppf(.975,g-1)*se
    return [float(v) for v in (mu,mu-r,mu+r)]


def profile(split):
    b=Data(split)
    d=load(OUT/f"{split}.json.gz")
    programs=load(MODEL)["menu"]
    result={}
    net=b.correct.astype(int)-b.wrong
    earlier=b.got*np.sign(b.a[3]-b.b[3])
    for k,p in programs.items():
        m=b.action(p)
        result[k]={a:interval(m*x,b.pair) for a,x in dict(pay=b.pay,work=b.saved,
                      normalized=b.pay-net,net=net,earlier=earlier).items()}
    info=dict(**d["meta"],warm=d["warm"],seconds=d["seconds"],
              over=int((b.e[2]+b.b[2]>=16384).sum()),source=digest(OUT/f"{split}.json.gz"))
    scores=load(OUT/f"{split}-scores.json")["stats"]
    for k in programs:
        assert abs(result[k]["pay"][0]-scores[k]["pay"])<1e-12
    print(split,info,result["always"])
    return dict(info=info,vsX=result)


def uci(m):
    def sq(x):
        return (x&7)+8*((x>>4)&7)
    assert m and not (m&0x8080)
    return chess.Move(sq(m),sq(m>>8)).uci()


def reprice(split):
    """On disagreement events only, replace the referee verdict, no refitting."""
    b=Data(split)
    pos={(tuple(key),int(e[0])):j for j,(key,e) in enumerate(zip(b.keys,b.e.T))}
    assert len(pos)==len(b.keys)
    newer=load(OUT/f"follow-{split}.json.gz")
    assert digest(OUT/f"{split}.json.gz")==newer["source"]
    margin=np.zeros((6,len(b.pay)),int)
    for i,leg,j,pairs,new in newer["rows"]:
        readings={v[0]:v for v in new[5:]}
        for x,y in pairs:
            r=readings[x]
            col=pos[(i,leg,j),r[1]]
            beta=b.e[8,col]
            margin[:,col]=[1 if (v[1]>=beta)==(b.b[1,col]>=beta) else -1 for v in r[4:10]]
    assert np.array_equal(margin[0],b.correct.astype(int)-b.wrong)
    programs=load(MODEL)["menu"]
    out={}
    for k,p in programs.items():
        m=b.action(p)
        net=(margin*m).sum(1)
        raw=(b.saved/(b.a[2]+b.b[2]+8))*m
        out[k]=dict(net=net.tolist(),pay=[interval(raw+u*m,b.pair) for u in margin])
    print(split,out["always"])
    return dict(source=digest(OUT/f"follow-{split}.json.gz"),scores=out)


def witnesses():
    split="check"
    old={tuple(r[:3]):r[6] for r in load(OUT/f"{split}.json.gz")["rows"]}
    histories={tuple(r[:3]):r[3] for r in load(lab.DATA/f"{split}.json.gz")}
    choices={k:[] for k in ("recovered","suppressed","reversed")}
    for i,leg,j,pairs,new in load(OUT/f"follow-{split}.json.gz")["rows"]:
        key=i,leg,j
        data={v[0]:v for v in new[5:]}
        for x,y in pairs:
            r=data[x]
            e,_,a,b,ref=old[key][x]
            verdicts=[v[1]>=e[8] for v in r[4:10]]
            if "0000" in r[13]:
                continue
            board=chess.Board(r[12])
            moves=[uci(m) for m in e[17:19]]
            if any(chess.Move.from_uci(m) not in board.legal_moves for m in moves):
                continue
            if all(verdicts):
                name="recovered" if b[1]>=e[8] else "suppressed"
            elif all(verdicts[:2]) and not any(verdicts[-2:]):
                name="reversed"
            else:
                continue
            direct=(b[0]==e[18] and a[5]==0) if b[1]>=e[8] else (a[0]==e[17] and b[4]==0)
            changed=r[10][0]!=new[0][0]
            rank=(changed,direct,e[7],abs(a[1]-b[1]))
            choices[name].append((rank,dict(key=list(key),index=x,history=histories[key],
                      path=r[13],fen=r[12],moves=moves,normal=a,swap=b,verdicts=verdicts,
                      base=new[0],isolated=r[10],always=new[3],joint=new[4],event=e)))
    games=[]
    log={}
    for name,options in choices.items():
        _,info=max(options,key=lambda v:v[0])
        e=info["event"]
        board=chess.Board()
        for m in info["history"].split():
            board.push_uci(m)
        g=chess.pgn.Game()
        g.setup(board)
        g.headers["Event"]=f"R11 {name} cutoff"
        g.headers["Date"]="2026.12.18"
        g.headers["Round"]="/".join(map(str,info["key"]))+f'/{info["index"]}'
        g.headers["White"]=g.headers["Black"]="X01 analysis"
        root=f'X01 {info["base"][0]}, this swap alone {info["isolated"][0]}, all swaps {info["always"][0]}, learned order {info["joint"][0]}.'
        g.comment=root+" The line leads to an internal search decision."
        info["line"]=board.variation_san([chess.Move.from_uci(m) for m in info["path"]])
        node=g
        for m in info["path"]:
            node=node.add_variation(board.push_uci(m))
        assert board.fen(en_passant="fen").split()[:4]==info["fen"].split()[:4]
        info["san"]=[board.san(chess.Move.from_uci(m)) for m in info["moves"]]
        node.comment=(f'Search depth {e[7]}, cutoff at {e[8]} cp. '
                      f'Fuller tails cut in both orders at d, d+1, d+2: '
                      f'{", ".join(str(all(info["verdicts"][i:i+2])) for i in (0,2,4))}.')
        for i,m in enumerate(info["moves"]):
            a=info[("normal","swap")[i]]
            child=node.add_variation(chess.Move.from_uci(m))
            child.comment=(f'{("Original","Swapped")[i]} priority. H={e[19+i]}, C={e[21+i]}. '
                          f'Tail return {a[1]} cp in {a[2]} counts. This move '
                          +("was searched." if a[4+i] else "was skipped."))
        log[name]=dict(candidates=len(options),**info)
        games.append(str(g))
        print(name,info["key"],info["line"],info["san"],root)
    with (ROOT/"replies.pgn").open("x") as f:
        f.write("\n\n".join(games)+"\n")
    return log


if __name__=="__main__":
    if sys.argv[1:]==["profile"]:
        save(OUT/"profile.json",{s:profile(s) for s in ("fit","tune","check")})
    else:
        save(OUT/"repriced.json",{s:reprice(s) for s in ("tune","check")})
        save(OUT/"witnesses.json",witnesses())
