"""Check the sparse native operator against a separate dense design and solve."""

from learn import *
from collect import score
from model import validated


def design(data, anti):
    width = H if anti else 2*H
    result = np.zeros((len(data),8+9*width*K))
    for i,(row,b) in enumerate(zip(data["q"],groups(fields(data)))):
        if not anti:
            result[i,b] = 1
        for j in np.flatnonzero(row):
            q = row[j]
            high = np.searchsorted(KNOTS,q)
            alpha = (q-KNOTS[high-1])/(KNOTS[high]-KNOTS[high-1])
            s = -1 if anti and j>=H else 1
            for head in (0,1+b):
                offset = 8 + (head*width + j%width)*K
                result[i,offset+high-1] += s*alpha
                if high>1:
                    result[i,offset+high-2] += s*(1-alpha)
    return result


def main():
    build()
    rng = np.random.default_rng(5467)
    d = np.zeros(68,dtype=TYPE)
    x = fields(d)
    for k in ("s","h","sflip","hflip","material"):
        x[k][:] = rng.integers(-600,600,len(d))
    x["phase"][:] = rng.integers(0,30,len(d))
    x["id"][:] = np.arange(len(d))//6
    for k in ("side","writerQ"):
        x[k][:] = rng.integers(0,2,len(d))
    for k in ("rangeQ","gapQ"):
        x[k][:] = rng.integers(0,100,len(d))
    d["q"][:] = rng.integers(0,128,(len(d),2*H))*(rng.random((len(d),2*H))<.2)
    d["q"][:3] = 0
    d["q"][-1] = 127
    rows = Rows(d)
    for family in ("U","D","A","P"):
        system = System(rows,x,family)
        X = design(d,system.anti)
        theta = rng.normal(size=X.shape[1])
        w, y = system.w, system.y
        Q = np.diag(w)
        for j in np.unique(x["id"]):
            a = w*(1-2*x["side"])*(x["id"]==j)
            Q -= system.rho*np.outer(a,a)/w[x["id"]==j].sum()
        pred = X @ theta
        assert np.allclose(pred, rows.dot(w,y,0,3,system.expand(theta)))
        assert np.allclose(X.T @ (Q @ pred), system.gram(theta))
        assert np.allclose(X.T @ (Q @ y), system.rhs)
        assert np.isclose(loss(x,pred,w,system.rho,y), (pred-y) @ Q @ (pred-y) / w.sum())
        Z = X/(500*system.reg)
        expect = Z.T @ np.linalg.solve(X@Z.T+np.linalg.inv(Q),y)
        sol, it, err = system.solve(500,tol=1e-11)
        assert np.allclose(sol,expect,atol=1e-10)
        print(family, it, err, abs(sol-expect).max())
    orig = original()
    data = load("valid")[:256]
    t = np.zeros(SIZE+8)
    integer_model, _ = integer(t,orig,margins(orig))
    validated(*integer_model)
    assert np.array_equal(score(data,*integer_model),fields(data)["h"])
    assert np.array_equal(score(data,*integer_model,True),fields(data)["hflip"])
    # Falsification checks for skipped, summed and overlarge outputs.
    b,v = orig
    for which in range(3):
        bad = v.copy()
        if which==0:
            bad[4,10,0] = 1
        if which==1:
            bad[5,:,1] = 32767
        if which==2:
            bad[2,5,100] = -32769
        try:
            validated(b,bad)
        except ValueError as exc:
            print("rejected:",exc)
        else:
            raise AssertionError(which)


if __name__ == "__main__":
    main()
