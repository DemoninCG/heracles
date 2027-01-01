"""Exhaustive scalar-vs-bulk prediction parity and small optimality checks."""

from learn_bits import (OUT,HERE,MODELS,features,examples,parameters,classify,
                        design,thresholds,np,os,pack,unpack)
import ctypes as ct
import subprocess


def test_small():
    rng=np.random.default_rng(100)
    f=np.zeros((250,14),dtype=np.int16)
    f[:,3]=rng.integers(-160,161,250)
    f[:,0]=rng.integers(-256,256,250)
    f[:,6]=rng.integers(7,25,250)
    f[:,7]=rng.integers(0,2,250)
    f[:,8]=rng.integers(0,7,250)
    bits=rng.random(250)<.6
    sel=rng.random(250)>.1
    for kind in ("one","state","move"):
        rows=design(f,kind)
        for price,params in thresholds(f,kind,bits,sel):
            for i in np.r_[np.unique(rows),len(params)-1]:
                idx=(rows==i)&sel
                t=np.arange(-160,162)
                z=100*((f[idx,3,None]>=t)!=bits[idx,None]).sum(0)+round(price*100)*np.abs(t)
                p=min(range(len(t)),key=lambda j:(z[j],abs(t[j]),t[j]))
                assert t[p]==params[i]
            assert np.array_equal(unpack(pack(kind,params))[1],params)
    print("Small thresholds exhaustively verified")


def native():
    lib=OUT/("verify.dll"if os.name=="nt"else "verify.so")
    subprocess.run([os.getenv("CC","gcc"),"-O3","-std=c11","-Wall","-Wextra","-fPIC","-shared",
                    HERE/"verify.c","-o",lib],check=True)
    f=ct.CDLL(str(lib)).verify
    f.argtypes=[ct.c_char_p,ct.c_void_p,ct.c_int,ct.c_void_p]
    f.restype=None
    for k in ("fit","valid","measure"):
        d=examples(k)
        x=features(d)
        got=np.zeros(len(d),dtype=np.uint8)
        n=0
        for name,(kind,t) in parameters():
            f(os.fsencode(MODELS/(name+".bits")),d.ctypes.data,len(d),got.ctypes.data)
            ref=classify(x,kind,t)
            assert np.array_equal(got,ref),(name,k,np.flatnonzero(ref!=got)[:5])
            n+=1
        print(k,n,"models",n*len(d),"predictions",flush=True)


if __name__=="__main__":
    test_small()
    native()
