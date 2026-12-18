"""R1.5: conservative risk calibration, independent confirmation, durable audit.
Synthetic single-runner experiment. No native organs, providers or paid calls.
"""
import json
import math
import os
import tempfile
import time
import unittest
from collections import Counter
from pathlib import Path
from swarm_intelligence_r1 import encode,digest,Rowan
from swarm_intelligence_r1_2 import Stats,dataset,correct,NODES,DIM,TRAIN,VALID,TEST,MODES
from swarm_intelligence_r1_3 import keys,packet,receive,FeatureModel,gate,BUDGET
from swarm_intelligence_r1_4 import Adaptive

CAL=tuple(range(84,108))
CONF=tuple(range(108,132))
HELD=tuple(range(132,156))
ALPHAS=(.25,.5,1.)
POLICIES=tuple((a,m,l) for a in ALPHAS for m in (1,2,3,4) for l in (0,1))
FALLBACK=(0.,99,0)

def paired(local,candidate,rows):
    wins=losses=0
    for x,y in rows:
        a=local.predict(x)==y;b=candidate.predict(x)==y
        wins+=int(b and not a);losses+=int(a and not b)
    return wins,losses

def admissible(c,policy):
    a,m,l=policy
    return a>0 and c["wins"]-c["losses"]>=m and c["losses"]<=l

def collect(seeds,phase,private,public):
    rows=[]
    for mode in MODES:
        for seed in seeds:
            locals=[]
            for i in range(NODES):
                s=Stats()
                for x,y in dataset(seed,mode,i,"train",TRAIN):s.learn(x,y)
                locals.append(s)
            epoch=f"r1.5:{phase}:{mode}:{seed}"
            packets=[packet(s,i,epoch,private) for i,s in enumerate(locals)]
            for i,s in enumerate(locals):
                val=dataset(seed,mode,i,"validation",VALID)
                ev=dataset(seed,mode,i,"test" if phase=="held" else phase,TEST)
                quota=Rowan(BUDGET)
                peers,rejected=receive([p for j,p in enumerate(packets) if j!=i],epoch,public,quota,i)
                assert len(peers)==NODES-1
                full=s
                for p in peers.values():full=full.merge(p)
                selective=FeatureModel(s,peers)
                previous,_,_=gate(s,full,selective,val)
                r14=Adaptive(s,peers,.5)
                base=correct(s,ev)
                row={"phase":phase,"mode":mode,"seed":seed,"node":i,"isolated":base,
                     "r1_3":correct(previous,ev),"r1_4":correct(r14,ev) if correct(r14,val)-correct(s,val)>=1 else base,
                     "selective_only":correct(selective,ev),"candidates":[],
                     "bytes":BUDGET-quota.remaining,"verified":len(peers),"rejected":rejected,
                     "packet_ids":[p[0] for p in packets],"local_stats":json.loads(s.packet(i)),
                     "peer_stats":{str(j):json.loads(p.packet(j)) for j,p in peers.items()}}
                for alpha in ALPHAS:
                    model=Adaptive(s,peers,alpha)
                    central=Adaptive(s,{j:p for j,p in enumerate(locals) if j!=i},alpha)
                    w,l=paired(s,model,val);cw,cl=paired(s,central,val)
                    e,ce=correct(model,ev),correct(central,ev)
                    assert (w,l,e)==(cw,cl,ce)
                    row["candidates"].append({"alpha":alpha,"wins":w,"losses":l,"eval":e,
                        "central_eval":ce,"central_wins":cw,"central_losses":cl,
                        "source_weights":[sum(w.get(j,0.) for w in model.weights) for j in range(NODES)]})
                rows.append(row)
    return rows

def summarize(rows,policy):
    out=Counter()
    for r in rows:
        c=next((c for c in r["candidates"] if c["alpha"]==policy[0]),None)
        take=c is not None and admissible(c,policy)
        v=c["eval"] if take else r["isolated"]
        central=c["central_eval"] if take else r["isolated"]
        out.update({"isolated":r["isolated"],"r1_3":r["r1_3"],"r1_4":r["r1_4"],
            "selective_only":r["selective_only"],"r1_5":v,"central_r1_5":central,
            "harm_r1_3":int(r["r1_3"]<r["isolated"]),"harm_r1_4":int(r["r1_4"]<r["isolated"]),
            "harm_r1_5":int(v<r["isolated"]),"accepted":int(take),"nodes":1,"test_n":TEST,
            "transfer_bytes":r["bytes"],"verified_packets":r["verified"]})
    return dict(out)

def eligible(v):
    # Strict per-domain point-estimate guard; not a confidence guarantee.
    return v["accepted"]>0 and v["r1_5"]>=v["isolated"] and v["harm_r1_5"]<=v["harm_r1_3"]

def calibrate(rows):
    if not rows or any(r["phase"]!="cal" for r in rows):raise ValueError("calibration only")
    table=[]
    for p in POLICIES:
        modes={m:summarize([r for r in rows if r["mode"]==m],p) for m in MODES}
        v=summarize(rows,p)
        table.append({"policy":p,"overall":v,"modes":modes,"eligible":all(eligible(x) for x in modes.values())})
    good=[t for t in table if t["eligible"]]
    if not good:return FALLBACK,table
    best=max(good,key=lambda t:(t["overall"]["r1_5"],-t["overall"]["harm_r1_5"],t["policy"][1],-t["policy"][0],-t["policy"][2]))
    return best["policy"],table

def confirm(rows,policy):
    if not rows or any(r["phase"]!="conf" for r in rows):raise ValueError("confirmation only")
    modes={m:summarize([r for r in rows if r["mode"]==m],policy) for m in MODES}
    return (policy if all(eligible(v) for v in modes.values()) else FALLBACK),modes

def cluster_interval(rows,policy):
    # Descriptive paired normal approximation over independent seed clusters;
    # modes within a seed are grouped, not treated as independent observations.
    gains=[]
    for seed in sorted({r["seed"] for r in rows}):
        v=summarize([r for r in rows if r["seed"]==seed],policy)
        gains.append((v["r1_5"]-v["isolated"])/v["test_n"])
    mean=sum(gains)/len(gains)
    se=math.sqrt(sum((g-mean)**2 for g in gains)/(len(gains)-1)/len(gains)) if len(gains)>1 else 0.
    return [mean-1.96*se,mean+1.96*se]

def write_evidence(path,rows,result):
    path=Path(path);path.mkdir(parents=True,exist_ok=True)
    raw=b"".join(encode(r)+b"\n" for r in rows)
    (path/"records.jsonl").write_bytes(raw)
    result["archive"]={"records":len(rows),"sha256":digest(raw),"bytes":len(raw)}
    payload=encode(result)+b"\n"
    (path/"result.json").write_bytes(payload)
    manifest={"records.jsonl":digest(raw),"result.json":digest(payload)}
    (path/"manifest.json").write_bytes(encode(manifest)+b"\n")
    for name,key in manifest.items():assert digest((path/name).read_bytes())==key
    return result

def benchmark(path):
    start=time.monotonic();cpu=time.process_time()
    with tempfile.TemporaryDirectory() as d:
        private,public=keys(d)
        cal=collect(CAL,"cal",private,public)
        candidate,table=calibrate(cal)
        conf=collect(CONF,"conf",private,public)
        policy,confirmation=confirm(conf,candidate)
        held=collect(HELD,"held",private,public)
        overall=summarize(held,policy)
        modes={m:summarize([r for r in held if r["mode"]==m],policy) for m in MODES}
        result={"schema":"janus.swarm.r1.5.result","calibration_seeds":list(CAL),"confirmation_seeds":list(CONF),
                "held_seeds":list(HELD),"candidate":candidate,"policy":policy,"confirmation":confirmation,
                "calibration":table,"modes":modes,"overall":overall,"paired_gain_interval":cluster_interval(held,policy),
                "risk_objective":all(eligible(v) for v in modes.values()),
                "wall_seconds":round(time.monotonic()-start,3),"process_cpu_seconds":round(time.process_time()-cpu,3),
                "budget":"matched labeled examples on held arms; extra calibration and signature subprocess CPU not included in process CPU",
                "scope":"synthetic single-runner, no native model or live KEY/ROWAN"}
        return write_evidence(path,cal+conf+held,result)

class Snap(unittest.TestCase):
    def test_disjoint(self):
        self.assertEqual(len(set(CAL+CONF+HELD)),72)
        self.assertFalse(set(CAL+CONF+HELD)&set(range(84)))
    def test_risk_gate(self):
        self.assertFalse(admissible({"wins":5,"losses":2},(.5,2,1)))
        self.assertTrue(admissible({"wins":3,"losses":1},(.5,2,1)))
    def test_fallback(self):
        self.assertFalse(admissible({"wins":32,"losses":0},FALLBACK))
    def test_calibration_boundary(self):
        with self.assertRaises(ValueError):calibrate([{"phase":"held"}])
    def test_confirmation_boundary(self):
        with self.assertRaises(ValueError):confirm([{"phase":"cal"}],(.5,2,1))
    def test_paired_identity(self):
        s=Stats()
        self.assertEqual(paired(s,s,[((0,)*DIM,0)]),(0,0))
    def test_eligible_requires_transfer(self):
        self.assertFalse(eligible({"accepted":0,"r1_5":100,"isolated":100,"harm_r1_5":0,"harm_r1_3":1}))
    def test_eligible_rejects_regression(self):
        self.assertFalse(eligible({"accepted":1,"r1_5":101,"isolated":100,"harm_r1_5":2,"harm_r1_3":1}))
    def test_archive_integrity(self):
        with tempfile.TemporaryDirectory() as d:
            r=write_evidence(d,[{"negative":True}],{})
            self.assertEqual(r["archive"]["sha256"],digest((Path(d)/"records.jsonl").read_bytes()))
    def test_central_and_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            p,q=keys(d);rows=collect([84],"cal",p,q)
            v=summarize(rows,FALLBACK)
            self.assertEqual(v["r1_5"],v["isolated"])
            self.assertEqual(v["verified_packets"],36)
            v=summarize(rows,(.5,1,1))
            self.assertEqual(v["r1_5"],v["central_r1_5"])

if __name__=="__main__":
    run=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Snap))
    if not run.wasSuccessful():raise SystemExit(1)
    result=benchmark(os.environ.get("SWARM_EVIDENCE","swarm-r1-5-evidence"))
    # Detailed calibration table in artifact; concise result in job log.
    print("SWARM_R1_5_RESULT="+json.dumps({k:v for k,v in result.items() if k!="calibration"},sort_keys=True),flush=True)
