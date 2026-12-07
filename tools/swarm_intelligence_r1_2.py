"""R1.2: equal-example-budget collective learning reference benchmark.
Synthetic binary classification, no network, external model or production admission.
Train/validation/test disjoint RNG streams. Centralized domain-aware comparator.
"""
import hashlib
import json
import math
import random
import unittest
from collections import Counter
from dataclasses import dataclass, field
from swarm_intelligence_r1 import encode, digest, Rowan

NODES=4
DIM=12
TRAIN=24
VALID=32
TEST=128
SEEDS=tuple(range(24))
MODES=("aligned","mixed","opposed")

@dataclass
class Stats:
    counts: list = field(default_factory=lambda:[0,0])
    ones: list = field(default_factory=lambda:[[0]*DIM for _ in range(2)])
    def learn(self,x,y):
        self.counts[y]+=1
        for j,v in enumerate(x):self.ones[y][j]+=v
    def merge(self,other):
        return Stats([a+b for a,b in zip(self.counts,other.counts)],
                     [[a+b for a,b in zip(u,v)] for u,v in zip(self.ones,other.ones)])
    def predict(self,x):
        scores=[]
        for y in (0,1):
            n=self.counts[y]
            score=math.log((n+1)/(sum(self.counts)+2))
            for j,v in enumerate(x):
                p=(self.ones[y][j]+1)/(n+2)
                score+=math.log(p if v else 1-p)
            scores.append(score)
        return int(scores[1]>scores[0])
    def packet(self,origin):
        return encode({"origin":origin,"counts":self.counts,"ones":self.ones})

def dataset(seed,mode,node,split,n):
    rng=random.Random(int.from_bytes(hashlib.sha256(encode([seed,mode,node,split])).digest()[:8],"big"))
    # 3/4 of signal features shared in mixed, reversed for odd nodes in opposed.
    polarity=[1]*DIM
    if mode=="mixed" and node%2:
        polarity[6:]=[-1]*6
    if mode=="opposed" and node%2:
        polarity=[-1]*DIM
    rows=[]
    for _ in range(n):
        y=rng.randrange(2)
        x=tuple(int(rng.random()<(.70 if (2*y-1)*p>0 else .30)) for p in polarity)
        rows.append((x,y))
    return rows

def correct(model,rows):
    return sum(model.predict(x)==y for x,y in rows)

def transfer(local,packets,quota):
    """Merge exactly once per known origin; reject malformed or wrong digest packets.
    Authenticity is assumed by this isolated transport; R1.1 signature binding pending.
    """
    seen=set()
    combined=Stats()
    accepted=0
    for key,raw in packets:
        if not isinstance(raw,bytes) or not quota.reserve(len(raw)) or digest(raw)!=key:
            continue
        try:
            obj=json.loads(raw)
            origin,counts,ones=obj["origin"],obj["counts"],obj["ones"]
            if (set(obj)!={"origin","counts","ones"} or type(origin) is not int or not 0<=origin<NODES
                or origin in seen or not isinstance(counts,list) or len(counts)!=2
                or any(type(c) is not int or c<0 or c>TRAIN for c in counts)
                or sum(counts)!=TRAIN or not isinstance(ones,list) or len(ones)!=2
                or any(not isinstance(row,list) or len(row)!=DIM or
                       any(type(v) is not int or not 0<=v<=counts[y] for v in row)
                       for y,row in enumerate(ones)) or encode(obj)!=raw):
                continue
        except (ValueError,TypeError,KeyError,UnicodeError):
            continue
        seen.add(origin)
        combined=combined.merge(Stats(counts,ones))
        accepted+=1
    return combined if accepted==NODES else local,accepted

def choose(local,shared,validation):
    # fixed a priori gate: at least two additional correct validation predictions.
    # validation is never used for final reporting or fitted statistics.
    gain=correct(shared,validation)-correct(local,validation)
    return (shared if gain>=2 else local),gain

def trial(seed,mode):
    local=[]
    global_model=Stats()
    for node in range(NODES):
        s=Stats()
        for x,y in dataset(seed,mode,node,"train",TRAIN):
            s.learn(x,y)
            global_model.learn(x,y)  # separate centralized arm, same total examples
        local.append(s)
    packets=[(digest(raw),raw) for i,s in enumerate(local) for raw in [s.packet(i)]]
    result=Counter()
    for i,s in enumerate(local):
        val=dataset(seed,mode,i,"validation",VALID)
        test=dataset(seed,mode,i,"test",TEST)
        quota=Rowan(100000)
        shared,n=transfer(s,packets,quota)
        assert n==NODES
        gated,predicted_gain=choose(s,shared,val)
        # Strong single-process comparator: domain-aware local statistics plus global
        # pooled statistics, identical fixed gate, same examples as swarm.
        central_gated,_=choose(s,global_model,val)
        result.update({"isolated":correct(s,test),"central_pooled":correct(global_model,test),
                       "swarm_ungated":correct(shared,test),"swarm_gated":correct(gated,test),
                       "central_domain_aware":correct(central_gated,test),"test_n":len(test),
                       "accepted":int(gated is shared),"nodes":1,
                       "transfer_bytes":100000-quota.remaining})
        result["harm_nodes"]+=int(correct(gated,test)<correct(s,test))
        result["predicted_gain_sum"]+=predicted_gain
    result["train_per_arm"]=NODES*TRAIN
    result["validation_per_gate_arm"]=NODES*VALID
    return result

def benchmark():
    out={}
    for mode in MODES:
        total=Counter()
        for seed in SEEDS:total.update(trial(seed,mode))
        out[mode]=dict(total)
    return {"schema":"janus.swarm.r1.2.result","seeds":list(SEEDS),"modes":out,
            "budget":"equal distinct labeled training and validation examples per arm; CPU and transport cost not equalized",
            "scope":"synthetic naive Bayes sufficient statistics; not native JANUS weights"}

class Snap(unittest.TestCase):
    def test_merge_equivalence(self):
        r=trial(3,"mixed")
        self.assertEqual(r["central_pooled"],r["swarm_ungated"])
        self.assertEqual(r["central_domain_aware"],r["swarm_gated"])
    def test_budget(self):
        r=trial(0,"aligned")
        self.assertEqual(r["train_per_arm"],96)
        self.assertEqual(r["validation_per_gate_arm"],128)
        self.assertEqual(r["test_n"],512)
    def test_dedup_and_exhaustion(self):
        local=Stats()
        for x,y in dataset(0,"aligned",0,"train",TRAIN):local.learn(x,y)
        raw=local.packet(0)
        packets=[(digest(raw),raw)]*4
        model,n=transfer(local,packets,Rowan(100000))
        self.assertIs(model,local)
        self.assertEqual(n,1)
        self.assertEqual(transfer(local,packets,Rowan(0))[1],0)
    def test_corrupt_and_invalid(self):
        local=Stats()
        raw=encode({"origin":0,"counts":[12,12],"ones":[[99]*DIM,[0]*DIM]})
        self.assertEqual(transfer(local,[(digest(raw),raw),("0"*64,raw)],Rowan(100000))[1],0)
    def test_gate_protects_local_on_validation(self):
        s=Stats([24,0],[[0]*DIM,[0]*DIM])
        bad=Stats([0,24],[[0]*DIM,[0]*DIM])
        self.assertIs(choose(s,bad,[((0,)*DIM,0)]*VALID)[0],s)
    def test_splits(self):
        self.assertNotEqual(dataset(0,"aligned",0,"train",TRAIN),dataset(0,"aligned",0,"test",TRAIN))
    def test_negative_experience_retained(self):
        a=Stats();a.learn((0,)*DIM,0)
        b=Stats();b.learn((1,)*DIM,1)
        self.assertEqual(a.merge(b).counts,[1,1])
        self.assertEqual(a.counts,[1,0])

if __name__=="__main__":
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Snap)
    run=unittest.TextTestRunner(verbosity=2).run(suite)
    if not run.wasSuccessful():raise SystemExit(1)
    print("SWARM_R1_2_RESULT="+json.dumps(benchmark(),sort_keys=True),flush=True)
