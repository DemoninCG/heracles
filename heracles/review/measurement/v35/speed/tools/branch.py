import re,subprocess as sp,sys
O="/home/corban/superoptimization/.toolchain/retro68/bin/m68k-apple-macos-objdump"
def go(elf):
    ins,br=set(),[]; syms=set(); lo=hi=None
    for l in sp.check_output([O,"-d",elf],text=True).splitlines():
        m=re.match(r"\s*([0-9a-f]+):\t([0-9a-f ]+)\t(.*)",l)
        s=re.match(r"([0-9a-f]+) <(.*)>:",l)
        if s: syms.add(int(s[1],16)); cur=s[2]; continue
        if not m: continue
        a=int(m[1],16); ins.add(a); t=m[3].split("\t") if "\t" in m[3] else m[3].split(None,1)
        if re.match(r"(b(sr|ra|cc|cs|eq|ne|ge|gt|hi|le|ls|lt|mi|pl|vc|vs)|db)",t[0]) :
            x=re.search(r"([0-9a-f]+) <([^>]*)>\s*$",m[3])
            if x: br.append((a,t[0],int(x[1],16),cur,x[2]))
            else: br.append((a,t[0],None,cur,m[3]))
    bad=[b for b in br if b[2] is None or b[2] not in ins]
    calls=[b for b in br if b[1].startswith("bsr")]
    far=max((abs(b[2]-b[0]-2) for b in br if b[2] is not None and b[1][-1]!="l"),default=0)
    return len(br),len(calls),far,bad
for e in sys.argv[1:]:
    n,c,far,bad=go(e); print(e.split('/')[-2],n,"relative branches,",c,"calls, farthest",far,"bad targets",len(bad)); [print("  ",hex(b[0]),b[1],b[3],b[4]) for b in bad[:25]]
