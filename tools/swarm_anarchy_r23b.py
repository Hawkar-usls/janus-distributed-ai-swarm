"""Bind actual R2.3A/B research reports to pinned ANARCHY shadow evaluator.
Observation epochs are experimental cohorts, not elapsed operational time.
No live crisis claim or actuator. All negative evidence remains archived."""
import argparse,hashlib,json,sys
from pathlib import Path
A="b10181f1c48a5144c5700e20cea3fab3cbe7216fe7e822ae6abeba91d30d9f34"
B="85d9c4efa8f20135bd5d42f6ed5056576fc09ac853dce45bf970cf7e3c9fe34d"
MODULE="bbc9a7cfec943cf4abbc87c9c60f0810f234e8d9"
def require(v,m):
    if not v:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def write(p,x):Path(p).write_text(json.dumps(x,sort_keys=True,indent=2)+"\n")
def get(folder,pin,schema):
    p=Path(folder);raw=(p/"records.json").read_bytes();r=json.loads((p/"report.json").read_bytes())
    require(sha(raw)==pin==r["records_sha256"] and r["schema"]==schema,"EVIDENCE_PIN")
    require(r["native_admission"]=="HOLD" and r["provider_calls"]==0 and r["new_gradient_steps"]==0,"AUTHORITY")
    return r
def main():
    p=argparse.ArgumentParser()
    for k in ("demiurge","a","b","out"):p.add_argument("--"+k,required=True)
    x=p.parse_args();root=Path(x.demiurge)/"tools";raw=(root/"anarchy_r1_shadow.py").read_bytes()
    require(hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()==MODULE,"ANARCHY_PIN")
    sys.path.insert(0,str(root.resolve()))
    from anarchy_r1_shadow import Observation,Snapshot,evaluate,self_test
    self_test()
    a=get(x.a,A,"janus.swarm.essence.r2.3a.dialogue")
    b=get(x.b,B,"janus.swarm.essence.r2.3b.epistemic")
    require(a["metrics"]["peer_effect_essence"]["gain"]==-6 and b["metrics"]["effects"]["essence"]["real_vs_absent"]["gain"]==-5,"PAIR_METRICS")
    require(b["new_peer_routes"]==0 and b["metrics"]["zero_losses_vs_incumbent"] is True,"SAFE_FALLBACK")
    require(b["metrics"]["paired_router"]["router"]==b["metrics"]["paired_router"]["incumbent"]==30,"ROUTER_METRICS")
    # Verified = pinned research receipts, not independent or authenticated live telemetry.
    # Mark repeated negative paired effects as local impairment of the optional
    # peer-conditioned experiment, not a critical failure of ESSENCE or JANUS.
    deps={"R23_ROUTER":["ESSENCE_PEER_EXPERIMENT"],"NATIVE_RUNTIME":[]}
    s=Snapshot();history=[]
    for tick,pin in enumerate((A,B)):
        obs=[Observation("ESSENCE_PEER_EXPERIMENT","IMPAIRED",pin+":peer",True),
             Observation("R23_ROUTER","FLOW",pin+":router",True),
             Observation("NATIVE_RUNTIME","UNKNOWN",pin+":native",False)]
        s,r=evaluate(s,tick,obs,dependencies=deps,free_budget=0)
        history.append({"epoch":tick,"records_sha256":pin,"report":r,"unrest":dict(s.unrest)})
    require(s.debt==0 and s.unrest["ESSENCE_PEER_EXPERIMENT"]==2 and not history[-1]["report"]["critical"],"LOCAL_NOT_SYSTEMIC")
    # Same observation replay must not add debt or unrest.
    prior=s;s,rep=evaluate(s,2,[Observation("ESSENCE_PEER_EXPERIMENT","IMPAIRED",B+":peer",True)],dependencies=deps)
    require(s.debt==prior.debt and s.unrest==prior.unrest and "ESSENCE_PEER_EXPERIMENT" in rep["unknown"],"REPLAY")
    result={"schema":"janus.swarm.anarchy.r2.3b.binding","evidence_class":"PINNED_SYNTHETIC_NEURAL_EXAM",
      "anarchy_source_blob":MODULE,"records":[A,B],"paired_effect":[-6,-5],"epochs":history,
      "local_unrest":dict(s.unrest),"system_debt":s.debt,"native_runtime":"UNKNOWN",
      "replay_ignored":True,"action":"ADVISORY_KEEP_NOPEER_REFERENCE_AND_TEST_COMPLEMENTARY_SUBTASKS",
      "native_admission":False,"external_effects":0,"paid_calls":0,"gs_delta":0,
      "scope":"two distinct controlled cohorts, not chronological failure duration; impairment mapping selected by experiment designer; no live telemetry or production crisis claim"}
    out=Path(x.out);out.mkdir();write(out/"report.json",result)
    print("R23B_ANARCHY_RESULT="+json.dumps(result,sort_keys=True))
if __name__=="__main__":main()
