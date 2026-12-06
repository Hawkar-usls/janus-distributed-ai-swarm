"""R1.8 bounded data-driven specialist genesis, matched fixed-library control.
Known synthetic domain tags are supplied to policy selection; not inferred.
No native RUBICON, provider calls or production authority.
"""
import tempfile,time,unittest
from collections import Counter
from swarm_intelligence_r1 import encode,digest,Rowan
from swarm_intelligence_r1_2 import Stats,dataset,correct,NODES,DIM,TRAIN,VALID,TEST,MODES
from swarm_intelligence_r1_3 import keys,packet,receive,contrast,BUDGET
from swarm_intelligence_r1_4 import Adaptive
from swarm_intelligence_r1_6 import core,Cortex
from swarm_intelligence_r1_7 import library,fit_router,select,evaluate,POLICIES,FALLBACK
from swarm_intelligence_r1_5 import write_evidence

CAL=tuple(range(300,324))
CONF=tuple(range(324,348))
HELD=tuple(range(348,372))
CAP=7

def similarity(local,peer):
    return sum(contrast(local,j)*contrast(peer,j) for j in range(DIM))

def genesis(local,peers):
    base=core(local)
    ordered=sorted(peers,key=lambda i:(-similarity(local,peers[i]),i))
    recipes=[(tuple(ordered),a) for a in (.25,.5,1.)]
    if ordered:
        recipes += [((ordered[0],),a) for a in (.5,1.)]
    if len(ordered)>=2:
        recipes += [(tuple(ordered[:2]),a) for a in (.5,1.)]
    lib={};attempts=[];seen=set()
    for ids,alpha in recipes[:CAP]:
        a=Adaptive(local,{i:peers[i] for i in ids},alpha)
        m=Cortex(tuple(a.prior),tuple(tuple(p) for p in a.probs))
        r={"core":base.fingerprint(),"peers":[digest(peers[i].packet(i)) for i in ids],
           "model":m.fingerprint(),"sources":ids,"alpha":alpha,"transition":"SPECIALIZED_FROM"}
        key=digest(encode(r))
        duplicate=m.fingerprint() in seen or m==base
        attempts.append({"id":key,**r,"outcome":"DUPLICATE" if duplicate else "CANDIDATE",
                         "snapshot":{"prior":m.prior,"probs":m.probs}})
        if not duplicate:
            seen.add(m.fingerprint());lib[key]=(m,r)
    return base,lib,attempts

def arm(base,lib,val,ev):
    rank=fit_router(base,lib,val)
    # Cache each selected inference result; all six policies share this cache.
    selected={p:select(rank,p) for p in POLICIES}
    cache={k:evaluate(base,lib,k,ev) for k in set(selected.values())}
    return {"rank":rank,"candidates":[{"policy":p,"chosen":k,"eval":cache[k]} for p,k in selected.items()],
            "candidate_count":len(lib),"validation_model_calls":len(lib)*len(val),
            "unique_eval_models":len(cache)}

def collect(seeds,phase,priv,pub):
    rows=[]
    for mode in MODES:
        for seed in seeds:
            locals=[]
            for i in range(NODES):
                s=Stats()
                for x,y in dataset(seed,mode,i,"train",TRAIN):s.learn(x,y)
                locals.append(s)
            epoch=f"r1.8:{phase}:{mode}:{seed}"
            packets=[packet(s,i,epoch,priv) for i,s in enumerate(locals)]
            for i,s in enumerate(locals):
                val=dataset(seed,mode,i,"validation",VALID)
                ev=dataset(seed,mode,i,"test" if phase=="held" else phase,TEST)
                q=Rowan(BUDGET)
                peers,rejected=receive([p for j,p in enumerate(packets) if i!=j],epoch,pub,q,i)
                assert len(peers)==NODES-1
                b,gen,attempts=genesis(s,peers)
                central,cgen,ca=genesis(s,{j:p for j,p in enumerate(locals) if j!=i})
                assert (b,gen,attempts)==(central,cgen,ca)
                fixedbase,fixed=library(s,peers);assert b==fixedbase
                h=b.fingerprint()
                arms={"genesis":arm(b,gen,val,ev),"fixed":arm(b,fixed,val,ev),
                      "central":arm(central,cgen,val,ev)}
                assert arms["genesis"]==arms["central"]
                isolated=correct(s,ev)
                protected=evaluate(b,gen,next(iter(gen),None),ev,True)
                assert protected["correct"]==isolated and protected["active"]==0
                assert b.fingerprint()==h==core(s).fingerprint()
                rows.append({"phase":phase,"mode":mode,"seed":seed,"node":i,"isolated":isolated,
                    "core_hash":h,"core_unchanged":True,"protected":protected,
                    "attempts":attempts,"arms":arms,"verified":len(peers),"bytes":BUDGET-q.remaining,
                    "packet_ids":[p[0] for p in packets],"rejected":rejected})
    return rows

def summarize(rows,policies,kind):
    out=Counter()
    for r in rows:
        p=policies[r["mode"]]
        a=r["arms"][kind]
        c=next((c for c in a["candidates"] if c["policy"]==p),None)
        v=c["eval"] if c else {"correct":r["isolated"],"active":0,"wins":0,"losses":0}
        out.update(isolated=r["isolated"],correct=v["correct"],active=v["active"],
            selected=int(v["active"]>0),harm=int(v["correct"]<r["isolated"]),
            wins=v["wins"],losses=v["losses"],nodes=1,test_n=TEST,
            core_unchanged=int(r["core_unchanged"]),protected_active=r["protected"]["active"],
            protected_correct=r["protected"]["correct"],generated=len(r["attempts"]),
            duplicates=sum(t["outcome"]=="DUPLICATE" for t in r["attempts"]),
            candidates=a["candidate_count"],validation_model_calls=a["validation_model_calls"],
            verified=r["verified"],bytes=r["bytes"])
    return dict(out)

def eligible(v):
    return v["active"]>0 and v["correct"]>v["isolated"] and v["harm"]<=max(1,v["nodes"]//20)

def calibrate(rows,kind):
    if not rows or any(r["phase"]!="cal" for r in rows):raise ValueError("calibration only")
    choices={};table={}
    for m in MODES:
        subset=[r for r in rows if r["mode"]==m]
        table[m]=[{"policy":p,**summarize(subset,{m:p},kind)} for p in POLICIES]
        good=[t for t in table[m] if eligible(t)]
        choices[m]=max(good,key=lambda t:(t["correct"],-t["harm"],-t["active"]))["policy"] if good else FALLBACK
    return choices,table

def confirm(rows,choices,kind):
    if not rows or any(r["phase"]!="conf" for r in rows):raise ValueError("confirmation only")
    evidence={m:summarize([r for r in rows if r["mode"]==m],choices,kind) for m in MODES}
    # No global veto: failed contexts fall back independently.
    return {m:choices[m] if eligible(evidence[m]) else FALLBACK for m in MODES},evidence

def benchmark(path):
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as d:
        p,q=keys(d)
        cal=collect(CAL,"cal",p,q);conf=collect(CONF,"conf",p,q);held=collect(HELD,"held",p,q)
        result={"schema":"janus.swarm.r1.8.result","calibration_seeds":list(CAL),
            "confirmation_seeds":list(CONF),"held_seeds":list(HELD),"arms":{},
            "scope":"synthetic single runner, known domain labels, fixed bounded generator not native RUBICON",
            "budget":"equal held labeled samples, max seven proposals per arm; actual validation model calls counted; CPU not matched"}
        for kind in ("genesis","fixed","central"):
            candidate,table=calibrate(cal,kind)
            policy,confirmation=confirm(conf,candidate,kind)
            v={m:summarize([r for r in held if r["mode"]==m],policy,kind) for m in MODES}
            result["arms"][kind]={"candidate":candidate,"policy":policy,"calibration":table,
                "confirmation":confirmation,"modes":v,"overall":summarize(held,policy,kind),
                "held_context_pass":{m:eligible(v[m]) for m in MODES}}
        g=result["arms"]["genesis"]["overall"];f=result["arms"]["fixed"]["overall"]
        result["core_objective"]=g["core_unchanged"]==g["nodes"] and g["protected_active"]==0 and g["protected_correct"]==g["isolated"]
        result["genesis_objective"]=g["correct"]>f["correct"] and g["active"]>0 and g["harm"]<=f["harm"] and all(
            eligible(v) or (v["active"]==0 and v["correct"]==v["isolated"])
            for v in result["arms"]["genesis"]["modes"].values())
        result["central_equivalent"]=result["arms"]["genesis"]==result["arms"]["central"]
        result["wall_seconds"]=round(time.monotonic()-start,3)
        return write_evidence(path,cal+conf+held,result)

class Snap(unittest.TestCase):
    def setUp(self):
        self.s=Stats([12,12],[[2]*DIM,[10]*DIM])
        self.peers={1:self.s,2:Stats([12,12],[[10]*DIM,[2]*DIM]),3:self.s}
    def test_disjoint(self):
        self.assertEqual(len(set(CAL+CONF+HELD)),72)
        self.assertFalse(set(CAL+CONF+HELD)&set(range(300)))
    def test_cap(self):
        _,lib,a=genesis(self.s,self.peers)
        self.assertLessEqual(len(lib),CAP);self.assertEqual(len(a),CAP)
    def test_lineage(self):
        b,lib,a=genesis(self.s,self.peers)
        for k,(m,r) in lib.items():
            self.assertEqual(k,digest(encode(r)));self.assertEqual(r["core"],b.fingerprint())
            self.assertEqual(r["model"],m.fingerprint())
    def test_dedup(self):
        _,lib,a=genesis(self.s,{1:self.peers[2]})
        self.assertEqual(len(lib),0)
        self.assertTrue(all(t["outcome"]=="DUPLICATE" for t in a))
    def test_order_invariance(self):
        self.assertEqual(genesis(self.s,self.peers),genesis(self.s,dict(reversed(list(self.peers.items())))))
    def test_similarity(self):
        self.assertGreater(similarity(self.s,self.peers[1]),similarity(self.s,self.peers[2]))
    def test_core_unchanged(self):
        before=core(self.s).fingerprint();genesis(self.s,self.peers)
        self.assertEqual(before,core(self.s).fingerprint())
    def test_phase_boundary(self):
        with self.assertRaises(ValueError):calibrate([{"phase":"held"}],"genesis")
        with self.assertRaises(ValueError):confirm([{"phase":"held"}],{},"genesis")
    def test_independent_veto(self):
        rows=[]
        for m in MODES:
            rows.append({"phase":"conf","mode":m,"isolated":100,"core_unchanged":True,
                "protected":{"active":0,"correct":100},"attempts":[],"verified":0,"bytes":0,
                "arms":{"genesis":{"candidate_count":1,"validation_model_calls":32,"candidates":[
                    {"policy":(1,0),"eval":{"correct":101 if m!="opposed" else 99,"active":128,"wins":1,"losses":0}}]}}})
        choices={m:(1,0) for m in MODES}
        p,_=confirm(rows,choices,"genesis")
        self.assertEqual(p["opposed"],FALLBACK);self.assertEqual(p["aligned"],(1,0))
    def test_matched_central(self):
        with tempfile.TemporaryDirectory() as d:
            p,q=keys(d);rows=collect([300],"cal",p,q)
            self.assertTrue(all(r["arms"]["genesis"]==r["arms"]["central"] for r in rows))
    def test_no_activation_not_success(self):
        self.assertFalse(eligible({"active":0,"correct":100,"isolated":100,"harm":0,"nodes":96}))

if __name__=="__main__":
    import os,json
    run=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Snap))
    if not run.wasSuccessful():raise SystemExit(1)
    result=benchmark(os.environ.get("SWARM_EVIDENCE_R18","swarm-r1-8-evidence"))
    slim={**result,"arms":{k:{a:b for a,b in v.items() if a!="calibration"} for k,v in result["arms"].items()}}
    print("SWARM_R1_8_RESULT="+json.dumps(slim,sort_keys=True),flush=True)
