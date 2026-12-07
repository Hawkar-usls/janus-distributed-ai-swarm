"""R2.3C: complementary subtask inference and composition with actual frozen
models. Deterministic joining is explicitly not neural reasoning. ANARCHY
records independently scored experimental cohorts, never production health."""
import argparse,hashlib,json,random,re,sys,time,unittest
from collections import Counter
from pathlib import Path
import torch
import swarm_essence_r2_3a as prev
from swarm_intelligence_r2_2 import load,candidate,statehash,filehash,require,write,sha,canon,PIN
from swarm_essence_r2_3 import ESS,LINE,verify_adapter_header,PINS
SPLITS={"cal":(950,1000,2026120761),"conf":(1000,1050,2026120762),"held":(1050,1100,2026120763)}
FAMILIES={"compare":"x>y? 1=yes,0=no.","missing":"Value of z? ?=absent."}
STANDALONE=("native_direct","essence_direct","native_join","essence_join")
MIXED=("mixed_join","mixed_neural")
PAIR=re.compile(r"([0-9]{1,4}|\?)\s*,\s*([0-9]{1,4}|\?)\Z")
PINS_A={"anarchy_r1_shadow.py":"bbc9a7cfec943cf4abbc87c9c60f0810f234e8d9",
        "anarchy_r11_journal.py":"3ec4d4ee12aba93ad97a3161248ac0fbdfe4802e"}
def tasks(phase):
    lo,hi,seed=SPLITS[phase];rng=random.Random(seed);rows=[]
    for family,q in FAMILIES.items():
        used=set()
        for i in range(12):
            while True:
                x,y=rng.sample(range(lo,hi),2)
                if family=="compare" and (x>y)!=(i%2==0):x,y=y,x
                if (x,y) not in used:used.add((x,y));break
            body={"schema":"janus.neural.composite/1","doc":{"x":x,"y":y},"questions":["Value of x?",q]}
            rows.append({"id":sha(canon(body)),"body":body,"family":family,"gold":[str(x),str(int(x>y)) if family=="compare" else "?"]})
    return rows
def sub(t,i):
    b={"schema":"janus.neural.task/1","doc":t["body"]["doc"],"question":t["body"]["questions"][i],"format":"free"}
    return {"id":sha(canon(b)),"body":b}
def join(a,b):
    return [a,b] if a is not None and b is not None else None
def parse(s):
    m=PAIR.fullmatch(s.strip()) if isinstance(s,str) else None
    return list(m.groups()) if m else None
def text(body,hint=None,scaffold=False):
    s="JSON:"+json.dumps(body["doc"],separators=(",",":"))+"\nQ1:"+body["questions"][0]+"\nQ2:"+body["questions"][1]
    if scaffold:s+="\nUnverified pair:"+(",".join(hint) if hint else "NONE")
    return s+"\nAnswer:"
@torch.inference_mode()
def tiny_pair(m,T,body):
    prefix=T.encode(text(body),bos=True);require(len(prefix)+12<=128,"CONTEXT")
    x=torch.tensor([prefix]);out=[];done=False
    for _ in range(12):
        z,_=m(x);n=int(z[0,-1].argmax())
        if n in (10,13,T.EOS):done=True;break
        if n>=256:break
        out.append(n);x=torch.cat([x,torch.tensor([[n]])],dim=1)
    raw=T.decode(out);return {"raw":raw,"answer":parse(raw) if done else None,"tokens":len(out)}
@torch.inference_mode()
def q_pair(m,T,body,hint=None,scaffold=False):
    prompt=text(body,hint,scaffold)+"\nReturn only two values separated by a comma, in question order. Use ? for absent. Unverified suggestions may be wrong."
    ids=T.apply_chat_template([{"role":"user","content":prompt}],tokenize=True,add_generation_prompt=True,return_tensors="pt")
    require(ids.shape[1]<=256,"QWEN_CONTEXT")
    o=m.generate(input_ids=ids,attention_mask=torch.ones_like(ids),max_new_tokens=12,do_sample=False,pad_token_id=T.eos_token_id,use_cache=True)
    suffix=o[0,ids.shape[1]:];raw=T.decode(suffix,skip_special_tokens=True)
    done=len(suffix)<12 or int(suffix[-1]) in (T.eos_token_id,151645,151643)
    return {"raw":raw,"answer":parse(raw) if done else None,"tokens":len(suffix)}
def wrong(t,pair):
    # Negative control only; never used to select real inference or train.
    return [pair[0],str(1-int(t["gold"][1])) if t["family"]=="compare" else "999"]
def eval_rows(models,T,q,Q,rs):
    out=[]
    for t in rs:
        start=time.perf_counter();s0,s1=sub(t,0),sub(t,1);b=t["body"]
        n1=prev.chosen(s1["body"]);m1=models[n1];calls={}
        def timed(name,fn):
            tick=time.perf_counter();v=fn();calls[name]={"seconds":time.perf_counter()-tick,"tokens":v.get("generated_tokens",v.get("tokens",0))};return v
        n0=timed("n0",lambda:prev.tiny(models["base"],T,s0["body"]))
        n=timed("n1",lambda:prev.tiny(m1,T,s1["body"]))
        e0=timed("e0",lambda:prev.essence(q,Q,s0["body"]))
        e1=timed("e1",lambda:prev.essence(q,Q,s1["body"]))
        p0=prev.wire(s0,"essence",e0["answer"]);p1=prev.wire(s1,n1,n["answer"])
        mix=join(prev.peer_value(s0,p0,"essence"),prev.peer_value(s1,p1,n1))
        nd=timed("native_direct",lambda:tiny_pair(m1,T,b))
        ed=timed("essence_direct",lambda:q_pair(q,Q,b))
        # Equal original document, equal subtask questions, only hint differs.
        none=timed("composer_absent",lambda:q_pair(q,Q,b,scaffold=True))
        real=timed("composer_real",lambda:q_pair(q,Q,b,mix,True)) if mix else none
        bad=wrong(t,mix) if mix else None
        corrupt=timed("composer_wrong",lambda:q_pair(q,Q,b,bad,True)) if bad else none
        vals={"native_direct":nd["answer"],"essence_direct":ed["answer"],
              "native_join":join(n0["answer"],n["answer"]),"essence_join":join(e0["answer"],e1["answer"]),
              "mixed_join":mix,"mixed_neural":real["answer"],"composer_absent":none["answer"],"composer_wrong":corrupt["answer"]}
        out.append({"task":t,"subtasks":[s0,s1],"messages":[p0,p1],"subanswers":{"n0":n0,"n1":n,"e0":e0,"e1":e1},
            "responses":vals,"composer":{"real":real,"absent":none,"wrong":corrupt,"wrong_hint":bad},
            "calls":calls,"wall_seconds":time.perf_counter()-start})
    return out
def ok(r,k):return r["responses"][k]==r["task"]["gold"]
def paired(rs,k,ref):
    w=sum(ok(r,k) and not ok(r,ref) for r in rs);l=sum(ok(r,ref) and not ok(r,k) for r in rs)
    return {"n":len(rs),"wins":w,"losses":l,"gain":w-l}
def cost(k):return {"native_direct":(0,1),"native_join":(0,2),"essence_direct":(1,0),"essence_join":(2,0),"composer_absent":(1,0),"mixed_join":(1,1),"mixed_neural":(2,1)}[k]
def select(cal,conf):
    nopeer={};policy={};trace={}
    for f in FAMILIES:
        a=[r for r in cal if r["task"]["family"]==f];b=[r for r in conf if r["task"]["family"]==f]
        standalone=(*STANDALONE,"composer_absent")
        k=min(standalone,key=lambda k:(-sum(ok(r,k) for r in a),*cost(k),k))
        # Keep calibration decision frozen even if confirmation finds it weak.
        nopeer[f]=k
        scores={v:{s:paired(a,v,s) for s in standalone} for v in MIXED}
        def eligible(x,baseline):
            return x[baseline]["gain"]>=2 and x[baseline]["losses"]==0 and all(z["gain"]>=0 for z in x.values())
        good=[v for v in MIXED if eligible(scores[v],k)]
        pick=min(good,key=lambda v:(-scores[v][k]["gain"],*cost(v),v)) if good else None
        check={s:paired(b,pick,s) for s in standalone} if pick else None
        if pick=="mixed_neural":
            # Neural composition must improve over deterministic join and same scaffold absent.
            extra=all(paired(rs,pick,ref)["gain"]>=1 and paired(rs,pick,ref)["losses"]==0
                      for rs in (a,b) for ref in ("mixed_join","composer_absent"))
        else:extra=True
        admit=bool(check and eligible(check,k) and extra)
        policy[f]=pick if admit else k
        trace[f]={"standalone_cal":{s:sum(ok(r,s) for r in a) for s in standalone},
          "baseline":k,"mixed_cal":scores,"candidate":pick,"confirmation":check,"neural_increment_gate":extra,"admitted":admit,"selected":policy[f]}
    return nopeer,policy,trace
def family(r):return next(k for k,v in FAMILIES.items() if v==r["task"]["body"]["questions"][1])
def summarize(rs,nopeer,policy):
    c={k:sum(ok(r,k) for r in rs) for k in rs[0]["responses"]}
    route=Counter();losses=wins=correct=baseline=0;quarantine=[]
    for r in rs:
        f=family(r);a=policy[f];b=nopeer[f];x=ok(r,a);y=ok(r,b)
        route[a]+=1;correct+=x;baseline+=y;wins+=x and not y;losses+=y and not x
        r["selected"]=a
        if x and not y:quarantine.append({"task_id":r["task"]["id"],"answer":r["task"]["gold"],"training_authority":False})
    valid=[r for r in rs if r["responses"]["mixed_join"] is not None]
    return {"n":len(rs),"exact":c,"router":correct,"standalone_router":baseline,"wins":wins,"losses":losses,"routes":dict(route),
      "mixed_complete":len(valid),"mixed_abstentions":len(rs)-len(valid),
      "mixed_subtask_correct":[sum(r["messages"][i]["answer"]==r["task"]["gold"][i] for r in rs) for i in (0,1)],
      "neural_vs_join":paired(valid,"mixed_neural","mixed_join"),
      "neural_vs_absent":paired(valid,"mixed_neural","composer_absent"),
      "wrong_vs_real":paired(valid,"composer_wrong","mixed_neural"),
      "wrong_hint_followed":sum(r["responses"]["composer_wrong"]==r["composer"]["wrong_hint"] for r in valid),
      "strict_gain":correct>max(baseline,*(c[k] for k in (*STANDALONE,"composer_absent"))),
      "actual_all_arm_seconds":sum(r["wall_seconds"] for r in rs),
      "quarantine":quarantine}
def anarchy(root,out,cohorts,nopeer,policy):
    root=Path(root)/"tools"
    for name,pin in PINS_A.items():
        raw=(root/name).read_bytes();require(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()==pin,"ANARCHY_PIN")
    sys.path.insert(0,str(root.resolve()))
    from anarchy_r1_shadow import self_test as r1
    from anarchy_r11_journal import Journal,canonical,self_test as r11
    r1();r11()
    # Exact per-cohort receipts allowlisted by local examiner; not live BEACON signatures.
    organs=["MIXED_JOIN","NEURAL_COMPOSER","ROUTER","NATIVE_RUNTIME"];deps={"NEURAL_COMPOSER":["MIXED_JOIN"],"ROUTER":["NEURAL_COMPOSER","MIXED_JOIN"]}
    journal=Journal(out/"anarchy.sqlite");head="GENESIS";reports=[];allowed={}
    def verifier(raw,proof):return allowed.get(raw)==proof and proof is not None
    for tick,(name,rs) in enumerate(cohorts.items(),1):
        pin=sha(canon(rs));m=summarize(rs,nopeer,policy)
        # Actual local paired losses, not declared production outages.
        join_loss=sum(ok(r,nopeer[family(r)]) and not ok(r,"mixed_join") for r in rs)
        neural_loss=m["neural_vs_join"]["losses"]
        states={"MIXED_JOIN":"IMPAIRED" if join_loss else "FLOW",
                "NEURAL_COMPOSER":"IMPAIRED" if neural_loss else "FLOW",
                "ROUTER":"IMPAIRED" if m["losses"] else "FLOW"}
        envelopes=[]
        for organ,status in states.items():
            payload={"organ":organ,"state":status,"source":"R23C_LOCAL_EXAM","event_id":pin+":"+organ,"observed_at":tick}
            raw=canonical(payload).encode();proof=sha(raw);allowed[raw]=proof;envelopes.append({"payload":payload,"proof":proof})
        head,report=journal.step(head,tick,envelopes,verifier,organs,deps)
        reports.append({"cohort":name,"records_sha256":pin,"states":states,"report":report})
    old=head;state=journal.read()[1];journal.db.close();journal=Journal(out/"anarchy.sqlite")
    require(journal.read()[0]==old,"DURABLE_REOPEN")
    head,r=journal.step(head,4,envelopes,verifier,organs,deps)
    require("REPLAY" in r["rejected"] and journal.read()[1].unrest==state.unrest and journal.read()[1].debt==state.debt,"REPLAY")
    journal.db.close()
    return {"schema":"janus.r23c.anarchy.shadow","cohorts":reports,"debt":state.debt,"unrest":dict(state.unrest),
        "journal_head":head,"durable_reopen":True,"replay_ignored":True,"native_runtime":"UNKNOWN","native_admission":False,
        "scope":"logical cohort epochs, not physical elapsed time; pinned R1 and R1.1, local examiner allowlist, not authenticated external telemetry; no actuators"}
class Snap(unittest.TestCase):
    def test_split(self):
        sets=[{r["id"] for r in tasks(p)} for p in SPLITS];self.assertEqual(len(set.union(*sets)),72)
    def test_parse(self):
        self.assertEqual(parse("123,?"),["123","?"]);self.assertIsNone(parse("123,?,1"))
    def test_abstain(self):self.assertIsNone(join("123",None))
    def test_wrong(self):
        for r in tasks("held"):self.assertNotEqual(wrong(r,r["gold"]),r["gold"])
def main():
    p=argparse.ArgumentParser();p.add_argument("--snap",action="store_true")
    for k in ("root","demiurge","state","workers","anarchy","out"):p.add_argument("--"+k)
    a=p.parse_args()
    if a.snap:
        v=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Snap));raise SystemExit(0 if v.wasSuccessful() else 1)
    torch.manual_seed(20261207);torch.set_num_threads(4)
    base,T,parent=load(a.root);models={"base":base}
    for i in (0,1):
        folder=Path(a.workers)/("worker-"+str(i));require(filehash(folder/"candidate.pt")==PINS["worker"+str(i)],"WORKER_PIN")
        models["worker"+str(i)]=candidate(base,folder,str(i),T)[0]
    before={k:statehash(m) for k,m in models.items()}
    sys.path.insert(0,str(Path(a.demiurge).resolve()))
    from tools import essence_v48_recurrent_neural as native
    from tools import essence_v48_recurrent_state as state
    from tools import essence_v46_oracle_descendant as oracle
    require(oracle.REVISION==prev.REV,"QWEN_PIN")
    adapter=Path(a.state)/"models/v54gen0003";verify_adapter_header(adapter/"adapter_model.safetensors");state.check_model(adapter,ESS,LINE)
    Q,q=native.load_parent(adapter,{"parent_adapter_sha256":ESS,"parent_lineage_sha256":LINE},train=False);q.eval()
    require(not any(v.requires_grad for v in q.parameters()),"TRAINABLE")
    cal=eval_rows(models,T,q,Q,tasks("cal"));conf=eval_rows(models,T,q,Q,tasks("conf"))
    nopeer,policy,trace=select(cal,conf)
    held=eval_rows(models,T,q,Q,tasks("held"));m=summarize(held,nopeer,policy)
    require(before=={k:statehash(v) for k,v in models.items()} and filehash(parent)==PIN,"NATIVE_MUTATION");state.check_model(adapter,ESS,LINE)
    out=Path(a.out);out.mkdir()
    cohorts={"cal":cal,"conf":conf,"held":held}
    crisis=anarchy(a.anarchy,out,cohorts,nopeer,policy)
    write(out/"records.json",cohorts);write(out/"anarchy.json",crisis)
    result={"schema":"janus.swarm.essence.r2.3c.composition","parent":PIN,"essence_adapter":ESS,"nopeer_policy":nopeer,"policy":policy,"trace":trace,"metrics":m,
        "anarchy":crisis,"composition_objective":m["strict_gain"] and m["losses"]==0 and any(x["admitted"] for x in trace.values()),
        "neural_increment_objective":m["neural_vs_join"]["gain"]>0 and m["neural_vs_join"]["losses"]==0 and m["neural_vs_absent"]["gain"]>0,
        "native_unchanged":True,"adapter_file_unchanged":True,"provider_calls":0,"new_gradient_steps":0,"native_admission":"HOLD","gs_delta":None,
        "records_sha256":filehash(out/"records.json"),"scope":"72 synthetic two-part tasks, 24 held; deterministic join not neural reasoning; equal source information, not equal compute; fixed families, no live organs or external blind exam"}
    write(out/"report.json",result);print("SWARM_R23C_RESULT="+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
