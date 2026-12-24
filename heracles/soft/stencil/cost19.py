"""P19b. Forecast execution counts and costs by following the encoded edges."""
from collections import Counter
from fractions import Fraction
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile

from traffic19 import HERE, OUT, PLAYER, b, counts, digest, lab, load, parent, read, save
from profile19 import LOCK, PROFILES, attribution, observe
from check19 import START, encode
import lower19 as lower
from audit_contracts import hashes

RECORDS = HERE/"profiles"
HASH = "95594458b7fb4ef612cd0d9cff9c65ae263d1ebb93805eb4daa9063ed2561684"


def forecast(blob, hits, clocks, base, k, c, n):
    """Only the load, mask and compare flags affect a conditional transfer.
    The contact position is the only input to the read sequence.
    """
    ip = touches = 0
    flags = None
    while ip < len(blob):
        op, low = blob[ip], blob[ip+1]
        pc = base+ip
        ip += 2
        if op == 0x12:
            touches += 1
            flags = (-1, 0, 1, 1)[c] if touches == k else 0
            assert low in (0x2c, 0x31)
            cycles = 12 if low == 0x2c else 14
            ip += 2
        elif op == 0xb2:
            flags = int(c != 3)
            cycles = 4
        elif 0x60 <= op <= 0x6f:
            taken = {0x60: True, 0x66: flags != 0, 0x67: flags == 0,
                     0x6b: flags < 0, 0x6f: flags <= 0}[op]
            cycles = 10 if taken else 8
            if taken:
                ip += (low+128) % 256-128
        elif op in (0x34, 0x74, 0x76, 0xc2, 0xd4, 0x84, 0xe1, 0x30):
            cycles = {0xe1: 22, 0x30: 8}.get(op, 4)
        else:
            raise ValueError(hex(op))
        hits[pc] += n
        clocks[pc] += cycles*n
    assert ip == len(blob) and (touches == k or (touches == 7 and k == 8 and c == 0))


def predict(plan, key, suite, old):
    """The shell's dynamic piece counts and last-piece exits are inherited."""
    walks = {int(p): steps for p, steps in plan["walks"].items()}
    opts = plan["plans"][key]["choices"]
    code = encode(lower.region(walks, key, opts))
    counts, clocks = Counter(), Counter()
    def hits(addr):
        return old["counts"][str(addr)][1]
    def put(pc, n, total):
        counts[pc], clocks[pc] = n, total
    pc = 0
    put(pc, hits(0x13706), 4*hits(0x13706))
    pc += 2
    if key != "direct":
        put(pc, hits(0x13706), 12*hits(0x13706))
        pc += 4
    for p, steps in walks.items():
        if p == 5:
            for a, width in ((0x1372c, 2), (0x1372e, 4), (0x13732, 2), (0x13734, 2), (0x13736, 2),
                             (0x13738, 4), (0x1373c, 4), (0x13740, 4)):
                op, n, cost = old["counts"][str(a)]
                assert code[pc:pc+2] == op.to_bytes(2, "big")
                put(pc, n, cost)
                pc += width
            if key != "direct":
                put(pc, hits(0x13732), hits(0x13732)*12)
                pc += 4
            for a in (0x13748, 0x1374e, 0x13754):
                put(pc, hits(a), hits(a)*8)
                put(pc+4, hits(a), hits(a)*10+hits(a+2)*2)
                pc += 8
        for d, step in enumerate(steps):
            piece = encode(lower.fragment(p, d, step, opts[f"{p}:{d}"]))
            assert code[pc:pc+len(piece)] == piece
            for pt, i, k, c, n in suite["rows"]:
                if (pt, i) == (p, d):
                    forecast(piece, counts, clocks, pc, k, c, n)
            pc += len(piece)
        if p != 6:
            # The original loop has one shared DBRA and BRA for the three sliders.
            # The last-slider type isn't in the histogram. Attribute the three
            # clones to their sum, not by consulting the new prices.
            assert code[pc:pc+2] == bytes.fromhex("51cf")
            n = sum(n for pt, d, k, c, n in suite["rows"] if p == pt and not d)
            if p == 2:
                assert n == hits(0x137bc)
                put(pc, n, old["counts"][str(0x137bc)][2])
            else:
                put(pc, n, 10*n)
            pc += 4
            if p != 2:
                assert code[pc:pc+2] == bytes.fromhex("6000")
                pc += 4
    assert pc == len(code)
    return code, counts, clocks


def compare(plan, key, pc_data, suite, source, old):
    start = pc_data["start"]+START
    code, hits, clocks = predict(plan, key, source, old)
    roll = Counter()
    fixed = Counter()
    n = 0
    for addr, (opcode, count, cycles) in pc_data["suites"][suite]["counts"].items():
        i = int(addr)-start
        if not 0 <= i < len(code):
            fixed["clocks"] += cycles
            fixed["hits"] += count
            continue
        assert code[i:i+2] == opcode.to_bytes(2, "big")
        n += 1
        if opcode == 0x6000:
            roll["exits"] += count
            roll["bra"] += cycles
        else:
            assert hits.pop(i) == count, (key, suite, hex(i), count)
            price = clocks.pop(i)
            if opcode == 0x51cf and i+4 < len(code):
                roll["db"] += cycles-price
            else:
                assert price == cycles, (key, hex(i), hex(opcode), count, price, cycles)
    assert not hits and not clocks
    assert roll["exits"] == old["counts"][str(0x13794)][1]
    assert roll["bra"] == 10*roll["exits"] and roll["db"] == 4*roll["exits"]
    total = pc_data["suites"][suite]["clocks"]
    return dict(executed_sites=n, fixed=dict(fixed), region=total-fixed["clocks"], exit_counts=dict(roll))


def price_check(walks, tables, histogram, selection):
    """Cross-check every candidate, including the choices that never got linked."""
    trials = wrong = extra = 0
    for p, steps in walks.items():
        leap = p in (2, 6)
        events = ([(1, c) for c in range(4)] if leap else
                  [(k, c) for k in range(1, 8) for c in (0, 2, 3)]+[(8, 0)])
        for d, step in enumerate(steps):
            key = f"{p}:{d}"
            for size, predicted, mask in tables[key]:
                blob = encode(lower.fragment(p, d, step, mask))
                assert len(blob) == size
                cost = 0
                for k, c in events:
                    cycles = Counter()
                    forecast(blob, Counter(), cycles, 0, k, c, 1)
                    value = sum(cycles.values())
                    assert value == lower.price(mask, 0 if leap else 7, k, c)
                    n = histogram[p, d, k, c]
                    cost += n*value
                    trials += 1
                    if mask > 0 and mask == selection[key] and mask & (1 << (k-1)) and c >= 2:
                        # Counterfactual: keep the load saving but neglect the
                        # MOVEQ and jump after a delayed positive contact.
                        wrong += n
                        extra += n*(value-(lower.price(0, 7, k, c)
                                           -4*(mask & ((1 << k)-1)).bit_count()+10*(c == 3)))
                assert cost == predicted
    assert wrong > 0 and extra == wrong*14
    return dict(events=trials, missed_transfers=wrong, underpriced=extra)


def budgets(plan, traffic):
    """Independent exact-size DP. Compare with marginal bidding and uniform policies."""
    walks = {int(p): steps for p, steps in plan["walks"].items()}
    histogram = counts(traffic)
    tables = lower.menus(walks, histogram)
    checks = price_check(walks, tables, histogram, plan["dp"]["choices"])
    fronts = []
    exact = {0: 0}
    for key, menu in tables.items():
        options = {}
        for x, y, m in menu:
            if len(menu) != 2 or m == -2:
                options[x] = min(options.get(x, y), y)
        fronts.append([(x, y) for x, y in sorted(options.items())
                       if all(y < b for a, b in options.items() if a < x)])
        following = {}
        for a, bcost in exact.items():
            for x, y in options.items():
                v = bcost+y
                following[a+x] = min(v, following.get(a+x, v))
        exact = following
    best = min(exact.values())
    x0, x1 = min(exact), min(x for x in exact if exact[x] == best)
    dp = plan["dp"]
    points = []
    for size, cost in sorted(exact.items()):
        if not points or points[-1][1] > cost:
            points.append([size, cost])
    assert points == dp["points"] and dp["floor"] == best
    # Precompute every possible marginal offer in the same deterministic order.
    bids = {}
    for i, menu in enumerate(fronts):
        for j, (x, y) in enumerate(menu):
            bids[i, j] = [(Fraction(y-b, a-x), -i, -k, a-x, y-b)
                          for k, (a, b) in enumerate(menu) if a > x]
    def greedy(limit):
        pos = [0]*len(fronts)
        total, space = exact[x0], x0
        while True:
            bid = max((offer for i, j in enumerate(pos) for offer in bids[i, j]
                       if offer[3]+space <= limit), default=None)
            if not bid:
                return total
            _, i, j, dx, dy = bid
            pos[-i] = -j
            space += dx
            total -= dy
    uniform = {}
    for m in range(-1, 64):
        row = [next(v for v in menu if v[2] == (-2 if len(menu) == 2 else m)) for menu in tables.values()]
        x, y = map(sum, zip(*(v[:2] for v in row)))
        uniform[x] = min(y, uniform.get(x, y))
    results = {}
    # Count all integer budgets, including odd byte caps.
    for limit in range(x0, x1+1):
        optimum = min(v for x, v in points if x <= limit)
        for method, price in (("greedy", greedy(limit)), ("uniform", min(y for x, y in uniform.items() if x <= limit))):
            diff = price-optimum
            assert diff >= 0
            row = results.setdefault(method, dict(lost=0, regret=0, max=0))
            row["lost"] += int(diff > 0)
            row["regret"] += diff
            if diff > row["max"]:
                row.update(max=diff, worst_budget=limit)
            if limit == dp["room"]:
                row.update(frozen=diff)
    assert results["greedy"]["frozen"] == dp["greedy"]["clocks"]-dp["clocks"]
    return dict(low=x0, high=x1, n=x1-x0+1, points=len(points), exact_sizes=len(exact),
                results=results, prices=checks)


def report(root, evidence):
    plan = load(evidence/"plans.json")
    traffic = load(evidence/"traffic.json")
    protocol = load(evidence/"protocol.json")
    assert digest(evidence/"protocol.json") == LOCK and digest(evidence/"plans.json") == protocol["plan"]
    assert digest(evidence/"traffic.json") == protocol["trace"]
    assert all(digest(HERE/f) == h for f, h in protocol["files"].items())
    old = json.loads(gzip.decompress(lower.PROFILE.read_bytes()))
    data = {}
    for k in lower.ARMS:
        r = json.loads(gzip.decompress((root/(k+".json.gz")).read_bytes()))
        row = load(evidence/(PLAYER+"-"+k+"-panel.json"))["panel"]
        assert r["disk"] == row["build"]["disk"]
        assert r["metadata"]["instrument"] == digest(observe.HERE/"observe.py")
        assert r["metadata"]["inputs"] == old["metadata"]["inputs"]
        suites = {}
        for s, subset in traffic["suites"].items():
            assert subset["trace"] == r["suites"][s]["trace"] == row["suites"][s]["trace"]
            suites[s] = compare(plan, k, r, s, subset, old["suites"][s])
            assert sum(c for _, _, c in r["suites"][s]["counts"].values()) == r["suites"][s]["clocks"]
        clocks = sum(v["region"] for v in suites.values())
        assert clocks == plan["plans"][k]["clocks"], (k, clocks, plan["plans"][k]["clocks"])
        ticks = read(parent, PLAYER+"-checked")["panel"]["ticks"]-row["ticks"]
        data[k] = dict(suites=suites, clocks=clocks, ticks=ticks,
                       residual=round(ticks-plan["plans"][k]["saved_ticks"], 3))
    assert data["search"]["clocks"] != data["eager"]["clocks"]
    for s in lab.PANEL:
        assert all(r["suites"][s]["fixed"] == data["direct"]["suites"][s]["fixed"] for r in data.values())
    source = Path(__file__).read_bytes().replace(f'HASH = "{HASH}"'.encode(), b'HASH = "unsealed"')
    return dict(arms=data, budgets=budgets(plan, traffic), protocol=LOCK,
                checker=hashlib.sha256(source).hexdigest(),
                files={f: digest(HERE/f) for f in ("attribution.md", "profile19.py")})


if __name__ == "__main__":
    b.weave.guarded()
    from restore_stencil import RECORDS as evidence, HASH as manifest
    assert digest(evidence/"hashes.json") == manifest and hashes(evidence) == load(evidence/"hashes.json")
    if sys.argv[1:] == ["freeze"]:
        assert not RECORDS.exists()
        with tempfile.TemporaryDirectory(dir=OUT) as tmp:
            root = Path(tmp)/"profiles"
            root.mkdir()
            for k in lower.ARMS:
                path = PROFILES/(k+".json.gz")
                d = OUT/(PLAYER+"-p1-P19-"+k)
                r = json.loads(gzip.decompress(path.read_bytes()))
                assert r["start"] == lab.binary(d, "n1_gen")[0]
                attribution.economy.validate(d, r)
                shutil.copyfile(path, root/path.name)
            save(root/"report.json", report(root, evidence))
            save(root/"hashes.json", hashes(root))
            root.rename(RECORDS)
            print("Price manifest", digest(RECORDS/"hashes.json"))
    else:
        assert not sys.argv[1:]
        assert digest(RECORDS/"hashes.json") == HASH and hashes(RECORDS) == load(RECORDS/"hashes.json")
        assert report(RECORDS, evidence) == load(RECORDS/"report.json")
