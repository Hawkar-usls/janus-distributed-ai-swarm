"""R2.2B: continued native shadow training with replay and parent/predecessor
distillation. Equal new/replay inputs and optimizer budgets within each pair.
One bounded experiment; no live organ authority or production promotion."""
import argparse,json,random,sys,time
from pathlib import Path
from collections import Counter
import torch
import torch.nn.functional as F
from swarm_intelligence_r2_2 import (PIN,GROUPS,OWNERS,load,candidate,answers,anchor,
    statehash,protected,filehash,canon,sha,write,require,sequence,make_rows)
from swarm_intelligence_r2_2a import PINS,group,MODES
SPLITS={"train":(250,300,2026120721),"cal":(300,350,2026120722),
        "conf":(350,400,2026120723),"held":(400,450,2026120724)}
QUERIES={"lookup":"Value of x?","addition":"x+y?","comparison":"x>y? 1=yes,0=no.","missing":"Value of z? ?=absent."}
OLD_ROUTE={"comparison:free":"old0","missing:free":"old1"}
VARIANTS=("replay","distill")
LR=0.00015
KL_WEIGHT=1.0

def rows(phase):
    lo,hi,seed=SPLITS[phase];rng=random.Random(seed);out=[]
    for g in GROUPS:
        used=set()
        for i in range(32 if phase=="train" else 24):
            while True:
                a,b=rng.sample(range(lo,hi),2)
                if (a,b) not in used:used.add((a,b));break
            gold={"lookup":str(a),"addition":str(a+b),"comparison":str(int(a>b)),"missing":"?"}[g]
            opts=list(dict.fromkeys([gold,str(a),str(b),str(a+b),"0","1","?","999"]))[:4]
            opts.remove(gold);rng.shuffle(opts);opts.insert(i%4,gold)
            out.append(dict(doc={"x":a,"y":b},q=QUERIES[g],gold=gold,options=opts,group=g))
    return out

def oldmodel(base,T,workers,arm):
    folder=Path(workers)/("worker-"+arm)
    require(filehash(folder/"candidate.pt")==PINS[arm],"PREDECESSOR_PIN")
    return candidate(base,folder,arm,T)[0]

def plans(node,T):
    new=[sequence(r,f,T) for r in rows("train") if OWNERS[r["group"]]==node for f in (False,True)]
    old=[(sequence(r,f,T),f) for r in make_rows("train") if OWNERS[r["group"]]==node for f in (False,True)]
    random.Random(2026120725+node).shuffle(new);random.Random(2026120727+node).shuffle(old)
    # Replay includes prior gold answers. Forced format distills frozen parent;
    # free format distills predecessor. Language replay is distinct synthetic text.
    result=[]
    for i in range(32):
        text=["A record can contain an observation or an unknown value.",
              "Preserve evidence and distinguish a claim from a verified fact.",
              "A model can learn from a new example without deleting its history.",
              "A failed experiment is a result, not an instruction."][(i+node)%4]
        seq=T.encode(text,bos=True,eos=True)
        result.append({"new":new[i*4:(i+1)*4],"old":old[i*4:(i+1)*4],
                       "language":(seq[:-1],seq[1:])})
    require(len(new)==len(old)==128,"PLAN")
    return result

def padded(seq):
    n=max(len(x) for x,y in seq)
    x=torch.tensor([a+[0]*(n-len(a)) for a,b in seq])
    y=torch.tensor([b+[-100]*(n-len(b)) for a,b in seq])
    return x,y

def ce(z,y):return F.cross_entropy(z.reshape(-1,258),y.reshape(-1),ignore_index=-100)
def kl(z,t,mask):
    return F.kl_div(F.log_softmax(z[mask],dim=-1),F.softmax(t[mask],dim=-1),reduction="batchmean")

def train(root,workers,arm,out):
    base,T,p=load(root);bh=statehash(base);teacher=oldmodel(base,T,workers,arm);ph=statehash(teacher)
    ps=[plans(0,T),plans(1,T)]
    plan=ps[int(arm)] if arm!="central" else [b for pair in zip(*ps) for b in pair]
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    for variant in VARIANTS:
        m=type(base)(base.config);m.load_state_dict(teacher.state_dict(),strict=True);m.eval()
        for n,v in m.named_parameters():v.requires_grad_(n.startswith("blocks.layers.1.") or n.startswith("norm."))
        params=[v for v in m.parameters() if v.requires_grad];opt=torch.optim.AdamW(params,lr=LR)
        cpu=time.process_time();wall=time.perf_counter();trace=[];tokens=Counter()
        for step,b in enumerate(plan):
            xn,yn=padded(b["new"]);xo,yo=padded([x for x,f in b["old"]]);xl,yl=padded([b["language"]])
            zn,_=m(xn);zo,_=m(xo);zl,_=m(xl)
            with torch.no_grad():
                bp,_=base(xo);op,_=teacher(xo);bl,_=base(xl)
                flags=torch.tensor([f for x,f in b["old"]])[:,None,None]
                target=torch.where(flags,bp,op)
            kd=kl(zo,target,yo!=-100)+kl(zl,bl,yl!=-100)
            supervised=ce(zn,yn)+ce(zo,yo)+0.25*ce(zl,yl)
            loss=supervised+(KL_WEIGHT*kd if variant=="distill" else 0.0*kd)
            require(bool(loss.isfinite()),"LOSS")
            opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(params,1.0);opt.step()
            tokens.update(new=int((yn!=-100).sum()),replay=int((yo!=-100).sum()),language=int((yl!=-100).sum()))
            if step in (0,len(plan)-1):trace.append(dict(step=step,ce=float(supervised.detach()),kl=float(kd.detach()),loss=float(loss.detach())))
        require(statehash(base)==bh and statehash(teacher)==ph and protected(m)==protected(base)
                and statehash(m)!=ph and filehash(p)==PIN,"IMMUTABILITY")
        dest=out/variant;dest.mkdir()
        torch.save({"config":m.config.to_dict(),"model_state":m.state_dict()},dest/"candidate.pt")
        r={"arm":arm,"variant":variant,"parent":PIN,"predecessor":PINS[arm],"predecessor_tensor_sha256":ph,
           "candidate_sha256":filehash(dest/"candidate.pt"),"tensor_sha256":statehash(m),"plan_sha256":sha(canon(plan)),
           "steps":len(plan),"new_examples":len(plan)*4,"replay_examples":len(plan)*4,"language_examples":len(plan),
           "tokens":dict(tokens),"trace":trace,"cpu_seconds":time.process_time()-cpu,"wall_seconds":time.perf_counter()-wall,
           "protected_unchanged":True}
        write(dest/"receipt.json",r);print("R22B_TRAIN="+json.dumps(r,sort_keys=True),flush=True)

def restore(base,T,workers,trained,arm,variant):
    d=Path(trained)/("next-"+arm)/variant;r=json.loads((d/"receipt.json").read_bytes())
    ps=[plans(0,T),plans(1,T)];plan=ps[int(arm)] if arm!="central" else [b for pair in zip(*ps) for b in pair]
    prior=oldmodel(base,T,workers,arm)
    require(r["arm"]==arm and r["variant"]==variant and r["parent"]==PIN and r["predecessor"]==PINS[arm]
      and r["predecessor_tensor_sha256"]==statehash(prior) and r["steps"]==len(plan)
      and r["plan_sha256"]==sha(canon(plan)) and filehash(d/"candidate.pt")==r["candidate_sha256"],"RECEIPT")
    x=torch.load(d/"candidate.pt",map_location="cpu",weights_only=True)
    require(x["config"]==base.config.to_dict(),"CONFIG")
    m=type(base)(base.config);m.load_state_dict(x["model_state"],strict=True);m.eval()
    require(statehash(m)==r["tensor_sha256"] and protected(m)==protected(base)
      and all(bool(v.isfinite().all()) for v in m.state_dict().values()),"TENSORS")
    return m,r

def incumbent(r,mode):return OLD_ROUTE.get(str(group(r))+":"+mode,"base")
def collect(models,rs,T):
    return [{"task":r,"group":group(r),"answers":{k:answers(m,r,T) for k,m in models.items()}} for r in rs]
def paired(rs,mode,name,against=None):
    k=mode+"_correct";w=l=0
    for r in rs:
        a=r["answers"][against or incumbent(r["task"],mode)][k];b=r["answers"][name][k]
        w+=int(b and not a);l+=int(a and not b)
    return {"wins":w,"losses":l,"gain":w-l,"n":len(rs)}
def policy(cal,conf,variant):
    result={};trace={}
    for g in GROUPS:
        for mode in MODES:
            key=g+":"+mode;c=[r for r in cal if r["group"]==g];v=[r for r in conf if r["group"]==g]
            cand=[variant+"0",variant+"1"];scores={n:paired(c,mode,n) for n in cand}
            good=[n for n in cand if scores[n]["gain"]>=2 and scores[n]["losses"]==0]
            chosen=max(good,key=lambda n:(scores[n]["gain"],n)) if good else None
            check=paired(v,mode,chosen) if chosen else None
            if chosen and check["gain"]>=2 and check["losses"]==0:result[key]=chosen
            trace[key]={"cal":scores,"chosen":chosen,"confirmation":check,"admitted":result.get(key)}
    return result,trace
def summary(rs,policies):
    out={}
    for r in rs:
        for mode in MODES:
            k=mode+"_correct";g=r["group"];key=str(g)+":"+mode
            old=incumbent(r["task"],mode);old_ok=r["answers"][old][k];base_ok=r["answers"]["base"][k]
            choices={n:n for n in r["answers"]}
            choices["r22a"]=old
            for variant,p in policies.items():choices[variant+"_router"]=p.get(key,old)
            for label,n in choices.items():
                ok=r["answers"][n][k];c=out.setdefault(label,{}).setdefault(mode,Counter())
                c.update(total=1,correct=int(ok),lost_vs_base=int(base_ok and not ok),
                         lost_vs_r22a=int(old_ok and not ok),gained_vs_r22a=int(ok and not old_ok))
    return out
def exam(root,history,workers,trained,out):
    base,T,p=load(root);h=statehash(base);models={"base":base};receipts=[]
    for arm,suffix in (("0","0"),("1","1"),("central","central")):
        models["old"+suffix]=oldmodel(base,T,workers,arm)
        for v in VARIANTS:
            models[v+suffix],r=restore(base,T,workers,trained,arm,v);receipts.append(r)
    for v in VARIANTS:
        a,b,c=[r for r in receipts if r["variant"]==v]
        for key in ("steps","new_examples","replay_examples","language_examples"):
            require(a[key]+b[key]==c[key],"MATCHED_"+key)
        require(all(a["tokens"][k]+b["tokens"][k]==c["tokens"][k] for k in a["tokens"]),"MATCHED_TOKENS")
    for arm in ("0","1","central"):
        a,b=[r for r in receipts if r["arm"]==arm]
        require(a["plan_sha256"]==b["plan_sha256"] and a["tokens"]==b["tokens"],"MATCHED_VARIANT")
    sys.path.insert(0,str(Path(history).resolve()/"research/native_heritage"))
    from native_baseline_r71a import build,historical
    old=build(202611242130)+historical(json.loads((Path(root)/"janus_model/state/JANUS_MODEL_STATE.json").read_bytes()))
    cal=collect(models,rows("cal"),T);conf=collect(models,rows("conf"),T)
    policies={};traces={}
    for v in VARIANTS:policies[v],traces[v]=policy(cal,conf,v)
    held=collect(models,rows("held"),T);ret=collect(models,old,T)
    scores={"held":summary(held,policies),"old":summary(ret,policies)}
    raw=(Path(root)/"janus_model/eval/JANUS_ANCHOR_EVAL-v1.txt").read_bytes()
    nll={k:anchor(m,raw) for k,m in models.items()}
    individual={}
    for v in VARIANTS:
        for arm in ("0","1","central"):
            name=v+arm;oldname="old"+arm
            loss={s:{mode:paired(rs,mode,name,oldname)["losses"] for mode in MODES} for s,rs in (("held",held),("old",ret))}
            parent_loss={s:{mode:paired(rs,mode,name,"base")["losses"] for mode in MODES} for s,rs in (("held",held),("old",ret))}
            individual[name]={"loss_vs_predecessor":loss,"loss_vs_parent":parent_loss,"anchor_delta_vs_parent":nll[name]-nll["base"],
                "anchor_delta_vs_predecessor":nll[name]-nll[oldname],
                "preserved":all(n==0 for x in loss.values() for n in x.values()) and nll[name]<=nll["base"]+0.01
                and nll[name]<=nll[oldname]+0.01 and all(n==0 for x in parent_loss.values() for n in x.values())}
    g=scores["held"]["distill_router"];o=scores["old"]["distill_router"]
    safe=all(x[m]["lost_vs_r22a"]==x[m]["lost_vs_base"]==0 for x in (g,o) for m in MODES)
    benefit=sum(g[m]["correct"] for m in MODES)>sum(scores["held"]["r22a"][m]["correct"] for m in MODES)
    superior=g["free"]["correct"]>max(scores["held"][k]["free"]["correct"] for k in ("distillcentral","replaycentral","replay_router"))
    require(statehash(base)==h and filehash(p)==PIN,"PARENT_CHANGED")
    result={"schema":"janus.swarm.r2.2b.selective","source_run":47715895768,"parent":PIN,"receipts":receipts,
      "policies":policies,"calibration_trace":traces,"metrics":scores,"anchor_nll":nll,"individual_retention":individual,
      "router_safe":safe,"router_gain":benefit,"strict_superiority":superior,
      "direct_specialist_retention":all(individual["distill"+a]["preserved"] for a in ("0","1")),
      "full_objective":safe and benefit and superior and all(individual["distill"+a]["preserved"] for a in ("0","1")),
      "parent_unchanged":True,"native_admission":"HOLD","gs_delta":None,"provider_calls":0,
      "scope":"one-seed narrow synthetic shadow tasks; no native organs, no general retention; replay-only control with same inputs and teacher forward, not equal FLOPs"}
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    write(out/"records.json",{"cal":cal,"conf":conf,"held":held,"old":ret});result["records_sha256"]=filehash(out/"records.json")
    write(out/"report.json",result);print("SWARM_R22B_RESULT="+json.dumps(result,sort_keys=True),flush=True)
def main():
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.manual_seed(20261207);torch.use_deterministic_algorithms(True)
    p=argparse.ArgumentParser();p.add_argument("command",choices=["train","exam"]);p.add_argument("--root",required=True)
    p.add_argument("--workers",required=True);p.add_argument("--arm",choices=["0","1","central"]);p.add_argument("--trained");p.add_argument("--history");p.add_argument("--out",required=True);a=p.parse_args()
    if a.command=="train":train(a.root,a.workers,a.arm,a.out)
    else:exam(a.root,a.history,a.workers,a.trained,a.out)
if __name__=="__main__":main()
