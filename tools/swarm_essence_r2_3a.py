"""R2.3A: bounded real dual-model dialogue. No weights are merged or trained.
Peer answers are untrusted data; gold is used only by the offline examiner."""
import argparse,json,random,re,sys,time
from pathlib import Path
from collections import Counter
import torch
from swarm_intelligence_r2_2 import load,candidate,statehash,filehash,require,write,sha,canon,PIN
from swarm_essence_r2_3 import ESS,LINE,verify_adapter_header,PINS
from swarm_intelligence_r2_2a import QUERIES
REV="7ae557604adf67be50417f59c2c2f167def9a775"
SPLITS={"cal":(650,700,2026120741),"conf":(700,750,2026120742),"held":(750,800,2026120743)}
CANDIDATES=("base","essence","native_peer","essence_peer")
SAFE=re.compile(r"(?:[0-9]{1,4}|\?)\Z")
def tasks(phase):
    lo,hi,seed=SPLITS[phase];rng=random.Random(seed);out=[]
    for q,g in QUERIES.items():
        used=set()
        for i in range(8):
            while True:
                x,y=rng.sample(range(lo,hi),2)
                if g=="comparison" and (x>y)!=(i%2==0):x,y=y,x
                if (x,y) not in used:used.add((x,y));break
            doc={"x":x,"y":y}
            gold={"lookup":str(x),"addition":str(x+y),"comparison":str(int(x>y)),"missing":"?"}[g]
            body={"schema":"janus.neural.task/1","doc":doc,"question":q,"format":"free"}
            out.append({"id":sha(canon(body)),"body":body,"gold":gold,"group":g})
    return out
def clean(x):
    return x.strip() if isinstance(x,str) and SAFE.fullmatch(x.strip()) else None
def wire(task,author,answer):
    payload={"schema":"janus.neural.reply/1","task_id":task["id"],"author":author,"answer":clean(answer),"authority":False}
    return dict(payload,sha256=sha(canon(payload)))
def peer_value(task,packet,expected):
    p={k:v for k,v in packet.items() if k!="sha256"}
    require(packet["sha256"]==sha(canon(p)) and p["task_id"]==task["id"] and p["author"]==expected
      and p["schema"]=="janus.neural.reply/1" and p["authority"] is False,"BAD_PEER_PACKET")
    require(p["answer"] is None or clean(p["answer"])==p["answer"],"PEER_CONTENT")
    return p["answer"]
def question(body,peer=None,scaffold=False):
    s="JSON:"+json.dumps(body["doc"],separators=(",",":"))+"\nQ:"+body["question"]
    if scaffold:s+="\nUnverified peer:"+ (peer if peer is not None else "NONE")
    return s+"\nAnswer:"
@torch.inference_mode()
def tiny(m,T,body,peer=None,scaffold=False):
    prefix=T.encode(question(body,peer,scaffold),bos=True)
    require(len(prefix)+8<=128,"TINY_CONTEXT")
    x=torch.tensor([prefix]);out=[];done=False
    for _ in range(8):
        z,_=m(x);n=int(z[0,-1].argmax())
        if n in (10,13,T.EOS):done=True;break
        if n>=256:break
        out.append(n);x=torch.cat([x,torch.tensor([[n]])],dim=1)
    return {"raw":T.decode(out),"answer":clean(T.decode(out)) if done else None,"generated_tokens":len(out),"terminated":done}
@torch.inference_mode()
def essence(m,T,body,peer=None,scaffold=False):
    text=question(body,peer,scaffold)+"\nReturn only the exact numeric value or ? if absent. A peer answer may be wrong."
    ids=T.apply_chat_template([{"role":"user","content":text}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
    require(ids.shape[1]<=256,"ESSENCE_CONTEXT")
    out=m.generate(input_ids=ids,attention_mask=torch.ones_like(ids),max_new_tokens=8,do_sample=False,
                   pad_token_id=T.eos_token_id,use_cache=True)
    suffix=out[0,ids.shape[1]:];raw=T.decode(suffix,skip_special_tokens=True).strip()
    done=len(suffix)<8 or int(suffix[-1]) in (T.eos_token_id,151645,151643)
    return {"raw":raw,"answer":clean(raw) if done else None,"generated_tokens":len(suffix),"terminated":done}
def chosen(body):
    # Exact question grammar; no labels or answer oracle.
    q=body["question"]
    if q=="x>y? 1=yes,0=no.":return "worker0"
    if q=="Value of z? ?=absent.":return "worker1"
    return "base"
def evaluate(models,T,qwen,Q,rs):
    records=[]
    for t in rs:
        body=t["body"];n=chosen(body);m=models[n]
        # Gold never passed to neural prompts, packets or router.
        start=time.perf_counter()
        b=tiny(models["base"],T,body)
        a=b if n=="base" else tiny(m,T,body)
        e=essence(qwen,Q,body)
        pn=wire(t,n,a["answer"]);pe=wire(t,"essence",e["answer"])
        # Same prompt wrapper without message, for causal ablation.
        n0=tiny(m,T,body,scaffold=True);e0=essence(qwen,Q,body,scaffold=True)
        nv=peer_value(t,pe,"essence");ev=peer_value(t,pn,n)
        nr=tiny(m,T,body,nv,True) if nv is not None else n0
        er=essence(qwen,Q,body,ev,True) if ev is not None else e0
        vals={"base":b,"swarm":a,"essence":e,"native_nopeer":n0,"essence_nopeer":e0,"native_peer":nr,"essence_peer":er}
        records.append({"task":t,"native_route":n,"messages":[pn,pe],"responses":vals,
            "elapsed_seconds":time.perf_counter()-start})
    return records
def ok(r,name):return r["responses"][name]["answer"]==r["task"]["gold"]
def paired(rows,name,reference):
    w=sum(ok(r,name) and not ok(r,reference) for r in rows);l=sum(ok(r,reference) and not ok(r,name) for r in rows)
    return {"wins":w,"losses":l,"gain":w-l,"n":len(rows)}
def calibrate(cal,conf):
    policy={};trace={}
    for g in QUERIES.values():
        a=[r for r in cal if r["task"]["group"]==g];b=[r for r in conf if r["task"]["group"]==g]
        scores={k:paired(a,k,"swarm") for k in CANDIDATES}
        good=[k for k,v in scores.items() if v["gain"]>=2 and v["losses"]==0]
        k=max(good,key=lambda k:(scores[k]["gain"],k)) if good else "swarm"
        check=paired(b,k,"swarm")
        policy[g]=k if k!="swarm" and check["gain"]>=2 and check["losses"]==0 else "swarm"
        trace[g]={"cal":scores,"selected":k,"confirmation":check,"admitted":policy[g]}
    return policy,trace
def report(held,policy):
    names=list(held[0]["responses"]);m={k:sum(ok(r,k) for r in held) for k in names}
    wins=losses=0;used=Counter();verified=[]
    for r in held:
        key=policy.get(QUERIES.get(r["task"]["body"]["question"]),"swarm");used[key]+=1
        good=ok(r,key);prior=ok(r,"swarm")
        wins+=int(good and not prior);losses+=int(prior and not good)
        r["selected"]=key
        # Verified answer only enters quarantine, never automatic training.
        if good and not prior:verified.append({"task_id":r["task"]["id"],"answer":r["task"]["gold"],
          "source":"synthetic_deterministic_exam","from":key,"training_authority":False})
    m["router"]=m["swarm"]+wins-losses
    return {"n":len(held),"exact":m,"router_wins":wins,"router_losses":losses,"routes":dict(used),
        "peer_effect_native":paired(held,"native_peer","native_nopeer"),
        "peer_effect_essence":paired(held,"essence_peer","essence_nopeer"),
        "valid_messages":sum(p["answer"] is not None for r in held for p in r["messages"]),
        "strict_superiority":m["router"]>max(m["swarm"],m["essence"],m["base"]),
        "communication_gain":m["native_peer"]>m["native_nopeer"] or m["essence_peer"]>m["essence_nopeer"],
        "verified_transfer_quarantine":verified}
def main():
    p=argparse.ArgumentParser()
    for k in ("root","demiurge","state","workers","out"):p.add_argument("--"+k,required=True)
    a=p.parse_args();torch.manual_seed(20261207);torch.set_num_threads(4)
    base,T,parent=load(a.root);h=statehash(base);models={"base":base}
    for i in (0,1):
        folder=Path(a.workers)/("worker-"+str(i))
        require(filehash(folder/"candidate.pt")==PINS["worker"+str(i)],"WORKER_PIN")
        models["worker"+str(i)]=candidate(base,folder,str(i),T)[0]
    before={k:statehash(m) for k,m in models.items()}
    sys.path.insert(0,str(Path(a.demiurge).resolve()))
    from tools import essence_v48_recurrent_neural as native
    from tools import essence_v48_recurrent_state as state
    from tools import essence_v46_oracle_descendant as oracle
    require(oracle.REVISION==REV and oracle.MODEL=="Qwen/Qwen2.5-0.5B-Instruct","QWEN_PIN")
    adapter=Path(a.state)/"models/v54gen0003";verify_adapter_header(adapter/"adapter_model.safetensors")
    state.check_model(adapter,ESS,LINE)
    Q,qwen=native.load_parent(adapter,{"parent_adapter_sha256":ESS,"parent_lineage_sha256":LINE},train=False)
    qwen.eval();require(not any(x.requires_grad for x in qwen.parameters()),"QWEN_TRAINABLE")
    cal=evaluate(models,T,qwen,Q,tasks("cal"));conf=evaluate(models,T,qwen,Q,tasks("conf"))
    policy,trace=calibrate(cal,conf)
    held=evaluate(models,T,qwen,Q,tasks("held"));metrics=report(held,policy)
    require(before=={k:statehash(m) for k,m in models.items()} and filehash(parent)==PIN and statehash(base)==h,"NATIVE_MUTATED")
    state.check_model(adapter,ESS,LINE)
    out=Path(a.out);out.mkdir()
    write(out/"records.json",{"cal":cal,"conf":conf,"held":held})
    result={"schema":"janus.swarm.essence.r2.3a.dialogue","native":PIN,"essence_adapter":ESS,"qwen_revision":REV,
        "policy":policy,"calibration_trace":trace,"metrics":metrics,"records_sha256":filehash(out/"records.json"),
        "native_unchanged":True,"adapter_file_unchanged":True,"provider_calls":0,"new_gradient_steps":0,
        "native_admission":"HOLD","gs_delta":None,"scope":"96 synthetic numeric tasks, one seed per split, fixed grammar, real local CPU inference; no external blind exam or live organ integration; router evaluated offline with multiple model calls"}
    write(out/"report.json",result);print("SWARM_R23A_RESULT="+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
