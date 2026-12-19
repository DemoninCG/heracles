"""Inspectable signals. No access to a search-only fact on the prediction path."""
import numpy as np

from lab import DATA, EDITS, X, load
from price import options, read, utility
from integer import arrays, decode, encode, lut

TEXT = (X/"heracles/engine/nnue_data.h").read_text()
PARAM = arrays(TEXT)
Q = [f"q{i}" for i in range(96)]
FACTS = ["phase","eval","abs","mat","pos"]+[p+s for p in ("ours","theirs")
        for s in ("Pawns","Pieces","File","Rank","Shield")]
VOCAB = FACTS+Q
GRID = np.array(EDITS)


def facts(fen):
    desc,side = fen.split()[:2]
    board = "".join("."*int(v) if v.isdigit() else v for v in desc if v!="/")
    out = []
    for white in (side=="w",side=="b"):
        pieces = board if white else board.swapcase()
        k = pieces.index("K")
        y,x = divmod(k,8)
        rank = 7-y if white else y
        step = -8 if white else 8
        shield = sum(1<<(d+1) for d in (-1,0,1) if 0<=x+d<8 and rank!=7 and pieces[k+step+d]=="P")
        out.extend((min(7,pieces.count("P")), min(7,sum(v in "NBRQ" for v in pieces)),
                    min(x,7-x),rank,shield))
    return out


def signals(rows):
    w = decode(PARAM)
    tables = lut(PARAM)
    inp = []
    for r in rows:
        score = r[7][7]
        b,mat,q = encode(r[8],w,PARAM["NNUE_B0"])
        assert mat==r[10] and r[9]>6 and bytes(q.astype("u1"))==bytes.fromhex(r[11])
        s = PARAM["NNUE_B1"][b]+tables[b,np.arange(96),q].sum()
        assert (s>>4)+mat==score
        h = [b,4+(score>>6),abs(score)>>5,4+(mat>>6),4+((score-mat)>>5)]
        inp.append(h+facts(r[8])+list(q>>3))
    return dict(zip(VOCAB,np.array(inp,dtype=np.int16).clip(0,7).T.copy(),strict=True))


class Batch:
    def __init__(self,split):
        self.all = read(split)
        self.rows = [r for r in self.all if len(r)>7]
        self.split = split
        self.x = signals(self.rows)
        self.pair = np.array([r[0] for r in self.rows])
        self.y = np.zeros((len(self.rows),len(GRID)))
        self.deep = np.zeros_like(self.y)
        self.changed = np.zeros_like(self.y,dtype=bool)
        self.prices = load(DATA/(split+"-price.json.gz"))["values"]
        for i,r in enumerate(self.rows):
            m = options(r)[:7]
            self.changed[i] = np.array(m)!=r[4][0]
            if len(set(m))>1:
                u = [utility(self.prices,r[3],v) for v in m]
                self.y[i] = np.array(u)-u[3]
                self.deep[i] = (np.array(m)==r[5][0]).astype(int)-int(r[4][0]==r[5][0])


def point_labels(data):
    # Conventional teacher cp are only a scale proxy. Bound each adjustment
    # and shrink it toward FE. This is static supervision, never a root price.
    values = load(DATA/"fit-leaf.json.gz")["values"]
    return np.array([np.clip(values[r[8]][0]-r[7][7],-96,96)/4 for r in data.rows])


if __name__=="__main__":
    from price import label
    label("fit-leaf",(r[8] for r in read("fit") if len(r)>7),8)
