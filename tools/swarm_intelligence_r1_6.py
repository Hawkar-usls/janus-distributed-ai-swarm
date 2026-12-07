"""R1.6 compartmentalized statistical reference. No native or external authority."""
import json, math, tempfile, time, unittest
from dataclasses import dataclass
from collections import Counter
from swarm_intelligence_r1 import encode,digest,Rowan
from swarm_intelligence_r1_2 import Stats,dataset,correct,NODES,DIM,TRAIN,VALID,TEST,MODES
from swarm_intelligence_r1_3 import keys,packet,receive,FeatureModel,gate,BUDGET
from swarm_intelligence_r1_4 import Adaptive
from swarm_intelligence_r1_5 import paired,admissible,write_evidence

CAL=tuple(range(156,180))
CONF=tuple(range(180,204))
HELD=tuple(range(204,228))
THRESHOLDS=(.25,.5,1.,2.)
FALLBACK=99.

def logodds(prior,probs,x):
    # Reproduce Stats.predict's exact operation order and tie behavior.
    scores=[]
    for y in (0,1):
        score=math.log((prior[y]+1)/(sum(prior)+2))
        for j,v in enumerate(x):
            p=probs[y][j]
            score+=math.log(p if v else 1-p)
        scores.append(score)
    return scores[1]-scores[0]

@dataclass(frozen=True)
class Cortex:
    prior:tuple
    probs:tuple
    def odds(self,x):return logodds(self.prior,self.probs,x)
    def predict(self,x):return int(self.odds(x)>0)
    def fingerprint(self):return digest(encode([self.prior,self.probs]))

def core(s):
    return Cortex(tuple(s.counts),tuple(tuple((v+1)/(s.counts[y]+2) for v in s.ones[y]) for y in (0,1)))

def specialist(s,peers):
    m=FeatureModel(s,peers)
    return Cortex(tuple(m.prior),tuple(tuple(p) for p in m.probs))

def route(base,extra,x,threshold,protected=False):
    b=base.odds(x)
    if protected or abs(b)>=threshold:return int(b>0),False
    e=extra.odds(x)
    # Only override an uncertain local prediction if specialist is more confident.
    return (int(e>0),True) if abs(e)>abs(b) else (int(b>0),True)

def evaluate(base,extra,rows,threshold,protected=False):
    score=active=wins=losses=0
    for x,y in rows:
        p,a=route(base,extra,x,threshold,protected)
        b=base.predict(x)==y
        score+=int(p==y);active+=int(a)
        wins+=int(p==y and not b);losses+=int(p!=y and b)
    return {"correct":score,"active":active,"wins":wins,"losses":losses}

def collect(seeds,phase,priv,pub):
    rows=[]
    for mode in MODES:
        for seed in seeds:
            locals=[]
            for i in range(NODES):
                s=Stats()
                for x,y in dataset(seed,mode,i,"train",TRAIN):s.learn(x,y)
                locals.append(s)
            epoch=f"r1.6:{phase}:{mode}:{seed}"
            packets=[packet(s,i,epoch,priv) for i,s in enumerate(locals)]
            for i,s in enumerate(locals):
                val=dataset(seed,mode,i,"validation",VALID)
                ev=dataset(seed,mode,i,"test" if phase=="held" else phase,TEST)
                q=Rowan(BUDGET)
                peers,rejected=receive([p for j,p in enumerate(packets) if j!=i],epoch,pub,q,i)
                assert len(peers)==NODES-1
                b=core(s);before=b.fingerprint();e=specialist(s,peers)
                central=specialist(s,{j:p for j,p in enumerate(locals) if j!=i})
                assert e==central
                full=s
                for p in peers.values():full=full.merge(p)
                prev,_,_=gate(s,full,FeatureModel(s,peers),val)
                r14=Adaptive(s,peers,.5)
                r15=Adaptive(s,peers,1.)
                w,l=paired(s,r15,val)
                isolated=correct(s,ev)
                protected=evaluate(b,e,ev,2.,True)
                assert protected["correct"]==isolated and protected["active"]==0
                assert all(route(b,e,x,2.,True)==(s.predict(x),False) for x,_ in ev)
                cand=[]
                for t in THRESHOLDS:
                    v=evaluate(b,e,val,t);z=evaluate(b,e,ev,t)
                    c=evaluate(b,central,ev,t)
                    assert z==c
                    cand.append({"threshold":t,"val":v,"eval":z,"central":c})
                assert before==b.fingerprint()==core(s).fingerprint()
                rows.append({"phase":phase,"mode":mode,"seed":seed,"node":i,
                    "isolated":isolated,"r1_3":correct(prev,ev),
                    "r1_4":correct(r14,ev) if correct(r14,val)-correct(s,val)>=1 else isolated,
                    "r1_5":correct(r15,ev) if admissible({"wins":w,"losses":l},(1.,2,1)) else isolated,
                    "specialist_only":correct(e,ev),"core_hash":before,"specialist_hash":e.fingerprint(),
                    "core_unchanged":True,"protected":protected,"candidates":cand,
                    "packet_ids":[p[0] for p in packets],"bytes":BUDGET-q.remaining,
                    "verified":len(peers),"rejected":rejected,
                    "core_snapshot":{"prior":b.prior,"probs":b.probs},
                    "specialist_snapshot":{"prior":e.prior,"probs":e.probs}})
    return rows

def summarize(rows,t):
    out=Counter()
    for r in rows:
        c=next((c for c in r["candidates"] if c["threshold"]==t),None)
        v=c["eval"] if c else {"correct":r["isolated"],"active":0,"wins":0,"losses":0}
        z=v["correct"]
        out.update({"isolated":r["isolated"],"r1_3":r["r1_3"],"r1_4":r["r1_4"],"r1_5":r["r1_5"],
            "r1_6":z,"central":c["central"]["correct"] if c else z,
            "specialist_only":r["specialist_only"],"harm_r1_3":int(r["r1_3"]<r["isolated"]),
            "harm_r1_5":int(r["r1_5"]<r["isolated"]),"harm_r1_6":int(z<r["isolated"]),
            "wins":v["wins"],"losses":v["losses"],"active":v["active"],"test_n":TEST,"nodes":1,
            "core_unchanged":int(r["core_unchanged"]),"protected_correct":r["protected"]["correct"],
            "protected_active":r["protected"]["active"],"bytes":r["bytes"],"verified":r["verified"]})
    return dict(out)

def modes(rows,t):return {m:summarize([r for r in rows if r["mode"]==m],t) for m in MODES}

def eligible(v):
    return v["active"]>0 and v["r1_6"]>=v["isolated"] and v["harm_r1_6"]<=v["harm_r1_3"]

def calibrate(rows):
    if not rows or any(r["phase"]!="cal" for r in rows):raise ValueError("calibration only")
    table=[{"threshold":t,"overall":summarize(rows,t),"modes":modes(rows,t)} for t in THRESHOLDS]
    good=[r for r in table if all(eligible(v) for v in r["modes"].values())]
    return (max(good,key=lambda r:(r["overall"]["r1_6"],-r["overall"]["harm_r1_6"],-r["threshold"]))["threshold"] if good else FALLBACK),table

def confirm(rows,t):
    if not rows or any(r["phase"]!="conf" for r in rows):raise ValueError("confirmation only")
    v=modes(rows,t)
    return (t if all(eligible(x) for x in v.values()) else FALLBACK),v

def benchmark(path):
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as d:
        p,q=keys(d)
        cal=collect(CAL,"cal",p,q);candidate,table=calibrate(cal)
        conf=collect(CONF,"conf",p,q);policy,confirmation=confirm(conf,candidate)
        held=collect(HELD,"held",p,q);v=modes(held,policy);overall=summarize(held,policy)
        result={"schema":"janus.swarm.r1.6.result","calibration_seeds":list(CAL),
            "confirmation_seeds":list(CONF),"held_seeds":list(HELD),"candidate":candidate,"policy":policy,
            "calibration":table,"confirmation":confirmation,"modes":v,"overall":overall,
            "risk_objective":all(eligible(x) for x in v.values()),
            "core_objective":overall["core_unchanged"]==overall["nodes"] and overall["protected_correct"]==overall["isolated"] and overall["protected_active"]==0,
            "wall_seconds":round(time.monotonic()-start,3),
            "scope":"synthetic single-runner; no native weights or KEY/ROWAN",
            "budget":"equal held labeled data; conditional specialist evaluations counted, total compute not matched"}
        return write_evidence(path,cal+conf+held,result)

class Snap(unittest.TestCase):
    def setUp(self):
        self.s=Stats([12,12],[[2]*DIM,[10]*DIM]);self.b=core(self.s)
        self.e=core(Stats([12,12],[[10]*DIM,[2]*DIM]))
    def test_disjoint(self):
        self.assertEqual(len(set(CAL+CONF+HELD)),72)
        self.assertFalse(set(CAL+CONF+HELD)&set(range(156)))
    def test_immutable(self):
        with self.assertRaises(AttributeError):self.b.prior=(0,0)
        with self.assertRaises(TypeError):self.b.probs[0][0]=0
    def test_snapshot_independent(self):
        h=self.b.fingerprint();self.s.learn((0,)*DIM,0)
        self.assertEqual(h,self.b.fingerprint())
    def test_core_equivalence(self):
        from itertools import product
        for x in product((0,1),repeat=DIM):
            self.assertEqual(self.b.predict(x),self.s.predict(x))
    def test_protected_no_activation(self):
        for x in [(0,)*DIM,(1,)*DIM,tuple(i%2 for i in range(DIM))]:
            self.assertEqual(route(self.b,self.e,x,99,True),(self.b.predict(x),False))
    def test_confident_skip(self):
        self.assertEqual(route(self.b,self.e,(1,)*DIM,.25),(1,False))
    def test_uncertain_activation(self):
        self.assertTrue(route(self.b,self.e,tuple(i%2 for i in range(DIM)),2)[1])
    def test_phase_boundary(self):
        with self.assertRaises(ValueError):calibrate([{"phase":"held"}])
        with self.assertRaises(ValueError):confirm([{"phase":"held"}],1)
    def test_no_transfer_not_success(self):
        self.assertFalse(eligible({"active":0,"r1_6":10,"isolated":10,"harm_r1_6":0,"harm_r1_3":0}))
    def test_central_and_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            p,q=keys(d);rows=collect([156],"cal",p,q)
            v=summarize(rows,FALLBACK)
            self.assertEqual(v["r1_6"],v["isolated"])
            self.assertEqual(v["core_unchanged"],12)
            self.assertEqual(v["protected_active"],0)
            v=summarize(rows,1.)
            self.assertEqual(v["r1_6"],v["central"])

if __name__=="__main__":
    import os
    run=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Snap))
    if not run.wasSuccessful():raise SystemExit(1)
    result=benchmark(os.environ.get("SWARM_EVIDENCE_R16","swarm-r1-6-evidence"))
    print("SWARM_R1_6_RESULT="+json.dumps({k:v for k,v in result.items() if k!="calibration"},sort_keys=True),flush=True)
