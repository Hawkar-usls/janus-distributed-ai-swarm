"""R1.4 adaptive shrinkage; separate calibration and held-out seeds.
No native model, external providers, or real shared quota.
"""
import json
import math
import sqlite3
import tempfile
import time
import unittest
from collections import Counter
from pathlib import Path
from swarm_intelligence_r1 import encode,digest,Rowan
from swarm_intelligence_r1_2 import Stats,dataset,correct,NODES,DIM,TRAIN,VALID,TEST,MODES
from swarm_intelligence_r1_3 import keys,packet,receive,contrast,FeatureModel,gate,BUDGET

CAL=tuple(range(48,60))
HELD=tuple(range(60,84))
ALPHAS=(.25,.5,1.)
MARGINS=(0,1,2,3)
POLICIES=tuple((a,m) for a in ALPHAS for m in MARGINS)

class Adaptive:
    def __init__(self,local,peers,alpha):
        self.prior=tuple(local.counts)
        self.probs=[[],[]]
        self.weights=[]
        for j in range(DIM):
            d=contrast(local,j)
            # Smooth compatibility weighting; opposing evidence is archived, not applied.
            w={i:alpha*min(1.,abs(d)/.25)*min(1.,abs(contrast(p,j))/.25)
               for i,p in sorted(peers.items()) if d*contrast(p,j)>0}
            self.weights.append(w)
            for y in (0,1):
                c=local.counts[y]+sum(w[i]*peers[i].counts[y] for i in w)
                v=local.ones[y][j]+sum(w[i]*peers[i].ones[y][j] for i in w)
                self.probs[y].append((v+1)/(c+2))
    def predict(self,x):
        scores=[]
        for y in (0,1):
            score=math.log((self.prior[y]+1)/(sum(self.prior)+2))
            for j,v in enumerate(x):
                p=self.probs[y][j]
                score+=math.log(p if v else 1-p)
            scores.append(score)
        return int(scores[1]>scores[0])

class Archive:
    def __init__(self,path):
        self.db=sqlite3.connect(path)
        self.db.execute("CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, body BLOB NOT NULL)")
        self.db.commit()
    def put(self,record):
        raw=encode(record);key=digest(raw)
        with self.db:self.db.execute("INSERT OR IGNORE INTO records VALUES (?,?)",(key,raw))
        return key
    def count(self):
        return self.db.execute("SELECT count(*) FROM records").fetchone()[0]
    def root(self):
        return digest(encode([r[0] for r in self.db.execute("SELECT id FROM records ORDER BY id")]))
    def close(self):self.db.close()

def apply_policy(local_score,candidate_score,margin):
    return candidate_score-local_score>=margin

def observations(seeds,phase,private,public,archive):
    rows=[]
    for mode in MODES:
        for seed in seeds:
            local=[]
            for i in range(NODES):
                s=Stats()
                for x,y in dataset(seed,mode,i,"train",TRAIN):s.learn(x,y)
                local.append(s)
            epoch=f"r1.4:{phase}:{mode}:{seed}"
            packets=[packet(s,i,epoch,private) for i,s in enumerate(local)]
            for i,s in enumerate(local):
                val=dataset(seed,mode,i,"validation",VALID)
                evaluation=dataset(seed,mode,i,"calibration" if phase=="cal" else "test",TEST)
                quota=Rowan(BUDGET)
                peers,rejected=receive([p for j,p in enumerate(packets) if j!=i],epoch,public,quota,i)
                if len(peers)!=NODES-1:raise RuntimeError("incomplete transfer")
                full=s
                for p in peers.values():full=full.merge(p)
                selective=FeatureModel(s,peers)
                previous,_,_=gate(s,full,selective,val)
                base_val=correct(s,val);base_eval=correct(s,evaluation)
                central_peers={j:p for j,p in enumerate(local) if j!=i}
                row={"phase":phase,"mode":mode,"seed":seed,"node":i,"base_val":base_val,
                     "isolated":base_eval,"r1_3":correct(previous,evaluation),
                     "selective_only":correct(selective,evaluation),"candidates":[],
                     "bytes":BUDGET-quota.remaining,"verified":len(peers),"rejected":rejected,
                     "packet_ids":[p[0] for p in packets]}
                for alpha in ALPHAS:
                    candidate=Adaptive(s,peers,alpha)
                    central=Adaptive(s,central_peers,alpha)
                    v=correct(candidate,val);e=correct(candidate,evaluation)
                    cv=correct(central,val);ce=correct(central,evaluation)
                    if (v,e)!=(cv,ce):raise AssertionError("central mismatch")
                    row["candidates"].append({"alpha":alpha,"val":v,"eval":e,"central_val":cv,
                        "central_eval":ce,"source_weights":[sum(w.get(j,0.) for w in candidate.weights)
                            for j in range(NODES)]})
                archive.put(row);rows.append(row)
    return rows

def score(rows,policy):
    alpha,margin=policy
    out=Counter()
    for row in rows:
        c=next(x for x in row["candidates"] if x["alpha"]==alpha)
        use=apply_policy(row["base_val"],c["val"],margin)
        result=c["eval"] if use else row["isolated"]
        control=c["central_eval"] if apply_policy(row["base_val"],c["central_val"],margin) else row["isolated"]
        out.update({"isolated":row["isolated"],"r1_3":row["r1_3"],"selective_only":row["selective_only"],
            "r1_4":result,"central_adaptive":control,"test_n":TEST,"nodes":1,
            "harm_r1_3":int(row["r1_3"]<row["isolated"]),"harm_r1_4":int(result<row["isolated"]),
            "accepted":int(use),"transfer_bytes":row["bytes"],"verified_packets":row["verified"]})
    return dict(out)

def calibrate(rows):
    if not rows or any(r["phase"]!="cal" for r in rows):raise ValueError("calibration only")
    table=[]
    for a,m in POLICIES:
        v=score(rows,(a,m))
        table.append({"alpha":a,"margin":m,**v})
    # Predeclared guard: no higher harm count than R1.3 on calibration, no lower accuracy
    # than isolated. If no candidate qualifies use local-only sentinel margin > VALID.
    good=[v for v in table if v["harm_r1_4"]<=v["harm_r1_3"] and v["r1_4"]>=v["isolated"]]
    if not good:return (ALPHAS[0],VALID+1),table
    winner=max(good,key=lambda v:(v["r1_4"],-v["harm_r1_4"],v["margin"],-v["alpha"]))
    return (winner["alpha"],winner["margin"]),table

def benchmark():
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as d:
        private,public=keys(d)
        path=Path(d)/"archive.sqlite"
        a=Archive(path)
        calibration=observations(CAL,"cal",private,public,a)
        policy,table=calibrate(calibration)
        held=observations(HELD,"held",private,public,a)
        count,root=a.count(),a.root();a.close()
        a=Archive(path)
        assert (count,root)==(a.count(),a.root())
        a.close()
        return {"schema":"janus.swarm.r1.4.result","calibration_seeds":list(CAL),"held_seeds":list(HELD),
            "policy":{"alpha":policy[0],"margin":policy[1]},"calibration":table,
            "modes":{m:score([r for r in held if r["mode"]==m],policy) for m in MODES},
            "archive":{"records":count,"sha256_index":root,"reopen_verified":True,"retained_after_job":False},
            "wall_seconds":round(time.monotonic()-start,3),
            "budget":"equal labeled data within held comparison; extra calibration disclosed; total wall only, no matched CPU",
            "scope":"synthetic statistical model, one runner; source weights are compatibility proxies, not native trust history"}

class Snap(unittest.TestCase):
    def setUp(self):
        self.a=Stats([12,12],[[2]*DIM,[10]*DIM])
        self.b=Stats([12,12],[[10]*DIM,[2]*DIM])
    def test_disjoint_seeds(self):
        self.assertFalse(set(CAL)&set(HELD))
        self.assertFalse(set(CAL+HELD)&set(range(48)))
    def test_zero_alpha(self):
        model=Adaptive(self.a,{1:self.a},0)
        for x in [(0,)*DIM,(1,)*DIM]:self.assertEqual(model.predict(x),self.a.predict(x))
    def test_opposition(self):
        self.assertEqual(Adaptive(self.a,{1:self.b},1).weights,[{}]*DIM)
    def test_bounded_weights(self):
        model=Adaptive(self.a,{1:self.a},.5)
        self.assertTrue(all(0<w[1]<=.5 for w in model.weights))
    def test_local_unchanged(self):
        before=encode(self.a.ones)
        Adaptive(self.a,{1:self.b,2:self.a},1)
        self.assertEqual(encode(self.a.ones),before)
    def test_calibration_refuses_held(self):
        with self.assertRaises(ValueError):calibrate([{"phase":"held"}])
    def test_gate(self):
        self.assertFalse(apply_policy(20,21,2))
        self.assertTrue(apply_policy(20,22,2))
    def test_archive_reopen_dedup(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"a.sqlite";a=Archive(p)
            r={"negative":True};a.put(r);a.put(r)
            root=a.root();a.close();a=Archive(p)
            self.assertEqual((a.count(),a.root()),(1,root));a.close()
    def test_matched_central(self):
        with tempfile.TemporaryDirectory() as d:
            p,q=keys(d);a=Archive(":memory:")
            rows=observations([48],"cal",p,q,a)
            policy,_=calibrate(rows);r=score(rows,policy)
            self.assertEqual(r["central_adaptive"],r["r1_4"])
            self.assertEqual(r["verified_packets"],36);a.close()

if __name__=="__main__":
    run=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Snap))
    if not run.wasSuccessful():raise SystemExit(1)
    print("SWARM_R1_4_RESULT="+json.dumps(benchmark(),sort_keys=True),flush=True)
