"""Scoring rule frozen before any M4 match. All ties get zero contribution."""


def forecasts(arms, roots, prices):
    ans = {name: {} for name in ("external", "native", "agreement", "static")}
    for k, record in arms.items():
        ext, native, changed = [], [], 0
        for idx, leg, history, cells in roots:
            a, b = cells[k][0], cells["X"][0]
            if a == b:
                continue
            changed += 1
            def diff(who):
                p = prices[who]
                return p[history+" "+a][1]-p[history+" "+b][1]
            ext.append((diff("sf")+diff("pat"))/2)
            native.append(diff("native"))
        ans["external"][k] = 100*sum(ext)/len(roots)
        ans["native"][k] = 100*sum(native)/len(roots)
        ans["agreement"][k] = -changed/len(roots)
        ans["static"][k] = -record["mse"]
    return ans
