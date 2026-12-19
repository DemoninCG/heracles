"""Descriptive accounting, including where the learned rule spends its work."""
from collections import Counter, defaultdict
from pathlib import Path

import chess
import chess.pgn

from depth_io import HERE, OLD, OUT, digest, lab, load, pins, reduction, save, scope
from automata import execute


def allocation(name,policy):
    trace=load(OUT/(name+".json.gz"))
    words=trace["words"] if name=="deployed" else load(OLD/(name+".json.gz"))["words"]
    states=[execute(w,policy["steps"]) for w in words]
    cells=defaultdict(Counter)
    for *_,events in trace["rows"]:
        for v in events:
            _,idx,h,r,cap=v[:5]
            s=states[idx]
            a=reduction(h,r,cap,0)
            b=reduction(h,r,cap,policy["readout"][s][cap-1])
            change=int(v[12+3*b]>=v[10])-int(v[12+3*a]>=v[10])
            gain=change*((v[-5]>=v[10])+(v[-2]>=v[10])-1) if change else 0
            cells[f"{s}/{cap+2}"].update(n=1,less=b<a,more=b>a,net=gain,
                    baseline=v[13+3*a],extra=v[13+3*b]-v[13+3*a])
    total=Counter()
    for c in cells.values():
        total.update(c)
    scores=load(OUT/(name+"-score.json"))
    m=scores["table"]["joint"]
    assert total==dict(n=scores["queries"],less=m["smaller"],more=m["larger"],net=m["net"],
                       baseline=scores["table"]["X"]["work"],extra=m["work"]-scores["table"]["X"]["work"])
    print(name,dict(total))
    for d in range(3,7):
        stats=Counter()
        for s in (0,1,2,3):
            stats.update(cells.get(f"{s}/{d}",{}))
        print(d,dict(stats))
    return dict(sorted(cells.items()))


def diagram(key,rec,e,original,deployed,prefix,category):
    serial,a,b,beta,_,path,x,y=rec
    board=chess.Board()
    for u in prefix.split():
        board.push_uci(u)
    game=chess.pgn.Game()
    game.setup(board)
    game.headers.update(Event="R19 "+category,Date="2026.12.18",Round="/".join(map(str,(*key,serial))),
                        White="X01 analysis",Black="X01 analysis",Result="*")
    game.comment=(f"At 98,304 counts: X01 {original[0]}; only this reduction changed {y[2][0]}; "
                  f"all sites {deployed[0]}. The line is a search path, not a game continuation.")
    node=game
    for u in path[:-1]:
        node=node.add_variation(board.push_uci(u))
    node.comment=(f"Depth {e[4]+2}, beta {beta}, after {e[5]} counts. "
                  "All scores below are from this side's perspective.")
    q=node.add_variation(board.parse_uci(path[-1]))
    def text(k,test):
        first,last,work=test[0]
        best,score,n,later=test[1]
        child=f"{first} then {last}" if k and first>=beta else str(last)
        return (f"Reduction {k}: {child} in {work} counts; "
                f"parent {score} via {best} after {later} more moves, {n} counts from here.")
    q.comment=" ".join((text(a,x),text(b,y)))
    if category!="control":
        q.comment+=f" Extra plies +1 and +2: {e[-5]} and {e[-2]}."
    for caller in (x[1],y[1]):
        move=board.parse_uci(caller[0])
        if caller[1]>=beta and not node.has_variation(move):
            other=node.add_variation(move)
            other.comment="A later move reached beta."
    return game.accept(chess.pgn.StringExporter(columns=96))


def propagation():
    tape=load(OUT/"impact.json.gz")
    events={tuple(row[:3]):{e[0]:e for e in row[-1]} for row in load(OUT/"check.json.gz")["rows"]}
    histories={tuple(r[:3]):r[3] for r in load(lab.DATA/"check.json.gz")}
    judges=[Counter(),Counter()]
    costs=defaultdict(Counter)
    diagrams=defaultdict(list)
    for i,l,j,base,whole,pairs in tape["rows"]:
        key=i,l,j
        for target,control in pairs:
            for test in (target,control):
                if not test:
                    continue
                seq,_,b,beta,net,path,x,y=test
                e=events[key][seq]
                changed=x[2][0]!=y[2][0]
                complete=bool(x[1] and y[1])
                reaches=complete and (x[1][1]>=beta)!=(y[1][1]>=beta)
                new=e[12+3*b]>=beta
                if test is target:
                    for k in range(2):
                        kind="fix" if new==(e[-5+3*k]>=beta) else "break"
                        counts=judges[k]
                        counts[kind]+=1
                        counts[kind+"_parent"]+=reaches
                        counts[kind+"_root"]+=changed
                if not complete:
                    continue
                delta=y[0][2]-x[0][2]
                category="control" if test is control else "gained" if new else "lost"
                costs[category].update(n=1,child=delta,tail=y[1][2]-x[1][2]-delta,
                                       parent=y[1][2]-x[1][2])
                if "0000" in path:
                    continue
                kinds=["control"] if test is control else [category,{1:"correction",-1:"regression",0:"split"}[net]]
                if test is target and not reaches:
                    kinds.append("later cutoff")
                for kind in kinds:
                    diagrams[kind].append((changed,key,test,e,base,whole,histories[key],kind))
    chosen={}
    games=[]
    for kind in ("correction","regression","split","later cutoff","gained","lost","control"):
        # Prefer a changed submission, then the first unused site.
        for _,*args in sorted(diagrams[kind],key=lambda v:not v[0]):
            key,test=args[:2]
            if [*key,test[0]] not in chosen.values():
                chosen[kind]=[*key,test[0]]
                games.append(diagram(*args))
                break
    pgn=HERE/"replies.pgn"
    text="\n\n".join(games)+"\n"
    if not pgn.exists():
        with pgn.open("x") as f:
            f.write(text)
    assert pgn.read_text()==text
    return dict(judges=judges,work=costs,examples=chosen,pgn=digest(pgn))


if __name__=="__main__":
    pins()
    group=scope()
    worker=Path("/sys/fs/cgroup"+group[3:])
    caps=[(p/"cpu.max").read_text().strip() for p in (worker,worker.parent)]
    assert caps[0]=="12000 20000"
    model=load(OUT/"policies.json")["programs"]["joint"]
    allocation_table={k:allocation(k,model) for k in ("fit","check","deployed")}
    effect=propagation()
    print(effect)
    save(OUT/"detail.json",dict(group=group,caps=caps,limiter=digest(HERE.parent/"cool.py"),script=digest(HERE/"explain.py"),
                                cells=allocation_table,impact=effect))
