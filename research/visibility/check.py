"""Check additive ray and line encodings on every cell word up to length eight."""

import itertools


def ray(word):
    if not word:
        return 0
    # 0 blocker, 1 empty, 2 slider.
    return int(word[-1]==2)+sum(v<<(len(word)-2-i)for i,v in enumerate(word[:-1]))


def visible(word):
    for cell in word:
        if cell!=1:
            return max(0,cell-1)
    return 0


def masks(word,k):
    values=[0]*k
    for i in range(len(word)):
        for half in (word[:i][::-1],word[i+1:]):
            first=visible(half)
            if first:
                values[first-1]|=1<<i
    return tuple(values)


def answers(word):
    return tuple((visible(word[:i][::-1]),visible(word[i+1:]))for i in range(len(word)))


def line(word,k):
    code=0
    for j,v in enumerate(word):
        edge=j==0 or j==len(word)-1
        code=code*(k+2-int(edge))+(max(0,v-1)if edge else v)
    return code


def main():
    tests=0
    for n in range(1,8):
        codes=set()
        for w in itertools.product(range(3),repeat=n):
            z=ray(w)
            assert 0<=z<1<<n and z>>(n-1)==visible(w)
            assert -128<=z-128<0 and z<=127
            codes.add(z)
            tests+=1
        assert len(codes)==1<<n
    print("single rays",tests)
    for a in range(8):
        combos=set()
        for w in itertools.product(range(3),repeat=7):
            x,y=w[:a],w[a:]
            z=ray(x)+(ray(y)<<a)
            assert ((z>>(a-1))&1 if a else 0)==visible(x)
            assert (z>>6 if a<7 else 0)==visible(y)
            combos.add(z)
        assert len(combos)==128
    print("opposite rays",8*3**7)
    for k in (1,2):
        for n in range(2,9):
            known={}
            for w in itertools.product(range(k+2),repeat=n):
                v=line(w,k)
                a=answers(w)
                assert known.setdefault(v,a)==a
                padded=w+(0,)*(8-n)
                assert answers(padded)[:n]==a
                assert all(m<256 for m in masks(padded,k))
            target=(k+1)**2*(k+2)**(n-2)
            assert min(known)==0 and max(known)==target-1 and len(known)==target
        print(k,"classes, line length 8: codes",len(known),"directed answer vectors",len(set(known.values())))
    # Per-target lane cover: every rank, file and diagonal is a ray pair.
    cost=0
    for x,y in itertools.product(range(8),repeat=2):
        diagonal=[min(i,j)for i in (x,7-x)for j in (y,7-y)]
        lanes=2+(sum(diagonal)+6)//7
        assert sum(diagonal)<=14
        cost+=lanes
    print("single-perspective gated lane cover",cost)


if __name__=="__main__":
    main()
