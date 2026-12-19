"""Illustrative pairs of interventions from the full-cache check subset."""
import chess
import chess.pgn

from paths import HERE, OUT, lab, load
from limit import gentle
from verify_depth import unpack


def choose():
    cases={}
    for i,l,j,_,events in load(OUT/"check.json.gz")["rows"]:
        for e in events:
            if not e[15] or 0 in e[15] or e[17]!=2:
                continue
            a=max(0,min(e[7],e[6]-e[5]//2048))
            old=e[18][a]
            for k,y in enumerate(e[18]):
                beta=e[13]
                child=int(y[1]>=beta)-int(old[1]>=beta)
                parent=int(y[4]>=beta)-int(old[4]>=beta)
                if not (child or parent):
                    continue
                if child and not parent:
                    kind="masked"
                elif not child:
                    kind="indirect"
                elif (y[2]-old[2])*(y[5]-old[5])<0:
                    kind="reversal"
                else:
                    kind="transmitted"
                if kind not in cases:
                    cases[kind]=((i,l,j),e,a,k)
                    break
    return cases


def diagram(kind,key,e,a,k,prefix):
    board=chess.Board()
    for u in prefix.split():
        board.push_uci(u)
    game=chess.pgn.Game()
    game.setup(board)
    game.headers.update(Event="R20 "+kind,Round="/".join(map(str,(*key,e[0],k))),
                        Date="2026.12.18",White="X01 analysis",Black="X01 analysis",Result="*")
    game.comment="X01 search path. The alternative changes one reduction, not a game continuation."
    node=game
    for m in e[15][:-1]:
        node=node.add_variation(board.push_uci(unpack(m)))
    node.comment=(f"Caller after {e[0]} counts. At depth {e[7]+2}, beta {e[13]}; "
                  f"the tested move starts after {e[8]} counts. Scores for the mover.")
    child=node.add_variation(board.parse_uci(unpack(e[12])))
    lines=[]
    for name,action in (("X01",a),("Alternative",k)):
        first,score,work,other,final,total,more=e[18][action]
        result=f"{first} then {score}" if action and first>=e[13] else str(score)
        m=board.parse_uci(unpack(other))
        lines.append(f"{name} reduction {action}: {result} in {work} counts; caller {final} "
                     f"via {board.san(m)}, {more} more moves, {total} counts from the test.")
        if score<e[13]<=final and not node.has_variation(m):
            node.add_variation(m).comment="This later move cut off."
    for name,refs in zip(("Child","Caller"),e[19:]):
        if refs:
            lines.append(f"{name} at +1 and +2: {refs[0]}, {refs[2]}.")
    child.comment=" ".join(lines)
    return game.accept(chess.pgn.StringExporter(columns=90))


if __name__=="__main__":
    gentle()
    prefixes={tuple(row[:3]):row[3] for row in load(lab.DATA/"check.json.gz") if row[2]//2==8}
    cases=choose()
    print({label:[*key,e[0],k] for label,(key,e,a,k) in cases.items()})
    text="\n\n".join(diagram(label,key,e,a,k,prefixes[key])
                     for label,(key,e,a,k) in cases.items())+"\n"
    with (HERE/"callers.pgn").open("x") as f:
        f.write(text)
