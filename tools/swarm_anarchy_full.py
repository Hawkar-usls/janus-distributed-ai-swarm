"""Full ANARCHY R1–R1.4 contract audit and FLOW R2.6 coupling.
Real archived neural evidence; retrospective logical replay is not prospective
validation, and acquired-immunity fixtures do not prove live benefit."""
import argparse,hashlib,json,sys
from pathlib import Path
PINS={"anarchy_r1_shadow.py":"bbc9a7cfec943cf4abbc87c9c60f0810f234e8d9",
"anarchy_r11_journal.py":"3ec4d4ee12aba93ad97a3161248ac0fbdfe4802e",
"anarchy_r12_adaptive.py":"9fa63f77f07ecf1f016420538837f7ed475723ae",
"anarchy_r13_prospective.py":"8fa9c22e42287e75b3c74c6109bde3079e4df522",
"anarchy_r14_acquired.py":"32ffd6ca42d1705e74a04af301a7f4f8370e7e4a"}
FLOW="e15c709f28f43294486f7d1bde2a8156dfdc5274"
A="b10181f1c48a5144c5700e20cea3fab3cbe7216fe7e822ae6abeba91d30d9f34"
B="85d9c4efa8f20135bd5d42f6ed5056576fc09ac853dce45bf970cf7e3c9fe34d"
def req(v,m):
    if not v:raise ValueError(m)
def sha(b):return hashlib.sha256(b).hexdigest()
def blob(p):
    b=Path(p).read_bytes();return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\x00"+b).hexdigest()
def read(folder,pin):
    p=Path(folder);raw=(p/"records.json").read_bytes();r=json.loads((p/"report.json").read_bytes())
    req(sha(raw)==pin==r["records_sha256"] and r["native_admission"]=="HOLD","EXAM_PIN")
    return r
def main():
    p=argparse.ArgumentParser()
    for k in ("anarchy","flow","a","b","out"):p.add_argument("--"+k,required=True)
    a=p.parse_args();root=Path(a.anarchy).resolve();flow=Path(a.flow).resolve()
    for name,pin in PINS.items():req(blob(root/"tools"/name)==pin,"ANARCHY_SOURCE_DRIFT")
    req(blob(flow/"tools/flow_r26_anarchy.py")==FLOW and blob(flow/"tools/anarchy_r1_shadow.py")==PINS["anarchy_r1_shadow.py"],"FLOW_PIN")
    sys.path.insert(0,str(root/"tools"));sys.path.insert(0,str(flow/"tools"));sys.path.insert(0,str(flow))
    import anarchy_r1_shadow as r1
    import anarchy_r11_journal as r11
    import anarchy_r12_adaptive as r12
    import anarchy_r13_prospective as r13
    import anarchy_r14_acquired as r14
    for m in (r1,r11,r12,r13,r14):m.self_test()
    from tools import flow_r26_anarchy as f
    # FLOW uses resource identifiers. Exercise its exact sensing contract on
    # a separately labelled fixture, never pretend provider states are organs.
    names=list(f.NAMES);req(len(names)>=2,"FLOW_INVENTORY")
    ev={n:{"state":"FLOW","verified":True,"receipt":"fixture:"+n} for n in names}
    ev[names[0]]={"state":"IMPAIRED","verified":True,"receipt":"fixture:bad"}
    ev[names[1]]={"state":"CRITICAL","verified":False,"receipt":"fixture:unknown"}
    fs,fr,restricted=f.sense(f.Snapshot(),0,ev)
    req(restricted==[names[0]] and names[1] in fr["unknown"] and fs.debt==0,"FLOW_RESTRICTION")
    x=read(a.a,A);y=read(a.b,B)
    req(x["metrics"]["peer_effect_essence"]["gain"]==-6 and y["metrics"]["effects"]["essence"]["real_vs_absent"]["gain"]==-5,"MEASURED_EFFECT")
    out=Path(a.out);out.mkdir()
    j=r11.Journal(out/"anarchy.sqlite");pro=r13.Prospective(j)
    organs=["PEER_EXPERIMENT","ROUTER","NATIVE_RUNTIME"];deps={"ROUTER":["PEER_EXPERIMENT"]}
    allow={}
    def verify(raw,proof):return allow.get(raw)==proof and proof is not None
    def packet(organ,status,t,pin):
        payload=dict(organ=organ,state=status,observed_at=t,source="PINNED_REPLAY",event_id=pin+":"+organ)
        raw=r11.canonical(payload).encode();proof=sha(raw);allow[raw]=proof
        return dict(payload=payload,proof=proof)
    head,first=j.step("GENESIS",100,[packet("PEER_EXPERIMENT","IMPAIRED",100,A),packet("ROUTER","FLOW",100,A)],verify,organs,deps)
    # Already known historical outcome; exercise register/resolve API only.
    fid=pro.register(head,"PEER_EXPERIMENT",5000,200,10,"RETROSPECTIVE_FIXTURE")
    unk=pro.register(head,"NATIVE_RUNTIME",5000,200,10,"RETROSPECTIVE_FIXTURE")
    head,second=j.step(head,200,[packet("PEER_EXPERIMENT","IMPAIRED",200,B),packet("ROUTER","FLOW",200,B)],verify,organs,deps)
    analysis=r12.analyze(j,organs,deps,200,free_units=None)
    req(analysis["organs"]["PEER_EXPERIMENT"]["bounded_exposure_seconds"]==100,"LOGICAL_EXPOSURE")
    req(analysis["candidate_upstream_roots"]==["PEER_EXPERIMENT"] and analysis["organs"]["NATIVE_RUNTIME"]["state"]=="UNKNOWN","ROOT_AND_UNKNOWN")
    head,_=j.step(head,211,[],verify,organs,deps)
    retrospective=pro.resolve(fid,head);unknown=pro.resolve(unk,head)
    req(retrospective["outcome"]==0 and unknown["status"]=="UNKNOWN","FORECAST_API")
    memory=r14.ImmuneMemory([])
    immune={s:memory.recommend(("negative_peer_effect",),observation_state=s) for s in ("IMPAIRED","FLOW","UNKNOWN")}
    req(all(v["action"] is None for v in immune.values()),"NO_UNPROVEN_IMMUNITY")
    saved=j.read()[0];j.db.close();j=r11.Journal(out/"anarchy.sqlite");req(j.read()[0]==saved,"REOPEN");j.db.close()
    report={"schema":"janus.swarm.anarchy.full_contract/1","modules":{"R1":"SELF_TEST_PASS","R1.1":"SELF_TEST_AND_REPLAY_PASS","R1.2":"SELF_TEST_AND_LOGICAL_RISK_PASS","R1.3":"SELF_TEST_AND_RETROSPECTIVE_API_PASS","R1.4":"SELF_TEST_AND_INSUFFICIENT_SUPPORT_ABSTENTION_PASS","FLOW_R2.6":"SENSE_FIXTURE_PASS"},
      "source_pins":PINS,"flow_pin":FLOW,"actual_peer_effects":[-6,-5],"first":first,"second":second,
      "adaptive":analysis,"retrospective_outcome":retrospective,"unknown_outcome":unknown,"forecast_metrics":{"scoring_scope":"retrospective API exercise only"},
      "immune_advice":immune,"flow_fixture":{"restricted":restricted,"unknown":fr["unknown"],"debt":fs.debt},
      "journal_head":saved,"native_runtime":"UNKNOWN","native_admission":False,"paid_calls":0,"external_effects":0,"gs_delta":0,
      "scope":"R1–R1.4 actual source calls. Logical times 100/200/211 are artificial, not measured wall time. R1.3 known outcome replay, not prospective skill. R1.4 no learning from two overlapping experimental cohorts; its synthetic self-test is not native acquisition. FLOW sensing only, no resource execution. No live integration."}
    (out/"report.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print("SWARM_ANARCHY_FULL_RESULT="+json.dumps(report,sort_keys=True),flush=True)
if __name__=="__main__":main()
