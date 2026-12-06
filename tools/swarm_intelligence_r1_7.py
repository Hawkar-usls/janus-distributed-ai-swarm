"""R1.7: reference orchestration of immutable specialist cortices.
Synthetic data only. No native admission, external provider or network authority.
"""
import json, tempfile, time, unittest
from collections import Counter
from itertools import combinations
from swarm_intelligence_r1 import encode,digest,Rowan
from swarm_intelligence_r1_2 import Stats,dataset,correct,NODES,DIM,TRAIN,VALID,TEST,MODES
from swarm_intelligence_r1_3 import keys,packet,receive,FeatureModel,BUDGET
from swarm_intelligence_r1_6 import core,specialist
from swarm_intelligence_r1_5 import write_evidence

CAL=tuple(range(228,252))
CONF=tuple(range(252,276))
HELD=tuple(range(276,300))
POLICIES=((1,0),(1,1),(2,1),(2,2),(3,2),(4,2))
FALLBACK=(99,0)

def library(local,peers):
    """Bounded deterministic specialist factory. Parent ids identify model snapshots."""
    base=core(local)
    out={}
    ids=sorted(peers)
    for k in range(1,min(3,len(ids))+1):
        for subset in combinations(ids,k):
            model=specialist(local,{i:peers[i] for i in subset})
            record={"core":base.fingerprint(),"peers":[digest(peers[i].packet(i)) for i in subset],
                    "model":model.fingerprint(),"sources":subset}
            out[digest(encode(record))]=(model,record)
    return base,out

def fit_router(base,lib,val):
    """Forecast by validation score; never consume evaluation labels."""
    b=correct(base,val)
    ranked=[]
    for key,(m,r) in sorted(lib.items()):
        p=[(base.predict(x)==y,m.predict(x)==y) for x,y in val]
        wins=sum(not a and z for a,z in p);losses=sum(a and not z for a,z in p)
        ranked.append((wins-losses,losses,len(r["sources"]),key,wins))
    return sorted(ranked,key=lambda v:(-v[0],v[1],v[2],v[3]))

def select(ranked,policy):
    gain,cap=policy
    return next((x[3] for x in ranked if x[0]>=gain and x[1]<=cap),None)

def execute(base,lib,key,x,protected=False):
    if protected or key not in lib:return base.predict(x),0
    return lib[key][0].predict(x),1

def evaluate(base,lib,key,rows,protected=False):
    out=Counter()
    for x,y in rows:
        a=base.predict(x)==y
        p,n=execute(base,lib,key,x,protected)
        b=p==y
        out.update(correct=int(b),active=n,wins=int(b and not a),losses=int(a and not b))
    return dict(out)

def collect(seeds,phase,priv,pub):
    rows=[]
    for mode in MODES:
        for seed in seeds:
            locals=[]
            for i in range(NODES):
                s=Stats()
                for x,y in dataset(seed,mode,i,"train",TRAIN):s.learn(x,y)
                locals.append(s)
            epoch=f"r1.7:{phase}:{mode}:{seed}"
            packets=[packet(s,i,epoch,priv) for i,s in enumerate(locals)]
            for i,s in enumerate(locals):
                val=dataset(seed,mode,i,"validation",VALID)
                ev=dataset(seed,mode,i,"test" if phase=="held" else phase,TEST)
                q=Rowan(BUDGET)
                peers,rejected=receive([p for j,p in enumerate(packets) if j!=i],epoch,pub,q,i)
                assert len(peers)==NODES-1
                b,lib=library(s,peers)
                central,clib=library(s,{j:p for j,p in enumerate(locals) if j!=i})
                assert b==central and lib==clib
                before=b.fingerprint();rank=fit_router(b,lib,val)
                crank=fit_router(central,clib,val)
                assert rank==crank
                protected=evaluate(b,lib,next(iter(lib)),ev,True)
                isolated=correct(s,ev)
                assert protected["correct"]==isolated and protected["active"]==0
                assert all(execute(b,lib,next(iter(lib)),x,True)==(s.predict(x),0) for x,_ in ev)
                candidates=[]
                for policy in POLICIES:
                    chosen=select(rank,policy)
                    v=evaluate(b,lib,chosen,ev)
                    cv=evaluate(central,clib,select(crank,policy),ev)
                    assert v==cv
                    candidates.append({"policy":policy,"chosen":chosen,"eval":v,"central":cv})
                assert b.fingerprint()==before==core(s).fingerprint()
                rows.append({"phase":phase,"mode":mode,"seed":seed,"node":i,"isolated":isolated,
                    "core_hash":before,"core_unchanged":True,"protected":protected,
                    "library":{k:{**r,"snapshot":{"prior":m.prior,"probs":m.probs}} for k,(m,r) in lib.items()},
                    "rank":rank,"candidates":candidates,"verified":len(peers),"bytes":BUDGET-q.remaining,
                    "packet_ids":[p[0] for p in packets],"rejected":rejected})
    return rows

def summarize(rows,p):
    out=Counter()
    for r in rows:
        c=next((x for x in r["candidates"] if x["policy"]==p),None)
        v=c["eval"] if c else {"correct":r["isolated"],"active":0,"wins":0,"losses":0}
        out.update(isolated=r["isolated"],r1_7=v["correct"],central=c["central"]["correct"] if c else v["correct"],
            test_n=TEST,nodes=1,active=v["active"],selected=int(v["active"]>0),
            harm=int(v["correct"]<r["isolated"]),wins=v["wins"],losses=v["losses"],
            core_unchanged=int(r["core_unchanged"]),protected_active=r["protected"]["active"],
            protected_correct=r["protected"]["correct"],library_entries=len(r["library"]),
            verified=r["verified"],bytes=r["bytes"])
    return dict(out)

def modes(rows,p):return {m:summarize([r for r in rows if r["mode"]==m],p) for m in MODES}

def eligible(v):
    # Fixed descriptive guard, not a statistical guarantee.
    return v["active"]>0 and v["r1_7"]>v["isolated"] and v["harm"]<=max(1,v["nodes"]//20)

def calibrate(rows):
    if not rows or any(r["phase"]!="cal" for r in rows):raise ValueError("calibration only")
    table=[{"policy":p,"overall":summarize(rows,p),"modes":modes(rows,p)} for p in POLICIES]
    good=[t for t in table if all(eligible(v) for v in t["modes"].values())]
    return (max(good,key=lambda t:(t["overall"]["r1_7"],-t["overall"]["harm"],-t["overall"]["active"]))["policy"] if good else FALLBACK),table

def confirm(rows,p):
    if not rows or any(r["phase"]!="conf" for r in rows):raise ValueError("confirmation only")
    v=modes(rows,p)
    return (p if all(eligible(x) for x in v.values()) else FALLBACK),v

def benchmark(path):
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as d:
        p,q=keys(d)
        cal=collect(CAL,"cal",p,q);candidate,table=calibrate(cal)
        conf=collect(CONF,"conf",p,q);policy,confirmation=confirm(conf,candidate)
        held=collect(HELD,"held",p,q);v=modes(held,policy);overall=summarize(held,policy)
        result={"schema":"janus.swarm.r1.7.result","calibration_seeds":list(CAL),"confirmation_seeds":list(CONF),
            "held_seeds":list(HELD),"candidate":candidate,"policy":policy,"calibration":table,
            "confirmation":confirmation,"modes":v,"overall":overall,
            "shadow_candidate":modes(held,candidate),
            "routing_objective":all(eligible(x) for x in v.values()),
            "core_objective":overall["core_unchanged"]==overall["nodes"] and overall["protected_correct"]==overall["isolated"] and overall["protected_active"]==0,
            "wall_seconds":round(time.monotonic()-start,3),
            "scope":"synthetic single runner; no native model or live quota",
            "budget":"equal held labeled data; one inference cortex per unprotected query, router validation costs additional; no matched CPU"}
        return write_evidence(path,cal+conf+held,result)

class Snap(unittest.TestCase):
    def setUp(self):
        self.s=Stats([12,12],[[2]*DIM,[10]*DIM])
        self.b,self.lib=library(self.s,{i:self.s for i in (1,2,3)})
    def test_disjoint(self):
        self.assertEqual(len(set(CAL+CONF+HELD)),72)
        self.assertFalse(set(CAL+CONF+HELD)&set(range(228)))
    def test_library_size(self):self.assertEqual(len(self.lib),7)
    def test_lineage(self):
        for k,(m,r) in self.lib.items():
            self.assertEqual(k,digest(encode(r)))
            self.assertEqual(r["core"],self.b.fingerprint())
            self.assertEqual(r["model"],m.fingerprint())
    def test_protected(self):
        self.assertEqual(execute(self.b,self.lib,next(iter(self.lib)),(1,)*DIM,True),(1,0))
    def test_missing_fallback(self):
        self.assertEqual(execute(self.b,self.lib,"missing",(0,)*DIM),(0,0))
    def test_one_active(self):
        self.assertEqual(execute(self.b,self.lib,next(iter(self.lib)),(1,)*DIM)[1],1)
    def test_core_unchanged(self):
        h=self.b.fingerprint();self.s.learn((0,)*DIM,0)
        self.assertEqual(h,self.b.fingerprint())
    def test_selection(self):
        self.assertEqual(select([(3,2,1,"a",5),(2,0,1,"b",2)],(2,1)),"b")
        self.assertIsNone(select([(3,2,1,"a",5)],FALLBACK))
    def test_phase_boundary(self):
        with self.assertRaises(ValueError):calibrate([{"phase":"held"}])
        with self.assertRaises(ValueError):confirm([{"phase":"held"}],(1,1))
    def test_no_activation_not_success(self):
        self.assertFalse(eligible({"active":0,"r1_7":10,"isolated":10,"harm":0,"nodes":96}))
    def test_matched_control(self):
        with tempfile.TemporaryDirectory() as d:
            p,q=keys(d);rows=collect([228],"cal",p,q)
            v=summarize(rows,(1,1))
            self.assertEqual(v["r1_7"],v["central"])
            self.assertEqual(v["library_entries"],84)

if __name__=="__main__":
    import os
    run=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Snap))
    if not run.wasSuccessful():raise SystemExit(1)
    result=benchmark(os.environ.get("SWARM_EVIDENCE_R17","swarm-r1-7-evidence"))
    print("SWARM_R1_7_RESULT="+json.dumps({k:v for k,v in result.items() if k!="calibration"},sort_keys=True),flush=True)
