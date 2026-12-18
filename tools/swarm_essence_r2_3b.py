"""R2.3B: actual peer value vs matched absent, shuffled and wrong messages.
Offline experimental router; no teacher output grants authority or training.
Gold is used only for scoring and explicitly labelled negative controls."""
import argparse,json,random,sys,time,unittest
from pathlib import Path
from collections import Counter
import torch
import swarm_essence_r2_3a as prev
from swarm_intelligence_r2_2 import load,candidate,statehash,filehash,require,write,sha,canon,PIN
from swarm_essence_r2_3 import ESS,LINE,verify_adapter_header,PINS
from swarm_intelligence_r2_2a import QUERIES
SPLITS={"cal":(800,850,2026120751),"conf":(850,900,2026120752),"held":(900,950,2026120753)}
STANDALONE=("swarm","base","native_nopeer","essence","essence_nopeer")
PEERS=("native_peer","essence_peer")
# Planned calls, not measured FLOPs; cheap native-first tie break.
COST={"swarm":(0,1),"base":(0,1),"native_nopeer":(0,1),"essence":(1,0),"essence_nopeer":(1,0),
      "native_peer":(1,1),"essence_peer":(1,1)}
INCUMBENT={"lookup":"essence_peer","addition":"swarm","comparison":"swarm","missing":"swarm"}
def tasks(phase):
    lo,hi,seed=SPLITS[phase];rng=random.Random(seed);out=[]
    for q,g in QUERIES.items():
        used=set()
        for i in range(12):
            while True:
                x,y=rng.sample(range(lo,hi),2)
                if g=="comparison" and (x>y)!=(i%2==0):x,y=y,x
                if (x,y) not in used:used.add((x,y));break
            body={"schema":"janus.neural.task/1","doc":{"x":x,"y":y},"question":q,"format":"free"}
            gold={"lookup":str(x),"addition":str(x+y),"comparison":str(int(x>y)),"missing":"?"}[g]
            out.append({"id":sha(canon(body)),"body":body,"gold":gold,"group":g})
    return out
def shuffled(records,direction):
    result={}
    index=1 if direction=="native" else 0
    for g in QUERIES.values():
        valid=[r for r in records if r["task"]["group"]==g and r["messages"][index]["answer"] is not None]
        if len(valid)<2:continue
        for i,r in enumerate(valid):
            other=valid[(i+1)%len(valid)]
            result[r["task"]["id"]]={"answer":other["messages"][index]["answer"],"source_task":other["task"]["id"]}
    return result
def incorrect(task):
    g=task["group"];gold=task["gold"]
    return str(1-int(gold)) if g=="comparison" else ("999" if gold=="?" else str(int(gold)+1))
def evaluate(models,T,qwen,Q,rs):
    # Real bidirectional exchange and matched absent-message scaffold.
    rec=prev.evaluate(models,T,qwen,Q,rs)
    sh={d:shuffled(rec,d) for d in ("native","essence")}
    for r in rec:
        t=r["task"];body=t["body"];m=models[r["native_route"]]
        r["controls"]={}
        for direction,index in (("native",1),("essence",0)):
            call=(lambda v:prev.tiny(m,T,body,v,True)) if direction=="native" else (lambda v:prev.essence(qwen,Q,body,v,True))
            actual=r["messages"][index]["answer"]
            perm=sh[direction].get(t["id"]);wrong=incorrect(t)
            require(wrong!=t["gold"] and prev.clean(wrong)==wrong,"NEGATIVE_CONTROL")
            # Keep missingness matched: invalid real messages abstain in every arm.
            r["responses"][direction+"_shuffle"]=call(perm["answer"]) if perm else r["responses"][direction+"_nopeer"]
            r["responses"][direction+"_wrong"]=call(wrong) if actual is not None else r["responses"][direction+"_nopeer"]
            r["controls"][direction]={"real_available":actual is not None,"shuffle":perm,
                "wrong":wrong if actual is not None else None,"control_not_peer":True}
    return rec
def ok(r,k):return r["responses"][k]["answer"]==r["task"]["gold"]
def paired(rs,k,ref):
    w=l=0
    for r in rs:
        refkey=ref(r) if callable(ref) else ref
        w+=int(ok(r,k) and not ok(r,refkey));l+=int(ok(r,refkey) and not ok(r,k))
    return {"wins":w,"losses":l,"gain":w-l,"n":len(rs)}
def group_rows(rs,g):return [r for r in rs if r["task"]["group"]==g]
def inc(r):return INCUMBENT[QUERIES[r["task"]["body"]["question"]]]
def rank(k,scores):return (-scores[k]["gain"],*COST[k],k)
def calibrate(cal,conf):
    nopeer={};policy={};trace={}
    for g in QUERIES.values():
        a=group_rows(cal,g);b=group_rows(conf,g)
        scores={k:paired(a,k,"swarm") for k in STANDALONE}
        # A no-peer baseline can be retained on a tie; confirm exact noninferiority.
        good=[k for k in STANDALONE if scores[k]["losses"]==0 and scores[k]["gain"]>=0]
        k=min(good,key=lambda k:rank(k,scores))
        confirm=paired(b,k,"swarm")
        baseline=k if confirm["losses"]==0 and confirm["gain"]>=0 else "swarm"
        nopeer[g]=baseline
        # Require gains beyond BOTH selected standalone and prior R2.3A route,
        # plus paired gain over identical-format shuffled messages.
        def peer_scores(rs,k):
            d=k.split("_")[0];valid=[r for r in rs if r["controls"][d]["shuffle"] is not None]
            return {"standalone":paired(rs,k,baseline),"incumbent":paired(rs,k,inc),
                "shuffle":paired(valid,k,d+"_shuffle")}
        def admissible(s):
            return (s["standalone"]["gain"]>=2 and s["standalone"]["losses"]==0
                and s["incumbent"]["losses"]==0 and s["incumbent"]["gain"]>=0
                and s["shuffle"]["gain"]>=1 and s["shuffle"]["n"]>=2)
        ps={k:peer_scores(a,k) for k in PEERS}
        eligible=[k for k in PEERS if admissible(ps[k])]
        pick=min(eligible,key=lambda k:(-ps[k]["standalone"]["gain"],*COST[k],k)) if eligible else None
        check=peer_scores(b,pick) if pick else None
        # On a failed communication gate preserve the strongest confirmed
        # standalone only if it does not lose old R2.3A correct answers.
        safe_base=all(paired(rs,baseline,inc)["losses"]==0 for rs in (a,b))
        fallback=baseline if safe_base else INCUMBENT[g]
        selected=pick if check and admissible(check) else fallback
        policy[g]=selected
        trace[g]={"standalone_cal":scores,"standalone_confirmation":confirm,"baseline":baseline,
            "peer_cal":ps,"candidate":pick,"peer_confirmation":check,"new_peer_admitted":bool(check and admissible(check)),
            "fallback":fallback,"selected":selected}
    return nopeer,policy,trace
def summarize(held,nopeer,policy):
    counts={k:sum(ok(r,k) for r in held) for k in held[0]["responses"]}
    paths=Counter();learn=[];gains=Counter()
    for r in held:
        g=QUERIES[r["task"]["body"]["question"]];k=policy[g];n=nopeer[g];old=inc(r)
        r["route"]={"chosen":k,"nopeer":n,"incumbent":old};paths[k]+=1
        a,b,c=ok(r,k),ok(r,n),ok(r,old)
        gains.update(router=int(a),nopeer_router=int(b),incumbent=int(c),wins_nopeer=int(a and not b),
            losses_nopeer=int(b and not a),wins_incumbent=int(a and not c),losses_incumbent=int(c and not a))
        if a and not c:learn.append({"task_id":r["task"]["id"],"answer":r["task"]["gold"],"source":"deterministic_exam","training_authority":False})
    effects={}
    for d in ("native","essence"):
        actual=[r for r in held if r["controls"][d]["real_available"]]
        shuffled_rows=[r for r in actual if r["controls"][d]["shuffle"] is not None]
        effects[d]={"real_vs_absent":paired(actual,d+"_peer",d+"_nopeer"),
            "real_vs_shuffle":paired(shuffled_rows,d+"_peer",d+"_shuffle"),
            "wrong_vs_absent":paired(actual,d+"_wrong",d+"_nopeer"),
            "shuffle_equals_gold":sum(r["controls"][d]["shuffle"]["answer"]==r["task"]["gold"] for r in shuffled_rows),
            "wrong_followed":sum(r["responses"][d+"_wrong"]["answer"]==r["controls"][d]["wrong"] for r in actual),
            "real_valid":len(actual),"wrong_control_n":len(actual)}
    strongest=max(counts[k] for k in STANDALONE)
    return {"n":len(held),"exact":counts,"routes":dict(paths),"paired_router":dict(gains),"effects":effects,
      "strongest_single_nopeer":strongest,"verified_quarantine":learn,
      "strict_gain_over_nopeer":gains["router"]>max(strongest,gains["nopeer_router"]),
      "zero_losses_vs_incumbent":gains["losses_incumbent"]==0,
      "zero_losses_vs_nopeer":gains["losses_nopeer"]==0}
class Snap(unittest.TestCase):
    def test_tasks(self):
        sets=[{r["id"] for r in tasks(p)} for p in SPLITS]
        self.assertTrue(all(len(s)==48 for s in sets));self.assertEqual(len(set.union(*sets)),144)
    def test_wrong(self):
        for r in tasks("held"):self.assertNotEqual(incorrect(r),r["gold"])
    def test_reply(self):
        r=tasks("held")[0];p=prev.wire(r,"essence","123")
        self.assertEqual(prev.peer_value(r,p,"essence"),"123")
        p["answer"]="456"
        with self.assertRaises(ValueError):prev.peer_value(r,p,"essence")
    def test_abstention(self):
        r=tasks("held")[0];p=prev.wire(r,"essence","not a numeric answer")
        self.assertIsNone(prev.peer_value(r,p,"essence"))
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--snap",action="store_true")
    for k in ("root","demiurge","state","workers","out"):p.add_argument("--"+k)
    a=p.parse_args()
    if a.snap:
        result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Snap))
        raise SystemExit(0 if result.wasSuccessful() else 1)
    torch.manual_seed(20261207);torch.set_num_threads(4)
    base,T,parent=load(a.root);models={"base":base}
    for i in (0,1):
        folder=Path(a.workers)/("worker-"+str(i))
        require(filehash(folder/"candidate.pt")==PINS["worker"+str(i)],"WORKER_PIN")
        models["worker"+str(i)]=candidate(base,folder,str(i),T)[0]
    before={k:statehash(m) for k,m in models.items()}
    sys.path.insert(0,str(Path(a.demiurge).resolve()))
    from tools import essence_v48_recurrent_neural as native
    from tools import essence_v48_recurrent_state as state
    from tools import essence_v46_oracle_descendant as oracle
    require(oracle.REVISION==prev.REV and oracle.MODEL=="Qwen/Qwen2.5-0.5B-Instruct","QWEN_PIN")
    adapter=Path(a.state)/"models/v54gen0003";verify_adapter_header(adapter/"adapter_model.safetensors")
    state.check_model(adapter,ESS,LINE)
    Q,qwen=native.load_parent(adapter,{"parent_adapter_sha256":ESS,"parent_lineage_sha256":LINE},train=False)
    qwen.eval();require(not any(p.requires_grad for p in qwen.parameters()),"QWEN_TRAINABLE")
    start=time.perf_counter()
    cal=evaluate(models,T,qwen,Q,tasks("cal"));conf=evaluate(models,T,qwen,Q,tasks("conf"))
    nopeer,policy,trace=calibrate(cal,conf)
    held=evaluate(models,T,qwen,Q,tasks("held"));m=summarize(held,nopeer,policy)
    new_routes=sum(x["new_peer_admitted"] for x in trace.values())
    objective=new_routes>0 and m["strict_gain_over_nopeer"] and m["zero_losses_vs_incumbent"] and m["zero_losses_vs_nopeer"]
    require(before=={k:statehash(v) for k,v in models.items()} and filehash(parent)==PIN,"NATIVE_MUTATED")
    state.check_model(adapter,ESS,LINE)
    out=Path(a.out);out.mkdir();write(out/"records.json",{"cal":cal,"conf":conf,"held":held})
    result={"schema":"janus.swarm.essence.r2.3b.epistemic","parent":PIN,"essence_adapter":ESS,"qwen_revision":prev.REV,
      "nopeer_policy":nopeer,"policy":policy,"calibration_trace":trace,"new_peer_routes":new_routes,"metrics":m,
      "objective":objective,"native_unchanged":True,"adapter_file_unchanged":True,"provider_calls":0,"new_gradient_steps":0,
      "native_admission":"HOLD","gs_delta":None,"records_sha256":filehash(out/"records.json"),"wall_seconds":time.perf_counter()-start,
      "scope":"144 synthetic tasks, 48 held; one fixed seed per cohort; same CPU provider; gold only scores and labelled incorrect controls; offline routing, not live AURA or BEACON; cost tie break counts planned model calls, not matched compute"}
    write(out/"report.json",result);print("SWARM_R23B_RESULT="+json.dumps(result,sort_keys=True),flush=True)
if __name__=="__main__":main()
