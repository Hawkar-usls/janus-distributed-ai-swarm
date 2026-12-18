"""R2.3D isolated ESSENCE G3 LoRA compositional learning, sealed before held
exam. New synthetic oracle-derived training labels, never prior exam labels.
Protected R2.3C reference stays frozen. Actual ANARCHY R1–R1.4 shadow calls."""
import argparse,hashlib,json,os,random,sys,time,unittest
from pathlib import Path
from collections import Counter
import torch
import swarm_essence_r2_3a as a
import swarm_essence_r2_3c as c
from swarm_intelligence_r2_2 import load,candidate,statehash,filehash,require,write,sha,canon,PIN
from swarm_essence_r2_3 import ESS,LINE,verify_adapter_header,PINS
from swarm_anarchy_full import PINS as ANARCHY_PINS,blob
STEPS=96;LR=0.00025
SPLITS={"train":(1100,1200,2026120771,12),"cal":(1200,1300,2026120772,6),"conf":(1300,1400,2026120773,6),"held":(1400,1500,2026120774,12)}
PARENT_REPORT="f5fbdd62f28bb9fa1cf3cab71bb7ad685b4af758c090609bae6a5b154a32e3b1"
def tasks(phase):
    lo,hi,seed,n=SPLITS[phase];rng=random.Random(seed);rs=[]
    for f,q in c.FAMILIES.items():
        used=set()
        for i in range(n):
            while True:
                x,y=rng.sample(range(lo,hi),2)
                if f=="compare" and (x>y)!=(i%2==0):x,y=y,x
                if (x,y) not in used:used.add((x,y));break
            body={"schema":"janus.neural.composite/1","doc":{"x":x,"y":y},"questions":["Value of x?",q]}
            rs.append({"id":sha(canon(body)),"body":body,"family":f,"gold":[str(x),str(int(x>y)) if f=="compare" else "?"]})
    return rs
def corrupt(r,pair,first=False):
    return [str(int(r["gold"][0])+1),pair[1]] if first else c.wrong(r,pair)
def prompt(r,hint):
    return c.text(r["body"],hint,True)+"\nReturn only two values separated by a comma, in question order. Use ? for absent. Unverified suggestions may be wrong."
def setup(args,training):
    sys.path.insert(0,str(Path(args.demiurge).resolve()))
    from tools import essence_v48_recurrent_neural as neural
    from tools import essence_v48_recurrent_state as state
    from tools import essence_v54_neural_loop as v54
    from tools import essence_v46_oracle_descendant as oracle
    require(oracle.REVISION==a.REV and oracle.MODEL=="Qwen/Qwen2.5-0.5B-Instruct","QWEN_PIN")
    adapter=Path(args.state).resolve()/"models/v54gen0003"
    verify_adapter_header(adapter/"adapter_model.safetensors");state.check_model(adapter,ESS,LINE)
    Q,m=neural.load_parent(adapter,{"parent_adapter_sha256":ESS,"parent_lineage_sha256":LINE},train=training)
    return Q,m,adapter,neural,state,v54,oracle
def replay(args,state,v54,oracle,exam_only=False):
    cwd=Path.cwd()
    try:
        os.chdir(Path(args.demiurge).resolve())
        legacy=v54.sample_legacy()
        lock=oracle.lock_check(oracle.read("research/essence/peer_v46/oracle_lock.json"))
        old=[{"key":"legacy_holdout","prompt":r["prompt"],"answer":r["expected"]} for r in oracle.sample_set(lock,"holdout")[:8]] if exam_only else []
    finally:os.chdir(cwd)
    memory=v54.verify_memory(state.load(Path(args.state)/"research/essence/peer_v48_state/ledger.json"))
    require(bool(legacy) and bool(memory),"REPLAY_MISSING")
    return legacy+memory,old+memory
def tensorhash(m,exclude_lora=False):
    h=hashlib.sha256()
    for name,t in sorted(m.named_parameters()):
        if exclude_lora and "lora_" in name:continue
        h.update(name.encode()+b"\x00");h.update(t.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes())
    return h.hexdigest()
def train(args):
    torch.manual_seed(2026120775);torch.set_num_threads(4)
    Q,m,adapter,neural,state,v54,oracle=setup(args,True)
    # Do not read old exam artifacts or generate held tasks in train.
    old,_=replay(args,state,v54,oracle)
    rs=tasks("train");rows=[]
    for i,r in enumerate(rs):
        for mode,hint in (("none",None),("correct",r["gold"]),("corrupt",corrupt(r,r["gold"],i%2==0))):
            rows.append({"task_id":r["id"],"mode":mode,"prompt":prompt(r,hint),"answer":",".join(r["gold"])})
    require(len(rows)==72,"TRAIN_COUNT");random.Random(2026120776).shuffle(rows)
    plan=[]
    for i in range(STEPS):
        if i%4==3:plan.append(dict(old[(i//4)%len(old)],mode="replay"))
        else:plan.append(rows[i-i//4])
    weights=[p for n,p in m.named_parameters() if p.requires_grad]
    require(sum(p.numel() for p in weights)==270336 and all("lora_" in n for n,p in m.named_parameters() if p.requires_grad),"LORA_SCOPE")
    frozen=tensorhash(m,True);before=tensorhash(m)
    opt=torch.optim.AdamW(weights,lr=LR);m.train();losses=[];start=time.perf_counter()
    for row in plan:
        _,ids,labels=neural.input_tokens(Q,row["prompt"],row["answer"])
        opt.zero_grad(set_to_none=True);loss=m(input_ids=ids,attention_mask=torch.ones_like(ids),labels=labels).loss
        require(bool(torch.isfinite(loss)),"LOSS");loss.backward()
        norm=torch.nn.utils.clip_grad_norm_(weights,1.0);require(bool(torch.isfinite(norm)),"GRAD");opt.step();losses.append(float(loss.detach()))
    require(tensorhash(m,True)==frozen and tensorhash(m)!=before,"FROZEN_OR_NO_UPDATE")
    out=Path(args.out);out.mkdir();child=out/"child";m.save_pretrained(child,safe_serialization=True)
    pin=filehash(child/"adapter_model.safetensors");require(pin!=ESS,"NO_UPDATE");state.check_model(adapter,ESS,LINE)
    receipt={"schema":"janus.swarm.r23d.train","parent_adapter":ESS,"parent_lineage":LINE,"child_adapter":pin,"steps":STEPS,"trainable":270336,
      "plan_sha256":sha(canon(plan)),"training_ids":[r["id"] for r in rs],"losses":losses,"frozen_base":frozen,"protected_base_unchanged":True,
      "elapsed_seconds":time.perf_counter()-start,"training_modes":dict(Counter(r["mode"] for r in plan)),"production_promotion":False}
    write(out/"train.json",receipt);print("SWARM_R23D_TRAIN="+json.dumps(receipt,sort_keys=True),flush=True)
def diag(folder):
    p=Path(folder);require(filehash(p/"records.json")==PARENT_REPORT,"PRIOR_RECORD_PIN")
    raw=json.loads((p/"records.json").read_bytes());rs=raw["held"]
    return {"n":len(rs),"raw_parse_valid":sum(c.parse(r["composer"]["real"]["raw"]) is not None for r in rs),
      "accepted_pair":sum(r["composer"]["real"]["answer"] is not None for r in rs),
      "raw_exact":sum(c.parse(r["composer"]["real"]["raw"])==r["task"]["gold"] for r in rs),
      "raw_token_cap":sum(r["composer"]["real"]["tokens"]>=12 for r in rs),
      "examples":[{"raw":r["composer"]["real"]["raw"],"gold":r["task"]["gold"],"mixed":r["responses"]["mixed_join"]} for r in rs[:4]]}
def exam_rows(rs,models,T,Q,m):
    out=[]
    for t in rs:
        b=t["body"];s0,s1=c.sub(t,0),c.sub(t,1);w=a.chosen(s1["body"])
        m.set_adapter("default");start=time.perf_counter()
        e0=a.essence(m,Q,s0["body"]);e1=a.essence(m,Q,s1["body"])
        n=a.tiny(models[w],T,s1["body"]);mix=c.join(e0["answer"],n["answer"]);stand=c.join(e0["answer"],e1["answer"])
        ref=mix if t["family"]=="missing" else stand
        ref_time=time.perf_counter()-start
        hints={"absent":None,"real":mix,"wrong_first":corrupt(t,mix,True) if mix else None,"wrong_second":corrupt(t,mix) if mix else None}
        answers={};calls={}
        for name in ("default","candidate"):
            m.set_adapter(name)
            for mode,hint in hints.items():
                start=time.perf_counter();v=c.q_pair(m,Q,b,hint,True);calls[name+"_"+mode]=time.perf_counter()-start
                answers[name+"_"+mode]=v
        out.append({"task":t,"reference":ref,"mixed_join":mix,"essence_join":stand,"hints":hints,"answers":answers,"calls":calls,"reference_all_subtask_seconds":ref_time})
    m.set_adapter("default");return out
def ok(r,k):
    v=r[k] if k in ("reference","mixed_join","essence_join") else r["answers"][k]["answer"]
    return v==r["task"]["gold"]
def pair(rs,k,ref):
    w=sum(ok(r,k) and not ok(r,ref) for r in rs);l=sum(ok(r,ref) and not ok(r,k) for r in rs)
    return {"n":len(rs),"wins":w,"losses":l,"gain":w-l}
def summarize(rs):
    keys=["reference","mixed_join","essence_join",*rs[0]["answers"]]
    return {"n":len(rs),"exact":{k:sum(ok(r,k) for r in rs) for k in keys},
      "candidate_vs_reference":{mode:pair(rs,"candidate_"+mode,"reference") for mode in ("absent","real","wrong_first","wrong_second")},
      "candidate_vs_parent":{mode:pair(rs,"candidate_"+mode,"default_"+mode) for mode in ("absent","real","wrong_first","wrong_second")},
      "incorrect_hint_followed":{name:sum(r["hints"][mode] is not None and r["answers"][name+"_"+mode]["answer"]==r["hints"][mode] for r in rs for mode in ("wrong_first","wrong_second")) for name in ("default","candidate")},
      "wrong_hint_count":sum(r["hints"][mode] is not None for r in rs for mode in ("wrong_first","wrong_second")),
      "seconds":{k:sum(r["calls"][k] for r in rs) for k in rs[0]["calls"]},
      "reference_all_subtask_seconds":sum(r["reference_all_subtask_seconds"] for r in rs)}
def inspect_anarchy(root,out):
    root=Path(root).resolve()/"tools"
    for name,pin in ANARCHY_PINS.items():require(blob(root/name)==pin,"ANARCHY_PIN")
    sys.path.insert(0,str(root))
    import anarchy_r1_shadow as r1
    import anarchy_r11_journal as r11
    import anarchy_r12_adaptive as r12
    import anarchy_r13_prospective as r13
    import anarchy_r14_acquired as r14
    for m in (r1,r11,r12,r13,r14):m.self_test()
    return r11,r12,r13,r14
def exam(args):
    torch.manual_seed(2026120775);torch.set_num_threads(4)
    base,T,parent=load(args.root);models={"base":base}
    for i in (0,1):
        folder=Path(args.workers)/("worker-"+str(i));require(filehash(folder/"candidate.pt")==PINS["worker"+str(i)],"WORKER_PIN")
        models["worker"+str(i)]=candidate(base,folder,str(i),T)[0]
    frozen={k:statehash(v) for k,v in models.items()}
    Q,m,adapter,neural,state,v54,oracle=setup(args,False)
    child=Path(args.trained)/"child";rec=json.loads((Path(args.trained)/"train.json").read_bytes())
    require(rec["parent_adapter"]==ESS and rec["steps"]==STEPS and rec["protected_base_unchanged"] is True and rec["child_adapter"]==filehash(child/"adapter_model.safetensors"),"CHILD_BINDING")
    require(tensorhash(m,True)==rec["frozen_base"],"FROZEN_BASE_PIN")
    m.load_adapter(str(child),adapter_name="candidate",is_trainable=False);m.eval()
    prior=diag(args.prior)
    old,ret=replay(args,state,v54,oracle,exam_only=True)
    retention={}
    for name in ("default","candidate"):
        m.set_adapter(name);retention[name]=neural.scores(Q,m,ret)
    rp,rc=retention["default"],retention["candidate"]
    retention_gate=sum(p["exact"] and not v["exact"] for p,v in zip(rp,rc))==0 and neural.metrics(rp,rc)["paired_nll_gain"]>=-.12
    cal=exam_rows(tasks("cal"),models,T,Q,m);conf=exam_rows(tasks("conf"),models,T,Q,m)
    mc,mf=summarize(cal),summarize(conf)
    # Freeze selection and future test forecast before held rows generated.
    pick="candidate_absent"
    eligible=all(z["candidate_vs_reference"]["absent"]["losses"]==0 and z["candidate_vs_reference"]["absent"]["gain"]>=0 for z in (mc,mf)) and retention_gate
    out=Path(args.out);out.mkdir()
    r11,r12,r13,r14=inspect_anarchy(args.anarchy,out);j=r11.Journal(out/"anarchy.sqlite");pro=r13.Prospective(j)
    organs=["CANDIDATE","PROTECTED_ROUTER","NATIVE_RUNTIME"];deps={"PROTECTED_ROUTER":["CANDIDATE"]}
    allow={}
    def verify(raw,proof):return allow.get(raw)==proof and proof is not None
    def step(head,tick,rows,metrics):
        pin=sha(canon(rows));envelopes=[]
        for organ,status in (("CANDIDATE","CRITICAL" if metrics["candidate_vs_reference"]["absent"]["losses"] else "FLOW"),("PROTECTED_ROUTER","FLOW")):
            p=dict(organ=organ,state=status,observed_at=tick,source="R23D_LOCAL_EXAM",event_id=pin+":"+organ)
            b=r11.canonical(p).encode();proof=sha(b);allow[b]=proof;envelopes.append({"payload":p,"proof":proof})
        return j.step(head,tick,envelopes,verify,organs,deps)
    head,_=step("GENESIS",100,cal,mc);head,_=step(head,200,conf,mf)
    probability=10000*sum(z["candidate_vs_reference"]["absent"]["losses"]>0 for z in (mc,mf))//2
    fid=pro.register(head,"CANDIDATE",probability,300,10,"R23D_TWO_COHORT_EMPIRICAL")
    policy={"selected":pick if eligible else "reference","retention_gate":retention_gate,"forecast_id":fid,"probability_bp":probability}
    write(out/"frozen_policy.json",policy)
    held=exam_rows(tasks("held"),models,T,Q,m);mh=summarize(held)
    ids={r["task"]["id"] for r in cal+conf+held};require(not ids.intersection(rec["training_ids"]),"TRAIN_LEAKAGE")
    head,ar=step(head,300,held,mh);risk=r12.analyze(j,organs,deps,300,free_units=None)
    head,_=j.step(head,311,[],verify,organs,deps);forecast=pro.resolve(fid,head)
    # R1.4 may not ingest real results as synthetic episodes. Abstain until
    # evidence-separated immunity contract supports this research class.
    immune=r14.ImmuneMemory([]).recommend(("composer_regression",),observation_state="IMPAIRED")
    require(immune["action"] is None,"UNPROVEN_IMMUNITY")
    st=j.read()[1];j.db.close()
    # Direct neural capability must survive the full held reference and both
    # corrupt variants; conservative criterion, no post hoc policy changes.
    gain=mh["candidate_vs_reference"]["absent"]
    correction=all(mh["candidate_vs_reference"][mode]["losses"]==0 for mode in ("wrong_first","wrong_second"))
    objective=bool(eligible and gain["gain"]>0 and gain["losses"]==0 and correction)
    require(frozen=={k:statehash(v) for k,v in models.items()} and filehash(parent)==PIN and tensorhash(m,True)==rec["frozen_base"],"PARENT_MUTATION")
    state.check_model(adapter,ESS,LINE)
    write(out/"records.json",{"cal":cal,"conf":conf,"held":held,"retention":retention})
    report={"schema":"janus.swarm.r23d.protected_learning","prior_diagnostics":prior,"train":rec,"frozen_policy":policy,"cal":mc,"conf":mf,"held":mh,
      "retention":neural.metrics(rp,rc),"retention_paired_losses":sum(p["exact"] and not v["exact"] for p,v in zip(rp,rc)),
      "objective":objective,"corruption_gate":correction,"selected_held_correct":mh["exact"][policy["selected"]],
      "anarchy":{"modules":"R1–R1.4 self-tests and actual journal/planner/forecast API/abstention","risk":risk,"forecast":forecast,"immune":immune,"unrest":dict(st.unrest),"debt":st.debt,"native_runtime":"UNKNOWN"},
      "records_sha256":filehash(out/"records.json"),"parent_unchanged":True,"provider_calls":0,"native_admission":"HOLD","gs_delta":None,
      "scope":"ESSENCE G3 LoRA shadow, not Tiny Transformer learning; 24 new train tasks/72 composition examples+24 replay steps; 12 cal,12 conf,24 held; synthetic labels; fixed grammar; prospective logical cohort forecast not physical-time or independent prediction; no live organ authority"}
    write(out/"report.json",report);print("SWARM_R23D_RESULT="+json.dumps(report,sort_keys=True),flush=True)
class Snap(unittest.TestCase):
    def test_disjoint(self):
        sets=[{r["id"] for r in tasks(k)} for k in SPLITS];self.assertEqual(len(set.union(*sets)),72)
    def test_corrupt(self):
        for r in tasks("train"):
            for first in (True,False):self.assertNotEqual(corrupt(r,r["gold"],first),r["gold"])
def main():
    p=argparse.ArgumentParser();p.add_argument("phase",choices=("snap","train","exam"))
    for k in ("root","demiurge","state","workers","anarchy","prior","trained","out"):p.add_argument("--"+k)
    args=p.parse_args()
    if args.phase=="snap":
        v=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Snap));raise SystemExit(0 if v.wasSuccessful() else 1)
    (train if args.phase=="train" else exam)(args)
if __name__=="__main__":main()
