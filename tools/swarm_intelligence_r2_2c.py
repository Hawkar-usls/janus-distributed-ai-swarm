"""R2.2C: conflict-aware native shadow training. Same accepted R2.2 parent
specialists as R2.2B, fresh data, matched replay and KL controls, and projected
SGD update with a retention-loss acceptance check. No production authority."""
import argparse,json,random,sys,time
from pathlib import Path
from collections import Counter
import torch
import torch.nn.functional as F
import unittest
from swarm_intelligence_r2_2 import (PIN,GROUPS,OWNERS,load,candidate,answers,anchor,
    statehash,protected,filehash,canon,sha,write,require,sequence,make_rows)
from swarm_intelligence_r2_2a import PINS,group,MODES
SPLITS={"train":(450,500,2026120731),"cal":(500,550,2026120732),
        "conf":(550,600,2026120733),"held":(600,650,2026120734)}
QUERIES={"lookup":"Value of x?","addition":"x+y?","comparison":"x>y? 1=yes,0=no.","missing":"Value of z? ?=absent."}
OLD_ROUTE={"comparison:free":"old0","missing:free":"old1"}
VARIANTS=("replay","distill","project")
LR=0.001
KL_WEIGHT=1.0
EPS=1e-10
BACKTRACK=4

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
    random.Random(2026120735+node).shuffle(new);random.Random(2026120737+node).shuffle(old)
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

def flatgrads(loss,params,retain_graph=False):
    return torch.cat([g.detach().reshape(-1) for g in torch.autograd.grad(loss,params,retain_graph=retain_graph)])
def project(g,r):
    dot=torch.dot(g,r);norm=torch.dot(r,r)
    if float(dot)<0 and float(norm)>EPS:
        return g-dot/norm*r
    return g.clone()
def apply(params,delta):
    with torch.no_grad():
        i=0
        for v in params:
            n=v.numel();v.add_(delta[i:i+n].view_as(v));i+=n
def restore_params(params,values):
    with torch.no_grad():
        for v,saved in zip(params,values):v.copy_(saved)
def retention(m,xo,yo,xl,yl,target,bl):
    zo,_=m(xo);zl,_=m(xl)
    return ce(zo,yo)+0.25*ce(zl,yl)+kl(zo,target,yo!=-100)+kl(zl,bl,yl!=-100)
def train(root,workers,arm,out):
    base,T,p=load(root);bh=statehash(base);teacher=oldmodel(base,T,workers,arm);ph=statehash(teacher)
    ps=[plans(0,T),plans(1,T)]
    plan=ps[int(arm)] if arm!="central" else [b for pair in zip(*ps) for b in pair]
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    for variant in VARIANTS:
        m=type(base)(base.config);m.load_state_dict(teacher.state_dict(),strict=True);m.eval()
        for n,v in m.named_parameters():v.requires_grad_(n.startswith("blocks.layers.1.") or n.startswith("norm."))
        params=[v for v in m.parameters() if v.requires_grad]
        diagnostics=[];accepted=0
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
            oldloss=ce(zo,yo)+0.25*ce(zl,yl)+KL_WEIGHT*kd
            loss=supervised+(0.0*kd if variant=="replay" else KL_WEIGHT*kd)
            require(bool(loss.isfinite()),"LOSS")
            gn=flatgrads(ce(zn,yn),params,True)
            gr=flatgrads(oldloss,params,True)
            raw=flatgrads(loss,params)
            dot=float(torch.dot(gn,gr));cos=dot/max(EPS,float(gn.norm()*gr.norm()))
            candidate=project(gn,gr)+gr if variant=="project" else raw
            candidate=candidate/max(1.0,float(candidate.norm()))
            require(bool(torch.isfinite(candidate).all()),"GRADIENT")
            postdot=float(torch.dot(candidate,gr))
            require(variant!="project" or postdot>=-1e-7,"PROJECTED_CONFLICT")
            saved=[v.detach().clone() for v in params]
            before=float(oldloss.detach());after=None;used=0.0
            for attempt in range(BACKTRACK if variant=="project" else 1):
                restore_params(params,saved)
                step_lr=LR/(2**attempt)
                apply(params,-step_lr*candidate)
                with torch.no_grad():
                    after=float(retention(m,xo,yo,xl,yl,target,bl))
                if variant!="project" or after<=before+1e-7:
                    used=step_lr;accepted+=1;break
            if used==0.0:
                restore_params(params,saved);after=before
            diagnostics.append({"step":step,"dot":dot,"cosine":cos,"postdot":postdot,
              "retention_before":before,"retention_after":after,"step_lr":used,
              "backtracking_attempts":attempt+1,"conflict":dot<0})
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
           "protected_unchanged":True,"gradient_diagnostics":diagnostics,
           "accepted_steps":accepted,"conflicting_steps":sum(d["conflict"] for d in diagnostics),
           "retention_increase_steps":sum(d["retention_after"]>d["retention_before"]+1e-7 for d in diagnostics)}
        write(dest/"receipt.json",r);print("R22C_TRAIN="+json.dumps(r,sort_keys=True),flush=True)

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
        a,*others=[r for r in receipts if r["arm"]==arm]
        require(all(a["plan_sha256"]==b["plan_sha256"] and a["tokens"]==b["tokens"] for b in others),"MATCHED_VARIANT")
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
    g=scores["held"]["project_router"];o=scores["old"]["project_router"]
    safe=all(x[m]["lost_vs_r22a"]==x[m]["lost_vs_base"]==0 for x in (g,o) for m in MODES)
    benefit=sum(g[m]["correct"] for m in MODES)>sum(scores["held"]["r22a"][m]["correct"] for m in MODES)
    superior=g["free"]["correct"]>max(scores["held"][k]["free"]["correct"] for k in ("distillcentral","replaycentral","projectcentral","replay_router","distill_router"))
    require(statehash(base)==h and filehash(p)==PIN,"PARENT_CHANGED")
    result={"schema":"janus.swarm.r2.2c.conflict","source_run":47715895768,"parent":PIN,"receipts":receipts,
      "policies":policies,"calibration_trace":traces,"metrics":scores,"anchor_nll":nll,"individual_retention":individual,
      "router_safe":safe,"router_gain":benefit,"strict_superiority":superior,
      "direct_specialist_retention":all(individual["project"+a]["preserved"] for a in ("0","1")),
      "full_objective":safe and benefit and superior and all(individual["project"+a]["preserved"] for a in ("0","1")),
      "parent_unchanged":True,"native_admission":"HOLD","gs_delta":None,"provider_calls":0,
      "projection_gate":all(r["retention_increase_steps"]==0 for r in receipts if r["variant"]=="project"),
      "scope":"same R2.2 accepted-reference predecessors, fresh numeric cohorts; plain SGD all arms; equal planned steps/data, projection backtracking adds forwards; local retention surrogate not a guarantee of functional retention; no native organs"}
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    write(out/"records.json",{"cal":cal,"conf":conf,"held":held,"old":ret});result["records_sha256"]=filehash(out/"records.json")
    write(out/"report.json",result);print("SWARM_R22C_RESULT="+json.dumps(result,sort_keys=True),flush=True)
class ProjectionSnap(unittest.TestCase):
    def test_conflict(self):
        a=torch.tensor([-2.,1.]);b=torch.tensor([1.,0.])
        self.assertTrue(torch.allclose(project(a,b),torch.tensor([0.,1.])))
    def test_agree(self):
        a=torch.tensor([2.,1.]);b=torch.tensor([1.,0.])
        self.assertTrue(torch.equal(project(a,b),a))
    def test_zero(self):
        a=torch.tensor([2.,1.]);self.assertTrue(torch.equal(project(a,torch.zeros(2)),a))
    def test_restore(self):
        a=torch.nn.Parameter(torch.tensor([1.,2.]));saved=[a.detach().clone()]
        apply([a],torch.tensor([1.,-1.]));restore_params([a],saved)
        self.assertTrue(torch.equal(a,saved[0]))
def main():
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.manual_seed(20261207);torch.use_deterministic_algorithms(True)
    p=argparse.ArgumentParser();p.add_argument("command",choices=["train","exam","snap"]);p.add_argument("--root")
    p.add_argument("--workers");p.add_argument("--arm",choices=["0","1","central"]);p.add_argument("--trained");p.add_argument("--history");p.add_argument("--out");a=p.parse_args()
    if a.command=="snap":
        run=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(ProjectionSnap))
        raise SystemExit(0 if run.wasSuccessful() else 1)
    if a.command=="train":train(a.root,a.workers,a.arm,a.out)
    else:exam(a.root,a.history,a.workers,a.trained,a.out)
if __name__=="__main__":main()
