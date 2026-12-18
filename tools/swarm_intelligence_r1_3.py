"""R1.3 selective feature transfer; synthetic reference, not native JANUS.
Fresh seed range. Matched central selective baseline; no paid calls or network.
"""
import json
import math
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from swarm_intelligence_r1 import encode,digest,Rowan
from swarm_intelligence_r1_1 import openssl,sign,verify
from swarm_intelligence_r1_2 import Stats,dataset,correct,choose,NODES,DIM,TRAIN,VALID,TEST,MODES

SEEDS=tuple(range(24,48))
BUDGET=4096
MIN_LOCAL=.05
MIN_PEER=.10

def keys(directory):
    private,public={},{}
    for i in range(NODES):
        p,q=Path(directory)/f"{i}.pem",Path(directory)/f"{i}.pub"
        openssl("genpkey","-algorithm","ED25519","-out",p)
        openssl("pkey","-in",p,"-pubout","-out",q)
        private[i],public[i]=p,q
    return private,public

def packet(s,i,epoch,private):
    raw=encode({"schema":"janus.swarm.skill.r1.3","epoch":epoch,"origin":i,
                "counts":s.counts,"ones":s.ones})
    return digest(raw),raw,sign(private[i],raw)

def receive(packets,epoch,public,quota,own):
    accepted={}
    rejected=0
    for key,raw,sig in packets:
        if not isinstance(raw,bytes) or not isinstance(sig,bytes) or not quota.reserve(len(raw)+len(sig)):
            rejected+=1;continue
        try:
            obj=json.loads(raw)
            i,c,o=obj["origin"],obj["counts"],obj["ones"]
            if (digest(raw)!=key or encode(obj)!=raw or
                set(obj)!={"schema","epoch","origin","counts","ones"} or
                obj["schema"]!="janus.swarm.skill.r1.3" or obj["epoch"]!=epoch or
                type(i) is not int or i==own or i not in public or i in accepted or
                not isinstance(c,list) or len(c)!=2 or
                any(type(v) is not int or not 0<=v<=TRAIN for v in c) or sum(c)!=TRAIN or
                not isinstance(o,list) or len(o)!=2 or
                any(not isinstance(row,list) or len(row)!=DIM or
                    any(type(v) is not int or not 0<=v<=c[y] for v in row)
                    for y,row in enumerate(o)) or not verify(public[i],raw,sig)):
                raise ValueError("invalid")
            accepted[i]=Stats(c,o)
        except (ValueError,TypeError,KeyError,UnicodeError):
            rejected+=1
    return accepted,rejected

def contrast(s,j):
    return (s.ones[1][j]+1)/(s.counts[1]+2)-(s.ones[0][j]+1)/(s.counts[0]+2)

class FeatureModel:
    def __init__(self,local,peers):
        self.prior=tuple(local.counts)
        self.probs=[[],[]]
        self.mask=[]
        for j in range(DIM):
            d=contrast(local,j)
            selected=[i for i,p in sorted(peers.items())
                      if abs(d)>=MIN_LOCAL and abs(contrast(p,j))>=MIN_PEER and d*contrast(p,j)>0]
            self.mask.append(tuple(selected))
            for y in (0,1):
                c=local.counts[y]+sum(peers[i].counts[y] for i in selected)
                v=local.ones[y][j]+sum(peers[i].ones[y][j] for i in selected)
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

def gate(local,full,selective,val):
    # fixed threshold and deterministic tie-breaking: prefer local, then selective.
    base=correct(local,val)
    s=correct(selective,val);f=correct(full,val)
    if max(s,f)<base+2:return local,"local",0
    if s>=f:return selective,"selective",s-base
    return full,"full",f-base

def trial(seed,mode,private,public):
    locals=[]
    central=Stats()
    for i in range(NODES):
        s=Stats()
        for x,y in dataset(seed,mode,i,"train",TRAIN):
            s.learn(x,y);central.learn(x,y)
        locals.append(s)
    epoch=f"{mode}:{seed}"
    packets=[packet(s,i,epoch,private) for i,s in enumerate(locals)]
    out=Counter()
    for i,local in enumerate(locals):
        val=dataset(seed,mode,i,"validation",VALID)
        test=dataset(seed,mode,i,"test",TEST)
        quota=Rowan(BUDGET)
        peers,rejected=receive([p for j,p in enumerate(packets) if j!=i],epoch,public,quota,i)
        if len(peers)!=NODES-1:raise RuntimeError("reference delivery incomplete")
        merged=local
        for p in peers.values():merged=merged.merge(p)
        old,_=choose(local,merged,val)
        selected=FeatureModel(local,peers)
        new,decision,gain=gate(local,merged,selected,val)
        central_selective=FeatureModel(local,{j:s for j,s in enumerate(locals) if j!=i})
        control,_,_=gate(local,central,central_selective,val)
        a,b,c,d,e=map(lambda m:correct(m,test),(local,old,selected,new,control))
        out.update({"isolated":a,"r1_2":b,"selective_only":c,"r1_3":d,"central_selective":e,
                    "test_n":len(test),"nodes":1,"harm_r1_2":int(b<a),"harm_r1_3":int(d<a),
                    "worse_than_r1_2":int(d<b),"selected_feature_edges":sum(map(len,selected.mask)),
                    "possible_feature_edges":DIM*(NODES-1),"transfer_bytes":BUDGET-quota.remaining,
                    "verified_packets":len(peers),"rejected_packets":rejected,
                    "gate_"+decision:1,"validation_gain":gain})
    out["train_per_arm"]=NODES*TRAIN
    out["validation_per_arm"]=NODES*VALID
    return out

def benchmark():
    out={}
    with tempfile.TemporaryDirectory() as d:
        private,public=keys(d)
        for mode in MODES:
            result=Counter()
            for seed in SEEDS:result.update(trial(seed,mode,private,public))
            out[mode]=dict(result)
    return {"schema":"janus.swarm.r1.3.result","seeds":list(SEEDS),"modes":out,
            "budget":"equal labeled samples; signed payload bytes and selection counts measured; CPU not matched",
            "scope":"synthetic Bernoulli feature transfer, single runner, no native model weights"}

class Snap(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.private,self.public=keys(self.tmp.name)
        self.a=Stats([12,12],[[2]*DIM,[10]*DIM])
        self.b=Stats([12,12],[[10]*DIM,[2]*DIM])
    def test_opposite_features_not_shared(self):
        self.assertEqual(FeatureModel(self.a,{1:self.b}).mask,[()]*DIM)
    def test_aligned_features_shared(self):
        self.assertEqual(FeatureModel(self.a,{1:self.a}).mask,[(1,)]*DIM)
    def test_local_preserved(self):
        old=encode(self.a.ones)
        FeatureModel(self.a,{1:self.b,2:self.a})
        self.assertEqual(encode(self.a.ones),old)
    def test_signed_replay_wrong_epoch_and_quota(self):
        p=packet(self.a,1,"x",self.private)
        got,rejected=receive([p,p],"x",self.public,Rowan(BUDGET),0)
        self.assertEqual((len(got),rejected),(1,1))
        self.assertEqual(receive([p],"y",self.public,Rowan(BUDGET),0)[0],{})
        self.assertEqual(receive([p],"x",self.public,Rowan(0),0)[0],{})
    def test_forged_origin(self):
        k,r,s=packet(self.a,1,"x",self.private)
        self.assertEqual(receive([(k,r,sign(self.private[2],r))],"x",self.public,Rowan(BUDGET),0)[0],{})
        self.assertEqual(receive([(k,r+b" ",s)],"x",self.public,Rowan(BUDGET),0)[0],{})
    def test_gate_rejects_bad_candidates(self):
        val=[((0,)*DIM,0)]*VALID
        self.assertIs(gate(self.a,self.b,self.b,val)[0],self.a)
    def test_matched_central(self):
        for mode in MODES:
            r=trial(24,mode,self.private,self.public)
            self.assertEqual(r["r1_3"],r["central_selective"])
            self.assertEqual(r["train_per_arm"],96)
            self.assertEqual(r["test_n"],512)
            self.assertEqual(r["verified_packets"],12)
    def test_no_features_equivalence(self):
        model=FeatureModel(self.a,{1:self.b})
        for x in [(0,)*DIM,(1,)*DIM,tuple(i%2 for i in range(DIM))]:
            self.assertEqual(model.predict(x),self.a.predict(x))

if __name__=="__main__":
    run=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Snap))
    if not run.wasSuccessful():raise SystemExit(1)
    print("SWARM_R1_3_RESULT="+json.dumps(benchmark(),sort_keys=True),flush=True)
