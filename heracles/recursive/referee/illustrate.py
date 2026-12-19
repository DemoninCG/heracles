"""Annotate R20's four check examples and the first examples of judge reversals."""
import chess
import chess.pgn

from local import CALLER, HERE, OUT, SAMPLE, lab, load, start
from verify_depth import unpack


def select():
    with (CALLER/"callers.pgn").open() as stream:
        earlier={}
        while g:=chess.pgn.read_game(stream):
            earlier[tuple(map(int,g.headers["Round"].split("/")[:4]))]=g.headers["Event"]
    cases={}
    for leg,row in zip(load(SAMPLE/"check.json.gz")["rows"],load(OUT/"check.json.gz")["rows"],strict=True):
        assert row[:3]==leg[:3]
        by_entry={e[0]:e for e in leg[-1]}
        for entry,_,path,_,levels in row[-1]:
            if not all(path):
                continue
            key=(*row[:3],entry)
            beta=by_entry[entry][13]
            if key in earlier:
                cases[earlier[key]]=(key,beta,path,levels)
                continue
            _,p,f,_,u=levels[0]
            category=None
            if p[0]<beta<=f[0]:
                category="F finds a cutoff"
            elif f[0]<beta<=p[0]:
                category="F loses a cutoff"
            elif (p[0]>=beta)!=(u[0]>=beta):
                category="U differs while F matches P"
            if category:
                cases.setdefault(category,(key,beta,path,levels))
    assert set(earlier.values())<=set(cases)
    return cases


def annotate(label,key,beta,path,levels,prefix):
    b=chess.Board()
    for u in prefix.split():
        b.push_uci(u)
    g=chess.pgn.Game()
    g.setup(b)
    g.headers.update(Event="R24 "+label,Round="/".join(map(str,key)),Date="2026.12.18",
                     White="X01 analysis",Black="X01 analysis",Result="*")
    g.comment="Search path, not game play. Scores are from the perspective of the mover at the final position before the target."
    parent=g
    for m in path[:-1]:
        parent=parent.add_variation(b.push_uci(unpack(m)))
    parent.comment=f"The original threshold was {beta}. At or above this score the caller stops."
    end=parent.add_variation(b.parse_uci(unpack(path[-1])))
    lines=[]
    for h,(t,p,f,j,u) in enumerate(levels,1):
        scores=", ".join(f"{name} {score}" for name,score in zip("CTJFPU",(t[13],t[0],j[0],f[0],p[0],u[0])))
        lines.append(f"+{h}: {scores}.")
    _,p,f,_,u=levels[0]
    for k,v in zip("PFU",(p,f,u)):
        if v[8]:
            text=f"move {v[8]}, reduction {v[11]}, target score {v[13]}"
        else:
            text="target not reached"
        best=b.san(b.parse_uci(unpack(v[2]))) if v[2] else "early pruning"
        lines.append(f"{k} at +1: {text}; {best}, {v[1]} counts.")
    end.comment=" ".join(lines)
    return g.accept(chess.pgn.StringExporter(columns=90))


if __name__=="__main__":
    start()
    starts={tuple(r[:3]):r[3] for r in load(lab.DATA/"check.json.gz") if r[2]//2==8}
    cases=select()
    games=[]
    for label,(key,beta,path,levels) in cases.items():
        print(label,key,flush=True)
        games.append(annotate(label,key,beta,path,levels,starts[key[:3]]))
    with (HERE/"judges.pgn").open("x") as f:
        f.write("\n\n".join(games)+"\n")
