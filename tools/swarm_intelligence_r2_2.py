"""R2.2 native neural shadow exam, not production admission.
Two disjoint worker curricula and a centralized control with exactly the same
examples, format variants and aggregate optimizer steps. Fixed group router
uses known task metadata; not native AURA. All candidates are public synthetic
research outputs. No provider inference, production writes or GS authority.
"""
import argparse,hashlib,json,os,random,sys,time
from pathlib import Path
from collections import Counter
import torch
import torch.nn.functional as F
PIN="06d7e6228ca9aef2dc58eb55fe1c805aa3b66e4f8fb90b0e946ce6af47b1a662"
SOURCE="cbc87263d318dc944b91de91c2473cc4fe81197e"
HISTORY="7d7a95db3e3899307875b1efc5ffb45cc4a717d7"
GROUPS=("lookup","addition","comparison","missing")
OWNERS={"lookup":0,"comparison":0,"addition":1,"missing":1}
STEPS=32
BATCH=4
LR=0.0003

def require(x,m):
    if not x:raise ValueError(m)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def filehash(p):return sha(Path(p).read_bytes())
def write(p,x):Path(p).write_bytes(canon(x)+b"\n")
def load(root):
    root=Path(root).resolve();sys.path.insert(0,str(root))
    from janus_model.model import JanusModelConfig,JanusTinyTransformer,ByteTokenizer,parameter_count
    from janus_model.checkpoint_admission import preflight,checked_config
    p=root/"janus_model/checkpoints/promoted.pt"
    require(p.stat().st_size==1798547 and preflight(p,expected_sha256=PIN)==PIN,"CHECKPOINT_PIN")
    state=json.loads((root/"janus_model/state/JANUS_MODEL_STATE.json").read_bytes())
    require(state["checkpoint_sha256"]==PIN,"STATE_PIN")
    x=torch.load(p,map_location="cpu",weights_only=True)
    cfg=JanusModelConfig.from_dict(checked_config(x["config"]))
    require(cfg.context_length==128,"CONTEXT")
    m=JanusTinyTransformer(cfg);m.load_state_dict(x["model_state"],strict=True)
    require(parameter_count(m)==446208 and all(bool(t.isfinite().all()) for t in m.state_dict().values()),"PARAMETERS")
    return m.eval(),ByteTokenizer,p

def make_rows(phase):
    rng=random.Random({"train":2026120701,"held":2026120702}[phase])
    pool=range(10,50) if phase=="train" else range(50,100)
    n=32 if phase=="train" else 16
    rows=[]
    for g in GROUPS:
        pairs=set()
        for i in range(n):
            while True:
                a,b=rng.sample(pool,2)
                if (a,b) not in pairs: pairs.add((a,b));break
            doc={"x":a,"y":b}
            if g=="lookup":q="Value of x?";gold=str(a)
            elif g=="addition":q="x+y?";gold=str(a+b)
            elif g=="comparison":q="x>y? 1=yes,0=no.";gold=str(int(a>b))
            else:q="Value of z? ?=absent.";gold="?"
            opts=[gold]
            for v in [str(b),str(a),str(a+b),"0","1","?","999"]:
                if v not in opts:opts.append(v)
                if len(opts)==4:break
            opts.remove(gold);rng.shuffle(opts);opts.insert(i%4,gold)
            rows.append(dict(group=g,doc=doc,q=q,gold=gold,options=opts))
    return rows

def prompt(r,forced):
    text="JSON:"+json.dumps(r["doc"],separators=(",",":"))+"\nQ:"+r["q"]
    return text+("\n"+",".join(k+"="+v for k,v in zip("ABCD",r["options"]))+"\nA:" if forced else "\nAnswer:")

def sequence(r,forced,T):
    pre=T.encode(prompt(r,forced),bos=True)
    ans="ABCD"[r["options"].index(r["gold"])] if forced else r["gold"]
    target=T.encode(ans+"\n")
    seq=pre+target
    require(len(seq)<=129,"CONTEXT_FIT")
    return seq[:-1],[-100]*(len(pre)-1)+target

def batches(node,T):
    data=[sequence(r,f,T) for r in make_rows("train") if OWNERS[r["group"]]==node for f in (False,True)]
    random.Random(2026120703+node).shuffle(data)
    require(len(data)==STEPS*BATCH,"DATA_BUDGET")
    return [data[i:i+BATCH] for i in range(0,len(data),BATCH)]

def statehash(m):
    h=hashlib.sha256()
    for name,v in sorted(m.state_dict().items()):
        h.update(name.encode()+b"\x00")
        h.update(v.detach().cpu().contiguous().numpy().tobytes())
    return h.hexdigest()

def protected(m):
    return {n:sha(p.detach().cpu().numpy().tobytes()) for n,p in m.named_parameters()
            if not (n.startswith("blocks.layers.1.") or n.startswith("norm."))}

def train(root,arm,out):
    m,T,p=load(root);parent=statehash(m);guard=protected(m)
    for n,v in m.named_parameters():v.requires_grad_(n.startswith("blocks.layers.1.") or n.startswith("norm."))
    params=[v for v in m.parameters() if v.requires_grad]
    opt=torch.optim.AdamW(params,lr=LR)
    # eval disables dropout but autograd stays enabled; deterministic paired training.
    bs=[batches(0,T),batches(1,T)]
    plan=bs[int(arm)] if arm in ("0","1") else [b for pair in zip(*bs) for b in pair]
    start=time.perf_counter();cpu=time.process_time();losses=[];tokens=0
    for batch in plan:
        n=max(len(x) for x,y in batch)
        x=torch.tensor([a+[0]*(n-len(a)) for a,b in batch])
        y=torch.tensor([b+[-100]*(n-len(b)) for a,b in batch])
        z,_=m(x);loss=F.cross_entropy(z.reshape(-1,258),y.reshape(-1),ignore_index=-100)
        require(bool(loss.isfinite()),"NONFINITE_LOSS")
        opt.zero_grad();loss.backward();torch.nn.utils.clip_grad_norm_(params,1.0);opt.step()
        losses.append(float(loss));tokens+=int((y!=-100).sum())
    require(protected(m)==guard and statehash(m)!=parent and filehash(p)==PIN,"PROTECTED_OR_NO_CHANGE")
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    torch.save({"config":m.config.to_dict(),"model_state":m.state_dict()},out/"candidate.pt")
    receipt={"arm":arm,"parent":PIN,"parent_tensor_sha256":parent,"candidate_tensor_sha256":statehash(m),
        "candidate_sha256":filehash(out/"candidate.pt"),"steps":len(plan),"examples":len(plan)*BATCH,
        "supervised_tokens":tokens,"plan_sha256":sha(canon(plan)),"trainable_parameters":sum(v.numel() for v in params),
        "protected_unchanged":True,"first_loss":losses[0],"last_loss":losses[-1],
        "cpu_seconds":time.process_time()-cpu,"wall_seconds":time.perf_counter()-start}
    write(out/"receipt.json",receipt);print("R22_TRAIN "+json.dumps(receipt,sort_keys=True))

def candidate(base,folder,arm,T):
    folder=Path(folder);r=json.loads((folder/"receipt.json").read_bytes())
    bs=[batches(0,T),batches(1,T)]
    plan=bs[int(arm)] if arm in ("0","1") else [b for pair in zip(*bs) for b in pair]
    require(r["arm"]==arm and r["parent"]==PIN and r["parent_tensor_sha256"]==statehash(base)
        and r["steps"]==len(plan) and r["examples"]==len(plan)*BATCH and r["plan_sha256"]==sha(canon(plan))
        and r["candidate_sha256"]==filehash(folder/"candidate.pt"),"CANDIDATE_RECEIPT")
    x=torch.load(folder/"candidate.pt",map_location="cpu",weights_only=True)
    require(x["config"]==base.config.to_dict(),"CONFIG")
    m=type(base)(base.config);m.load_state_dict(x["model_state"],strict=True);m.eval()
    require(statehash(m)==r["candidate_tensor_sha256"] and protected(m)==protected(base)
        and all(bool(v.isfinite().all()) for v in m.state_dict().values()),"CANDIDATE_TENSORS")
    return m,r

def combine(base,a,b):
    m=type(base)(base.config);state=base.state_dict()
    for k in state:
        if k.startswith("blocks.layers.1.") or k.startswith("norm."):
            state[k]=(a.state_dict()[k]+b.state_dict()[k])*0.5
    m.load_state_dict(state,strict=True);m.eval()
    require(protected(m)==protected(base),"MERGE_PROTECTION")
    return m

@torch.inference_mode()
def answers(m,r,T):
    x=torch.tensor([T.encode(prompt(r,True),bos=True)])
    require(x.shape[1]<=128,"FORCED_CONTEXT")
    z,_=m(x);v=z[0,-1];forced=r["options"][int(v[[ord(k) for k in "ABCD"]].argmax())]
    x=torch.tensor([T.encode(prompt(r,False),bos=True)])
    require(x.shape[1]+6<=128,"FREE_CONTEXT")
    out=[];terminated=False
    for _ in range(6):
        z,_=m(x);n=int(z[0,-1].argmax())
        if n in (10,13,T.EOS):terminated=True;break
        if n>=256:break
        out.append(n);x=torch.cat([x,torch.tensor([[n]])],dim=1)
    free=T.decode(out).strip()
    return {"forced":forced,"free":free,"terminated":terminated,
            "forced_correct":forced==r["gold"],"free_correct":terminated and free==r["gold"]}

@torch.inference_mode()
def anchor(m,raw):
    losses=[]
    for i in range(0,len(raw)-128,128):
        w=list(raw[i:i+129]);_,loss=m(torch.tensor([w[:-1]]),torch.tensor([w[1:]]));losses.append(float(loss))
    require(bool(losses),"ANCHOR_EMPTY");return sum(losses)/len(losses)

def exam(root,history,workers,out):
    base,T,p=load(root);root=Path(root)
    history=Path(history).resolve();sys.path.insert(0,str(history/"research/native_heritage"))
    from native_baseline_r71a import build,historical
    old=build(202611242130)+historical(json.loads((root/"janus_model/state/JANUS_MODEL_STATE.json").read_bytes()))
    held=make_rows("held")
    a,ra=candidate(base,Path(workers)/"worker-0","0",T)
    b,rb=candidate(base,Path(workers)/"worker-1","1",T)
    central,rc=candidate(base,Path(workers)/"worker-central","central",T)
    require(ra["steps"]+rb["steps"]==rc["steps"] and ra["examples"]+rb["examples"]==rc["examples"]
        and ra["supervised_tokens"]+rb["supervised_tokens"]==rc["supervised_tokens"],"MATCHED_BUDGET")
    merged=combine(base,a,b)
    models={"base":base,"worker0":a,"worker1":b,"swarm_average":merged,"central":central}
    records=[];metrics={k:{s:Counter() for s in ("held","old")} for k in (*models,"isolated_routed")}
    for split,rows in (("held",held),("old",old)):
        for r in rows:
            vals={k:answers(m,r,T) for k,m in models.items()}
            # historical diagnostic group has no training owner: use parent.
            vals["isolated_routed"]=vals["worker"+str(OWNERS[r["group"]])] if r["group"] in OWNERS else vals["base"]
            for k,v in vals.items():
                c=metrics[k][split];c.update(total=1,forced=int(v["forced_correct"]),free=int(v["free_correct"]),
                    lost_forced=int(vals["base"]["forced_correct"] and not v["forced_correct"]),
                    lost_free=int(vals["base"]["free_correct"] and not v["free_correct"]))
            records.append({"split":split,"task":r,"answers":vals})
    raw=(root/"janus_model/eval/JANUS_ANCHOR_EVAL-v1.txt").read_bytes()
    nll={k:anchor(m,raw) for k,m in models.items()}
    g=metrics["swarm_average"];c=metrics["central"];i=metrics["isolated_routed"];parent=metrics["base"]
    objective=g["held"]["free"]>max(c["held"]["free"],i["held"]["free"],parent["held"]["free"]) and g["held"]["forced"]>=parent["held"]["forced"] and g["old"]["lost_free"]==g["old"]["lost_forced"]==0 and nll["swarm_average"]<=nll["base"]+0.01
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    torch.save({"config":merged.config.to_dict(),"model_state":merged.state_dict()},out/"swarm_average.pt")
    write(out/"records.json",records)
    require(filehash(p)==PIN and protected(merged)==protected(base),"PARENT_IMMUTABILITY")
    report={"schema":"janus.swarm.r2.2.native_shadow","source_commit":SOURCE,"historical_source":HISTORY,
        "parent_sha256":PIN,"parameter_count":sum(p.numel() for p in base.parameters()),"context":128,
        "metrics":metrics,"anchor_sha256":sha(raw),"anchor_nll":nll,"train":[ra,rb,rc],
        "swarm_tensor_sha256":statehash(merged),"swarm_checkpoint_sha256":filehash(out/"swarm_average.pt"),
        "records_sha256":filehash(out/"records.json"),"parent_unchanged":True,"protected_unchanged":True,
        "objective":objective,"native_admission":"HOLD","gs_delta":None,"provider_calls":0,
        "scope":"real native shadow weights, synthetic numeric OOD held tasks, historical retention, known-domain isolated router; one seed, shared GitHub provider, no external blind exam"}
    write(out/"report.json",report);print("SWARM_R2_2_RESULT="+json.dumps(report,sort_keys=True))

def main():
    torch.set_num_threads(1);torch.set_num_interop_threads(1);torch.manual_seed(20261207)
    torch.use_deterministic_algorithms(True)
    a=argparse.ArgumentParser();a.add_argument("command",choices=["train","exam"])
    a.add_argument("--root",required=True);a.add_argument("--arm",choices=["0","1","central"]);a.add_argument("--history");a.add_argument("--workers");a.add_argument("--out",required=True)
    x=a.parse_args()
    if x.command=="train":train(x.root,x.arm,x.out)
    else:exam(x.root,x.history,x.workers,x.out)
if __name__=="__main__":main()
