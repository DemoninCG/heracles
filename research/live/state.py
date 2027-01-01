"""Separate earlier work carried by each state component and test deferral."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import permutations
import json
import subprocess

import numpy as np

from grade import board_after, grade, key
from reply import CASES, PLAYS, GRADES, prefix
from run import HERE, EXE, NET, read, write
from results import fmt


STATE = HERE / "dev-state.jsonl.gz"
VALUES = HERE / "dev-state-grades.jsonl.gz"


def play_batch(jobs):
    lines = [prefix(c).rstrip("\n") + "\t" + " ".join(r.values()) + "\n" for c, r in jobs]
    result = subprocess.run([EXE, NET, "16384", "state"], input="".join(lines),
                            text=True, stdout=subprocess.PIPE, check=True)
    return [dict(id=c["id"], replies=who, **json.loads(line))
            for (c, who), line in zip(jobs, result.stdout.splitlines(), strict=True)]


def generate(cases, played, jobs):
    grades = read(HERE/"dev-trace-16384-grades.jsonl.gz")
    requests = []
    for case, row, values in zip(cases, played, grades, strict=True):
        a, b = row["H"]["first"][0], row["D"]["first"][0]
        replies = {}
        for label in "RV":
            move = values["scores"][a][label][3] if a == b else None
            if move and board_after(case["past"]+[a, move]).outcome():
                move = None
            replies[label] = move or "-"
        requests.append((case, replies))
    with ThreadPoolExecutor(jobs) as pool:
        parts = pool.map(play_batch, [requests[i::jobs] for i in range(jobs)])
        return sorted((r for chunk in parts for r in chunk), key=lambda x:x["id"])


def check(data, played):
    for row, old in zip(data, played, strict=True):
        assert row["id"] == old["id"]
        assert row["h"][:4] == old["H"]["first"][:4] and row["d"][:4] == old["D"]["first"][:4]
        if "R" in row:
            for i,k in ((0,"HH"),(7,"DH"),(8,"HC"),(9,"HD")):
                assert row["R"][i][:4] == old[k[0]][k[1]][:4]
        if "R" in row and row["replies"]["R"] == row["replies"]["V"]:
            assert row["R"] == row["V"]


def assess(cases, data, workers):
    jobs, assignments = {}, {}
    for case, row in zip(cases, data, strict=True):
        for role in "RV":
            if role not in row:
                continue
            for move, *_ in row[role]:
                line = case["past"] + [row["h"][0], row["replies"][role], move]
                jobs[key(line)] = line
                assignments[row["id"],role,move] = key(line)
    print("Actual distinct continuations",len(jobs),flush=True)
    results = grade(jobs, workers=workers)
    return [dict(id=i, defender=d, answer=a, scores=results[value])
            for (i,d,a),value in assignments.items()]


def swap_report(cases, data, values, role):
    lookup = {(r["id"],r["defender"],r["answer"]):r["scores"] for r in values}
    subset = [(case,row) for case,row in zip(cases,data) if row["h"][0] == row["d"][0]]
    groups = [c["cluster"] for c,_ in subset]
    scores = np.zeros((10,len(groups),3))
    moves = []
    for j,(c,r) in enumerate(subset):
        if role not in r:
            moves.append([None]*10)
            continue
        other = "V" if role == "R" else "R"
        moves.append([v[0] for v in r[role]])
        for i,m in enumerate(moves[-1]):
            result = lookup[r["id"],role,m]
            scores[i,j] = [result["S"][4]/20,result["P"][0],result[other][0]]
    votes = lambda x: 100*((x[:,1:].min(axis=1)>=20).astype(int)-(x[:,1:].max(axis=1)<=-20))
    print("After",role,len(groups),"including identical terminal outcomes")
    for a,b in [(i,0) for i in range(1,10)]+[(7,9),(7,8),(0,8)]:
        delta = scores[a]-scores[b]
        print(a,b,sum(r[a]!=r[b] for r in moves),fmt(delta[:,0],groups),fmt(votes(delta),groups))
    effects = np.zeros((3,len(groups),2))
    for order in permutations(range(3)):
        a = 0
        for x in order:
            b = a | (1<<x)
            d = scores[b]-scores[a]
            effects[x,:,0] += d[:,0]/6
            effects[x,:,1] += votes(d)/6
            a = b
    assert np.allclose(effects[:,:,0].sum(axis=0), scores[7,:,0]-scores[0,:,0])
    for name,delta in zip(("TT","eval","history"), effects):
        print(name, fmt(delta[:,0],groups), fmt(delta[:,1],groups))


def trigger_report(cases, data, grades):
    group = [r["cluster"] for r in cases]
    diff = np.array([[(r["scores"]["DH"]["S"][4]-r["scores"]["HD"]["S"][4])/20,
                      *[r["scores"]["DH"][j][0]-r["scores"]["HD"][j][0] for j in "PV"]]
                     for r in grades])
    votes = 100*((diff[:,1:].min(axis=1)>=20).astype(int)-(diff[:,1:].max(axis=1)<=-20))
    loose = np.array([any(mv != r["h"][0] for mv,_,_ in r["leaders"][-2:]) for r in data])
    jump = np.array([len(r["leaders"])>=2 and abs(r["leaders"][-1][1]-r["leaders"][-2][1])>=30 for r in data])
    change = np.array([r["h"][0] != r["d"][0] for r in data])
    for tag,now in (("leader",loose),("score",jump),("either",loose|jump),("oracle change",change)):
        print(tag,"early",int(now.sum()),"of which actual change",int((change&now).sum()))
        print(" vs late",fmt(now*diff[:,0], group),fmt(now*votes,group))
        late = now.astype(int)-1
        print(" vs early", fmt(late*diff[:,0],group), fmt(late*votes,group))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--grade", action="store_true")
    parser.add_argument("-j", type=int, default=2)
    args = parser.parse_args()
    cases, played = read(CASES), read(PLAYS)
    if args.run:
        if STATE.exists():
            parser.error("State batch exists")
        data = generate(cases, played, args.j)
        check(data, played)
        write(STATE, data)
    else:
        data = read(STATE)
        check(data, played)
    trigger_report(cases, data, read(GRADES))
    if args.grade:
        if VALUES.exists():
            parser.error("Grades exist")
        write(VALUES, assess(cases,data,args.j))
    if VALUES.exists():
        for role in "RV":
            swap_report(cases,data,read(VALUES),role)
