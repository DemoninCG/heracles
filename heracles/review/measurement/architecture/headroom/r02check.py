out=[-48,0,0,0,0,0,0,0,-16,0,0,0,0,0,0,0,-4,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,4,0,0,0,0,0,0,0,16,0,-48,0,0,0,0,0,48,0,0,0,0,0,0,48,0,0,0,0,0,0,0,0]
inner=[16,48,32,8,8,8,16,24,8,32,8,16,24,8,0,8,0,16,16,24,8,16,32,16,16,48,0,24,24,24,40,8,16,16,32,40,16,40,40,8,40,16,32,48,24,8,40,16,32,16,8,48,32,32,24,16,40,16,32,40,32,0,16,8]
F=lambda a,b,c: out[inner[8*a+b]+c]
import itertools
# codes needed if variable X is last (the second lookup sees code + X)
def rows(last):
    R=set()
    for p in itertools.product(range(8),repeat=2):
        row=[]
        for x in range(8):
            args=[None,None,None]
            others=[i for i in range(3) if i!=last]
            args[others[0]],args[others[1]]=p
            args[last]=x
            row.append(F(*args))
        R.add(tuple(row))
    return R
for last,name in enumerate(["q24 (a)","q80 (b)","q5 (c)"]):
    print(name,"last -> distinct rows",len(rows(last)))
# exact rewrite check
cnt=0
for a,b,c in itertools.product(range(8),repeat=3):
    s=F(a,b,0)
    if c==0: r=s
    elif (s,c)==(16,2): r=-48
    elif (s,c)==(48,7): r=48
    else: r=0
    assert r==F(a,b,c),(a,b,c,r,F(a,b,c)); cnt+=1
print("rewrite verified on",cnt)
# how many distinct s values / nonzero entries
from collections import Counter
print("distinct s:",sorted(Counter(F(a,b,0) for a in range(8) for b in range(8)).items()))
print("nonzero F count",sum(1 for a,b,c in itertools.product(range(8),repeat=3) if F(a,b,c)!=0))
