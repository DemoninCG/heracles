"""One-shot, text-only architecture proposals; no tools or executable output."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import subprocess as sp
import sys

from common import ROOT, OUT, digest, lab, load, pins, save
from round import MODELS, generate, sha

FACTS={
    "depth":"effective remaining search depth, 3/4/5/6+",
    "ply":"distance from root, 1/2/3/4+",
    "order":"this is legal move number 1/2/3/4+",
    "source":"2*(move equals cached best move) + (capture or promotion)",
    "state":"in check=3, else 1 if static eval improving from two plies ago, else 0",
    "reply":"2*(node in check) + (capture or promotion)",
    "phase":"nonpawn material phase 0..24, bins 0-5/6-11/12-17/18+",
    "raise":"score minus incoming alpha, cut at 8,24,64 cp",
    "room":"beta minus score, cut at 8,24,64 cp",
    "abs":"absolute score, cut at 32,96,256 cp",
    "swing":"score minus static eval, cut at -48,48; in check=3",
    "surprise":"absolute gap between score and TT-adjusted eval, cut at 24,80; in check=3",
    "ahead":"score minus TT-adjusted eval, cut at -24,24; in check=3",
    "cache":"2*(move equals cached best) + (static eval improving from two plies ago)",
}
PROMPT="""Choose inputs to a small learned chess search controller. Return ONLY JSON:
{"features":["a","b","c"],"why":"one sentence predicting both a saving and a risk"}
Replace a,b,c with three different allowed names. The first two 2-bit signals
index a learned 16-byte table producing another 2-bit symbol. The symbol and
third signal index a second learned 16-byte table choosing normal or reduced.
Only select wiring; both tables fitted automatically. No free parameters.

At a non-root principal variation node of depth 3-11, a fully searched move
has just raised alpha without cutting. At the first such event in this node
choose: search all remaining siblings as usual, or reduce the local depth by
one ply for the rest of this node (also changes late move reductions and
stored transposition depth). Original winner fully searched either way.
Inputs refer to the just-validated incumbent and parent. This is iterative
deepening with narrow aspiration windows. No null-window-only nodes.
Training contrasts matched reruns, rewarding saved work, penalizing different
scores and move choices relative to unreduced siblings. Deployment is at
every eligible node. Actual goal: win games on a slow 68000.
Allowed names, each 0..3:
"""+"\n".join(k+": "+s for k,s in FACTS.items())


def run(name,jobs):
    pins()
    folder=OUT/name
    folder.mkdir(exist_ok=False)
    save(folder/"plan.json",dict(jobs=jobs,models=MODELS,time=datetime.now(timezone.utc).isoformat(),
         client=sp.check_output(["opencode","--version"],text=True).strip(),
         files={p.name:digest(p) for p in [ROOT/"proposals.py",ROOT/"R05.md",lab.HERE.parent/"discovery/round.py"]}))
    def ask(k):
        r=generate(**jobs[k])
        save(folder/(k+".json"),r)
        print(k,r.get("text",r.get("error")))
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(ask,jobs))


def calls(name):
    folder=OUT/name
    plan=load(folder/"plan.json")
    for k,j in plan["jobs"].items():
        r=load(folder/(k+".json"))
        body={"model":plan["models"][j["arm"]]}
        if j["arm"] in ("D","G2"):
            body.update(input=[dict(type="text",text=j["text"])],
                        questions=[dict(name="pick",type="choice",instructions=j["instruction"],
                                        choices=[dict(value=i) for i in j["choices"]])])
        else:
            body["prompt"]=j["text"]
            if "choices" in j:
                body["prompt"]+="\n"+j["instruction"]+"\nReturn only one of: "+", ".join(j["choices"])
        s=json.dumps(body,ensure_ascii=False)
        assert (sha(s),len(s.encode()))==(r["request_sha"],r["input_bytes"])
        yield k,j,r


def completed(name):
    jobs={k:(j,r) for k,j,r in calls(name)}
    if (OUT/(name+"-transport")).exists():
        for k,j,r in calls(name+"-transport"):
            pj,pr=jobs[k]
            assert pj==j and pr["request_sha"]==r["request_sha"] and "error" in pr
            jobs[k]=(j,r)
    return jobs


def authors():
    for k,(j,r) in completed("writers").items():
        try:
            data=json.loads(r["text"].strip().removeprefix("```json").removesuffix("```"))
            f=data["features"]
            assert len(f)==len(set(f))==3 and set(f)<=FACTS.keys()
        except (ValueError,KeyError,TypeError,AssertionError):
            continue
        yield k,f


if __name__=="__main__":
    if sys.argv[1]=="writers":
        run("writers",{a:dict(arm=a,text=PROMPT) for a in ("S","L")})
    else:
        name=sys.argv[1]
        fix={k:j for k,j,r in calls(name) if "ModelNotFoundError" in r.get("error","")}
        assert fix
        run(name+"-transport",fix)
