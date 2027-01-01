"""Priced games using one byte per slot and variable-width comparison bands."""

import argparse
from games import EVIDENCE,MATCH,read,write,record,report,audit,file_hash,fmt
from lazy import ARCHIVE


def setups():
    result={}
    for model in ("S","G"):
        for k in (32,64,127):
            result[f"{model}-lazy{k}"]=dict(name=f"{model}-{k}")
        result[model+"-eager64"]=dict(name=model+"-64",eager=True)
    for k in ("S-H-keep-10","S-H-free-10","S-A-keep-20","G-H-keep-2","G-H-free-2",
              "G-A-keep-5","G-A-free-5","G-H-cheap-0","G-A-cheap-0"):
        result["band-"+k]=dict(name=k)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("names",nargs="+")
    p.add_argument("--run",action="store_true")
    p.add_argument("--audit",action="store_true")
    p.add_argument("-j",type=int,default=1)
    p.add_argument("--against",nargs="+",default=[])
    a=p.parse_args()
    assert 1<=a.j<=6 and set(a.names)<=set(setups())
    book=MATCH/"screen.jsonl.gz"
    starts=read(book)
    values={}
    EVIDENCE.mkdir(exist_ok=True)
    for k in dict.fromkeys(a.names+a.against):
        path=EVIDENCE/f"{k}.games.gz"
        if a.run and k in a.names and not path.exists():
            data=record(k,a.j,setups()[k])
            write(path,data)
        else:
            data=read(path)
            assert data[0]["book_sha"]==file_hash(book)
            if k in setups():
                assert data[0]["spec"]==setups()[k] and data[0]["exe_sha"]==read(ARCHIVE)[0]["exe"]
            if a.audit:
                audit(data,starts,k in setups())
        values[k]=report(data,starts)
    for k in a.names:
        for b in a.against:
            if k!=b:print(k,"minus",b,fmt(values[k]-values[b],[r["cluster"]for r in starts]))
