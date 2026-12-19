"""Recompute M1 from the two portable, paired ledgers. Standard library only."""
from pathlib import Path
import gzip
import hashlib
import json
import math
import statistics as st


HERE = Path(__file__).resolve().parent


def digest(name):
    return hashlib.sha256((HERE/name).read_bytes()).hexdigest()


def load(name):
    return json.loads(gzip.decompress((HERE/name).read_bytes()))


def paired(x):
    pairs = [(a+b)/2 for a, b in zip(x[::2], x[1::2], strict=True)]
    m = st.mean(pairs)
    h = 1.96*st.stdev(pairs)/math.sqrt(len(pairs))
    return [round(v, 4) for v in (m, m-h, m+h)]


def decisions(data):
    assert data["pins"]["plan.md"] == digest("plan.md")
    assert data["pins"]["collect.py"] == digest("collect.py")
    rows, prices = data["rows"], data["prices"]
    assert [key[:2] for key, _, _ in rows] == [[i//2, i%2] for i in range(1536)]
    assert prices["sf"].keys() == prices["pat"].keys()
    expected = set()
    for key, cells, prefix in rows:
        assert len(prefix.split()) == 10+key[2]
        edges = ((0, 1), (2, 3)) if key[0] < 640 else ((0, 1), (0, 2), (0, 3))
        for i, j in edges:
            a, b = cells[i][0], cells[j][0]
            if a != b:
                expected.update((prefix+" "+a, prefix+" "+b))
    assert expected == prices["sf"].keys()
    for judge, depth in (("sf", 15), ("pat", 12)):
        for cp, u, d, n, tag in prices[judge].values():
            assert 0 <= u <= 1 and (d >= depth or tag in ("rule", "mate"))
            if tag == "logistic":
                assert math.isclose(1-1/(1+10**(-cp/400)), u, abs_tol=1e-12)
    four = rows[1280:]
    moves = [[cell[0] for cell in cells] for _, cells, _ in four]
    result = dict(historical=data["historical"], seconds=data["seconds"],
                  children=len(prices["sf"]), nodes={k: sum(v[3] for v in p.values())
                                                   for k, p in prices.items()},
                  new_joint=sum(ar not in (x, a, r) for x, a, r, ar in moves),
                  joint_only=sum(x == a == r != ar for x, a, r, ar in moves),
                  joint_only_keys=[key for (key, _, _), (x, a, r, ar) in zip(four, moves)
                                   if x == a == r != ar])

    def diff(sample, i, j, judge):
        def delta(cells, prefix):
            a, b = cells[i][0], cells[j][0]
            if a == b:
                return 0
            book = prices[judge]
            return 100*(book[prefix+" "+a][1]-book[prefix+" "+b][1])
        return [delta(cells, prefix) for key, cells, prefix in sample]

    for name, i, j in (("flat", 1, 0), ("more_less", 3, 2), ("A", 1, 0), ("R", 2, 0),
                       ("AR", 3, 0), ("AR_R", 3, 2), ("AR_A", 3, 1)):
        sample = rows[:1280] if name in ("flat", "more_less") else four
        changed = [k for k, (_, c, _) in enumerate(sample) if c[i][0] != c[j][0]]
        n = len(changed)
        limit = 42/math.sqrt(3*45*n/len(sample))
        sf, pat = [diff(sample, i, j, judge) for judge in ("sf", "pat")]
        stats = dict(roots=len(sample), changed=n, sigma_3x=round(limit, 3),
                     opposite=sum(a*b < 0 for a, b in zip(sf, pat)),
                     same_sign=sum(a*b > 0 for a, b in zip(sf, pat)))
        for judge, values in (("sf", sf), ("pat", pat)):
            x = [values[k] for k in changed]
            sq = sorted((v*v for v in x), reverse=True)
            stats[judge] = dict(mean_ci=paired(values), sigma=round(st.stdev(x), 3),
                                top5_share=round(sum(sq[:5])/sum(sq), 4),
                                over10=sum(abs(v) >= 10 for v in x))
            if name == "AR_R":
                base = diff(sample, 1, 0, judge)
                interaction = [a-b for a, b in zip(values, base)]
                result[judge+"_interaction"] = paired(interaction)
                result[judge+"_fold_A"] = paired([(a+b)/2 for a, b in zip(values, base)])
        result[name] = stats
    assert [result[k]["changed"] for k in ("flat", "A", "R")] == [302, 61, 59]
    return result


def rescale(data):
    # Post hoc: change only SF's cp-to-points map on the A-X contrast.
    book = data["prices"]["sf"]

    def mover(key):
        cp, u, _, _, tag = book[key]
        return 1/(1+10**(cp/400)) if tag == "wdl" else u

    changed = [100*(mover(s+" "+a[0])-mover(s+" "+x[0]))
               for _, (x, a, r, ar), s in data["rows"][1280:] if x[0] != a[0]]
    return round(st.stdev(changed), 3), round(sum(changed)/256, 4)


def clocks(data):
    assert data["script"] == digest("clocks.py")
    counts = data["s_counts"]
    result = {"S": dict(n=len(counts), forced_one=counts.count(1),
                        p10_med_p90=st.quantiles(counts, n=10, method="inclusive")[::4],
                        mean=round(st.mean(counts), 1),
                        outside_80_120k=sum(not 80000 <= c <= 120000 for c in counts))}
    for run, rows in data["matches"].items():
        y = [r[0] for r in rows]
        assert len(rows) == 96
        # Treat the archived pairs as the empirical population for this calculation.
        report = dict(final_pp=round(100*(st.mean(y)-.5), 4), sd_pp=round(100*st.pstdev(y), 3))
        for i, ply in enumerate(data["marks"], 2):
            f = sum(r[i][0] for r in rows)/sum(r[1] for r in rows)
            mark = dict(spent=round(f, 4))
            for j, name in enumerate(("sf", "own"), 1):
                pred = [r[i][j] for r in rows]
                m = st.mean((a-b)**2 for a, b in zip(y, pred))/st.pvariance(y)
                p = math.sqrt(f*m/((1-f)*(1-m))) if m < 1-f else 1
                gain = 1/((f+(1-f)*p)*(1+(1/p-1)*m))
                mark[name] = dict(pp=round(100*(st.mean(pred)-.5), 4), mse_ratio=round(m, 4),
                                  p=round(p, 4), gain=round(gain, 5))
            report[str(ply)] = mark
        result[run] = report
    return result


if __name__ == "__main__":
    assert __debug__
    children = load("children.json.gz")
    results = dict(sha256={f: digest(f) for f in ("children.json.gz", "clocks.json.gz")},
                   forks=decisions(children), timed=clocks(load("clocks.json.gz")))
    path = HERE/"results.json"
    if path.exists():
        assert results == json.loads(path.read_bytes())
        print("Reproduced M1.")
    else:
        with path.open("x") as out:
            json.dump(results, out, indent=2, allow_nan=False)
            out.write("\n")
        print(json.dumps(results, ensure_ascii=False))
    print("Post hoc: SF logistic A-X (changed SD, all-root mean), pp:", rescale(children))
