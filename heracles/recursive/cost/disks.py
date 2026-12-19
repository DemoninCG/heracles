"""R13: build each frozen candidate on its own private System 6 disk."""
import difflib
import hashlib
import os
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

from guarded_podman import scope

HERE=Path(__file__).resolve().parent
OUT=HERE/"evidence"
REPLY=HERE.parent/"reply"
sys.path.insert(0,str(REPLY))
from base import ELIGIBLE, digest, edit, install, lab, load, save
import build

X=lab.X
H=lab.HERE.parent
WORK=lab.WORK/"cost"
FROZEN=REPLY/"evidence"
ARMS=("X","shadow","always","bounded-always","joint","bounded-joint","reduce","scale")
EXACT={"shadow":"X","bounded-always":"always","bounded-joint":"joint"}
CAPS=(16384,16384,98304)
SYS6=Path(os.environ.get("SYS6_BASE",
    "/home/corban/chessmaster/eval/runs/anchor_rr_chess/cm2000macii_gate_01dec/sys6/sys6_800k.img"))
IMAGE="ghcr.io/autc04/retro68"
RETRO="sha256:4209fcd19d391ea8b5323f8e74453ec4e12f8e1c1b496070e77b009c43e70096"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pins():
    scope()
    lab.pins()
    locks={HERE/"R13.md":"4ba442ff12003908d75821569b5d130bec9f4990580f0d924fc6cbfdba378c5c",
        REPLY/"SHA256SUMS":"7a9a5254bd967a536b4f35829f4be77cdcccaed46695db12ce099411ac97da93",
        X/"mac.dsk":"f59067077bf0b9eb9ae1aa094a8a0b7ae3c9f8837542944e6c53a94ea486faa7",
        SYS6:"94a2dffed2b9a7fdb0e053461a38c1ef5ae4a4e34f30341078c63d4b2d4a4ee0",
        FROZEN/"turns.json.gz":"b67deade3fc921b297eb58fcc70560fb82670891bc86b59e2cadc8ff982bf044",
        FROZEN/"build.json":"cc78f53a18c1bf2ed411c6b589227c5f041212b00e4df6a724ce06850cb46122",
        FROZEN/"bounds.json.gz":"bbb836559f36f70773d4ba3e40ff81838081b95f611727b7f98b798de5e57951",
        H/"trials/build.py":"c651723a9eeef1326699e8b5c6fb33f410e54b0874a432c74366c84c6598b95c",
        H/"trials/probe.c":"ee3c3a97ddce77c27d6b76e6f0d605ef7b34cd0535f4a2004ab0f51a16aa6e3a",
        H/"match/mac_driver.py":"0154e575b95e72c82453bec42500b3383ac75cab3d1d5715f5defb8b91232f7f",
        H.parent/"maxplus":"27de9d7ea60c2cdc563c4cc5924803f7bc1302cfee590518334ce83095da23c3"}
    assert Path(build.__file__)==H/"trials/build.py"
    for p,h in locks.items():
        assert digest(p)==h,p
    for line in (REPLY/"SHA256SUMS").read_text().splitlines():
        h,f=line.split("  ",1)
        assert digest(REPLY/f)==h,f
    assert sp.check_output(["podman","image","inspect","--format","{{.Digest}}",IMAGE],text=True).strip()==RETRO
    WORK.mkdir(exist_ok=True,parents=True)
    OUT.mkdir(exist_ok=True)
    return dict({p.name:h for p,h in locks.items()},retro=RETRO,baseline=digest(X/"manifest.json"),
                builder=digest(HERE/"disks.py"),guard=digest(HERE/"guarded_podman.py"))


def source(name):
    old=X/"heracles/engine/search.c"
    if name=="shadow":
        text=install(None,None,"")
        text=edit(text,"    int eligible;\n","")
        text=edit(text,"    eligible = "+ELIGIBLE+";\n","")
        diff="".join(difflib.unified_diff(old.read_text().splitlines(True),text.splitlines(True),
                  "a/heracles/engine/search.c","b/heracles/engine/search.c"))
        patch=OUT/"shadow.patch"
        if not patch.exists():
            with patch.open("x") as f:
                f.write(diff)
        assert patch.read_text()==diff
        return patch,None,sha(text.encode())
    policy=name.removeprefix("bounded-")
    p=load(FROZEN/"build.json")["arms"][policy]
    patch=FROZEN/(policy+".patch")
    if name=="X":
        return None,None,p["source"]
    assert digest(patch)==p["patch"]
    if policy==name:
        return patch,None,p["source"]
    b=load(FROZEN/"bounds.json.gz")["arms"][policy]["files"]
    extra=FROZEN/(name+".patch")
    assert digest(extra)==b[extra.name]
    return patch,extra,b[name+".c"]


def path(k):
    return X if k=="X" else WORK/k


def create(k):
    patch,extra,expected=source(k)
    with tempfile.TemporaryDirectory(dir="/tmp/opencode") as temp:
        tmp=Path(temp)
        root=tmp/"heracles"
        for folder in ("engine","mac"):
            shutil.copytree(X/"heracles"/folder,root/folder)
        sp.run(["git","apply",str(patch)],cwd=tmp,check=True)
        if extra:
            sp.run(["git","apply",str(extra)],cwd=root/"engine",check=True)
        assert digest(root/"engine/search.c")==expected
        # This process only edits its own environment, never the installed build tools.
        old=os.environ.copy()
        try:
            exe=tmp/"podman"
            shutil.copyfile(HERE/"guarded_podman.py",exe)
            exe.chmod(0o700)
            sys6=tmp/"boot"
            sys6.mkdir()
            os.environ.update(SYS6_BASE=shutil.copy(SYS6,sys6),AUTOLAUNCH="1",
                              R13_PODMAN=shutil.which("podman"),PATH=str(tmp)+":"+old["PATH"])
            build.HOME,build.OUT=root,WORK
            build.build(k,[],True)
        finally:
            os.environ.clear()
            os.environ.update(old)


def inspect(k):
    folder=path(k)
    patch,extra,expected=source(k)
    m=load(folder/"manifest.json")
    assert not m["flags"]
    reference=load(X/"manifest.json")["source"]
    assert m["source"]=={**reference,"heracles/engine/search.c":expected}
    for f,h in m["source"].items():
        assert digest(folder/f)==h
    disk=(folder/"mac.dsk").read_bytes()
    assert len(disk)==819200 and sha(disk)==m["disk"] and disk[90:99]==b"\x08Heracles"
    assert disk[1024:1026]==b"BD" and disk[:2]==b"LK"
    free=int.from_bytes(disk[1044:1048],"big")*int.from_bytes(disk[1058:1060],"big")
    assert free==m["free"] and free>=4096
    raw=(folder/"heracles/build/Heracles.bin").read_bytes()
    n=int.from_bytes(raw[87:91],"big")
    assert raw[83:87]==bytes(4) and n and len(raw)==128+((n+127)//128)*128
    elf=folder/"heracles/build/cmake/Heracles.code.bin.gdb"
    syms=sp.check_output(["nm","-Sn",elf],text=True)
    fields={"g_mask","g_mailbox","g_ctx","g_eval_tt","search_go"}
    symbols={v[3]:[int(v[0],16),int(v[1],16)] for line in syms.splitlines()
             if len(v:=line.split())==4 and v[3] in fields}
    assert fields==symbols.keys() and symbols["g_eval_tt"][1]==262144
    ram=0 if k in ("X","scale") else 14336 if extra else 12288
    assert symbols["g_ctx"][1]==0x1c2be+ram
    assert digest(folder/"uci")==m["uci"]
    guarded=None
    if k!="X":
        log=(folder/"build.log").read_text()
        guarded,=[line.split(": ",1)[1] for line in log.splitlines() if line.startswith("verified before compilation: ")]
        assert "/heracles-recursive.slice/heracles-recursive-job-" in guarded
    return dict(disk=m["disk"],free=free,app=sha(raw[128:128+n]),bytes=n,ram=ram,symbols=symbols,
                manifest=digest(folder/"manifest.json"),source=expected,elf=digest(elf),guarded=guarded,
                patches={p.name:digest(p) for p in (patch,extra) if p})


if __name__=="__main__":
    locks=pins()
    for k in ARMS:
        if not path(k).exists():
            create(k)
        summary=inspect(k)
        dest=OUT/(k+"-disk.json")
        record=dict(inputs=locks,**summary)
        if dest.exists():
            assert record==load(dest)
        else:
            save(dest,record)
        print(k,summary["bytes"],summary["ram"],summary["free"],flush=True)
