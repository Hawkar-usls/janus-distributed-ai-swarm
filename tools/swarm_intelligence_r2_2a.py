"""R2.2A: frozen native parent and independently calibrated specialist routing.
Reuses exact R2.2 weights. No new gradient updates, no production authority.
Only narrow recognized query templates may route; format comes from request.
"""
import argparse,json,random,sys,time,re
from pathlib import Path
from collections import Counter
import torch
from swarm_intelligence_r2_2 import (PIN,SOURCE,HISTORY,GROUPS,OWNERS,load,candidate,
    answers,anchor,statehash,protected,filehash,canon,sha,write,require)
PINS={"0":"ab955a0ffcada3372203b79a074de91a7547f43be1224712d9e4ad3890682560",
      "1":"1d9b606b406601922a3e57ec7e052d004a00af67e5272371ecbefbc0c84d22a8",
      "central":"3e199c443575c8a7046fb17b0cdaffc00ea2374c0c268b760984f5ff53ed554b"}
MODES=("free","forced")
SPLITS={"cal":(100,150,2026120711),"conf":(150,200,2026120712),"held":(200,250,2026120713)}
QUERIES={"Value of x?":"lookup","x+y?":"addition","x>y? 1=yes,0=no.":"comparison","Value of z? ?=absent.":"missing"}
def group(r):
    # No gold labels or supplied group metadata used by router.
    if set(r["doc"])!={"x","y"} or any(type(v) is not int for v in r["doc"].values()):return None
    return QUERIES.get(r["q"])
def rows(phase):
    lo,hi,seed=SPLITS[phase];rng=random.Random(seed);out=[]
    for q,g in QUERIES.items():
        used=set()
        for i in range(24):
            while True:
                a,b=rng.sample(range(lo,hi),2)
                if (a,b) not in used:used.add((a,b));break
            gold={"lookup":str(a),"addition":str(a+b),"comparison":str(int(a>b)),"missing":"?"}[g]
            opts=list(dict.fromkeys([gold,str(a),str(b),str(a+b),"0","1","?","999"]))[:4]
            opts.remove(gold);rng.shuffle(opts);opts.insert(i%4,gold)
            out.append({"doc":{"x":a,"y":b},"q":q,"gold":gold,"options":opts,"group":g})
    return out
def collect(models,rs,T):
    out=[]
    for r in rs:
        start=time.process_time()
        vals={k:answers(m,r,T) for k,m in models.items()}
        out.append({"task":r,"route_group":group(r),"answers":vals,"evaluation_cpu_seconds":time.process_time()-start})
    return out
def pair(rs,mode,name):
    key=mode+"_correct";w=l=0
    for r in rs:
        a=r["answers"]["base"][key];b=r["answers"][name][key]
        w+=int(b and not a);l+=int(a and not b)
    return {"wins":w,"losses":l,"gain":w-l,"n":len(rs)}
def plan(cal,conf):
    require(cal and conf,"EMPTY_CALIBRATION")
    policy={};trace={}
    for g in GROUPS:
        for mode in MODES:
            c=[r for r in cal if r["route_group"]==g];v=[r for r in conf if r["route_group"]==g]
            scores={n:pair(c,mode,n) for n in ("worker0","worker1")}
            valid=[n for n,s in scores.items() if s["gain"]>=2 and s["losses"]==0]
            chosen=max(valid,key=lambda n:(scores[n]["gain"],n)) if valid else "base"
            check=pair(v,mode,chosen)
            admitted=chosen if chosen!="base" and check["gain"]>=2 and check["losses"]==0 else "base"
            k=g+":"+mode;policy[k]=admitted
            trace[k]={"cal":scores,"candidate":chosen,"confirmation":check,"admitted":admitted}
    return policy,trace
def route(r,mode,policy,protected_request=False):
    if protected_request:return "base"
    g=group(r)
    return policy.get(str(g)+":"+mode,"base")
def summarize(rs,policy):
    metrics={k:{mode:Counter() for mode in MODES} for k in ("base","worker0","worker1","central","fixed","protected_router")}
    for r in rs:
        for mode in MODES:
            g=r["route_group"];key=mode+"_correct";a=r["answers"]["base"][key]
            selected=route(r["task"],mode,policy)
            choices={k:k for k in ("base","worker0","worker1","central")}
            choices["fixed"]="worker"+str(OWNERS[g]) if g in OWNERS else "base"
            choices["protected_router"]=selected
            r.setdefault("selected",{})[mode]=selected
            for name,n in choices.items():
                b=r["answers"][n][key]
                metrics[name][mode].update(total=1,correct=int(b),lost=int(a and not b),gained=int(b and not a),specialist_calls=int(n in ("worker0","worker1")))
    return metrics
def main():
    ap=argparse.ArgumentParser();ap.add_argument("--root");ap.add_argument("--history");ap.add_argument("--workers");ap.add_argument("--out");a=ap.parse_args()
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.manual_seed(20261207);torch.use_deterministic_algorithms(True)
    base,T,p=load(a.root);h=statehash(base)
    models={"base":base}
    for arm,name in (("0","worker0"),("1","worker1"),("central","central")):
        folder=Path(a.workers)/("worker-"+arm)
        require(filehash(folder/"candidate.pt")==PINS[arm],"EXACT_R22_WEIGHT_PIN")
        models[name],_=candidate(base,folder,arm,T)
    sys.path.insert(0,str(Path(a.history).resolve()/"research/native_heritage"))
    from native_baseline_r71a import build,historical
    old=build(202611242130)+historical(json.loads((Path(a.root)/"janus_model/state/JANUS_MODEL_STATE.json").read_bytes()))
    cal=collect(models,rows("cal"),T);conf=collect(models,rows("conf"),T)
    policy,trace=plan(cal,conf)
    held=collect(models,rows("held"),T);ret=collect(models,old,T)
    scores={"held":summarize(held,policy),"old":summarize(ret,policy)}
    raw=(Path(a.root)/"janus_model/eval/JANUS_ANCHOR_EVAL-v1.txt").read_bytes()
    # Language traffic explicitly uses original model; not a specialist retention claim.
    baseline=anchor(base,raw);routed_anchor=anchor(models[route({"doc":{},"q":"language"},"free",policy)],raw)
    require(baseline==routed_anchor and statehash(base)==h and filehash(p)==PIN,"PARENT_OR_ANCHOR")
    require(all(route(r["task"],m,policy,True)=="base" for r in held+ret for m in MODES),"PROTECTED_PATH")
    require(route({"doc":{"x":1,"y":2},"q":"unknown"},"free",policy)=="base","UNKNOWN_PATH")
    g=scores["held"]["protected_router"];b=scores["held"]["base"];o=scores["old"]["protected_router"]
    safe=all(g[m]["lost"]==o[m]["lost"]==0 for m in MODES)
    benefit=g["free"]["correct"]>b["free"]["correct"] and g["free"]["specialist_calls"]>0
    central=g["free"]["correct"]>scores["held"]["central"]["free"]["correct"]
    fixed=g["free"]["correct"]>=scores["held"]["fixed"]["free"]["correct"]
    result={"schema":"janus.swarm.r2.2a.protected","source_run":47715895768,"parent":PIN,"candidate_pins":PINS,
      "policy":policy,"calibration_trace":trace,"metrics":scores,"anchor_base":baseline,"anchor_protected_path":routed_anchor,
      "parent_unchanged":True,"protected_route_exact":True,"safe_on_measured_tasks":safe,"benefit":benefit,
      "strict_central_superiority":central,"fixed_router_noninferiority":fixed,
      "protected_specialization_objective":safe and benefit,"full_collective_objective":safe and benefit and central and fixed,
      "new_gradient_steps":0,"native_admission":"HOLD","gs_delta":None,"provider_calls":0,
      "scope":"synthetic narrow templates and explicit format routing; one seed per split; old disclosed retention; language routes to parent; not general retention or native AURA"}
    out=Path(a.out);out.mkdir(parents=True,exist_ok=False)
    write(out/"records.json",{"cal":cal,"conf":conf,"held":held,"old":ret})
    result["records_sha256"]=filehash(out/"records.json");write(out/"report.json",result)
    print("SWARM_R22A_RESULT="+json.dumps(result,sort_keys=True))
if __name__=="__main__":main()
