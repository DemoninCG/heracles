import re
t = open("mac/core68k.S").read().split("\n")
size = dict(INCHK='b',IMPR='b',SEV='w',RAW='w',THR='b',MTH='b',SEX='w',EXCL='w',UPR='b',HLIM='w',SEEQ='w',QL='w',PRNOK='b',PRN='b',TTM='w',EXF='w',DEPTH='w',ALPHA='w',BEST='w',BMOVE='w',LEGAL='w',CM='w',OKSQ='w',EKSQ='w',CHST='l',ACCP='l',ST='l',BADE='l',SPB='l',PTR='l',END='l',TTP='l',UNDO='w',RH='l',RHH='w',LIDX='w',POSE='l',NEGS='l',SPE='l',CHKR='w',HV='w',HPH='l',HPL='l',GP='w',COF='w',CLI='w',CLL='w',CPC='w',CLO='w',PHM='l',ND='w',GIVES='w',RED='w',KF='b',PLMR='b',ALPHA0='w',PND='w',PGIV='w',BETA='w',NEED='w')
used = {k: 0 for k in size}
for n, l in enumerate(t, 1):
    c = l.split("|")[0]
    m = re.search(r"(-?\d?\*?-?S?\+?)\b([A-Z][A-Z0-9]*)(\+\d)?\(%a6\)", c)
    for m in re.finditer(r"\b([A-Z][A-Z0-9]*)(\+\d+)?\(%a6\)", c):
        f = m.group(1)
        if f not in size: continue
        used[f] += 1
        op = c.split()[0]
        s = op.split(".")[1] if "." in op else ("b" if op in ("st","sf","seq","sne","sgt","sge","bset","bclr","btst","bchg","smi","slt") else "?")
        if s != size[f] or m.group(2) or op.startswith("movem"):
            print(n, l.strip(), "   <", f, size[f])
print("unused:", [k for k, v in used.items() if not v])
