"""R1.9 continual learning reference: sequential signed batches, independent context
memories and immutable ancestral snapshots. Synthetic known contexts only."""
import json, tempfile, time, unittest
from collections import Counter
from dataclasses import dataclass
from swarm_intelligence_r1 import encode,digest,Rowan
from swarm_intelligence_r1_2 import Stats,dataset,correct,NODES,DIM,TRAIN,VALID,TEST,MODES
from swarm_intelligence_r1_3 import keys,packet,receive,BUDGET
from swarm_intelligence_r1_6 import core
from swarm_intelligence_r1_7 import library,fit_router
from swarm_intelligence_r1_8 import genesis
from swarm_intelligence_r1_5 import paired,write_evidence

SEEDS=tuple(range(372,396))
SCHEDULE=MODES*2
ARMS=("continual","fixed","latest","central")
MARGIN=2
LOSS_CAP=2

def snapshot(m):
    return {"prior":m.prior,"probs":m.probs}

def propose(local,peers,kind):
    if kind=="fixed":
        b,lib=library(local,peers)
    else:
        b,lib,_=genesis(local,peers)
    # Include the updated purely local model in every equally capped arm.
    r={"core":b.fingerprint(),"model":b.fingerprint(),"sources":(),"transition":"LOCAL_UPDATE"}
    lib[digest(encode(r))]=(b,r)
    return b,lib

def gate(incumbent,lib,val,conf):
    rank=fit_router(incumbent,lib,val)
    chosen=next((r for r in rank if r[0]>=MARGIN and r[1]<=LOSS_CAP),None)
    if chosen is None:return incumbent,None,rank,None
    key=chosen[3];m=lib[key][0]
    w,l=paired(incumbent,m,conf)
    accepted=w-l>=MARGIN and l<=LOSS_CAP
    return (m if accepted else incumbent),(key if accepted else None),rank,{"id":key,"wins":w,"losses":l,"accepted":accepted}

@dataclass(frozen=True)
class Entry:
    model:object
    identity:str

def transition(previous,model,chosen,seed,node,mode,turn,kind,packets):
    body={"seed":seed,"node":node,"mode":mode,"turn":turn,"arm":kind,
          "parent":previous.identity if previous else None,"model":model.fingerprint(),
          "chosen":chosen,"packets":packets,"snapshot":snapshot(model),
          "outcome":"INITIALIZED" if previous is None else ("ASCENDED" if chosen else "INTEGRATED_LESSON")}
    key=digest(encode(body))
    return Entry(model,key),{"id":key,**body}

def learn_batch(seed,mode,node,turn):
    s=Stats()
    for x,y in dataset(seed,mode,node,f"train:{turn}",TRAIN):s.learn(x,y)
    return s

def probe(seed,mode,node):
    return dataset(seed,mode,node,"retention-probe",TEST)

def run_seed(seed,priv,pub):
    cumulative={};central_acc={};active={};ancestral={};records=[]
    for turn,mode in enumerate(SCHEDULE):
        batches=[learn_batch(seed,mode,i,turn) for i in range(NODES)]
        epoch=f"r1.9:{seed}:{turn}:{mode}"
        packets=[packet(s,i,epoch,priv) for i,s in enumerate(batches)]
        for j,s in enumerate(batches):
            k=(mode,j);central_acc[k]=central_acc.get(k,Stats()).merge(s)
        for i,s in enumerate(batches):
            q=Rowan(BUDGET)
            peers,rejected=receive([p for j,p in enumerate(packets) if j!=i],epoch,pub,q,i)
            assert len(peers)==NODES-1
            for j,p in {i:s,**peers}.items():
                k=(i,mode,j);cumulative[k]=cumulative.get(k,Stats()).merge(p)
            local=cumulative[i,mode,i]
            pastpeers={j:cumulative[i,mode,j] for j in peers}
            assert local==central_acc[mode,i]
            if (i,mode) not in ancestral:ancestral[i,mode]=core(s)
            base=ancestral[i,mode];h=base.fingerprint()
            # Retention probes are never supplied to proposal or gate.
            val=dataset(seed,mode,i,f"validation:{turn}",VALID)
            conf=dataset(seed,mode,i,f"confirmation:{turn}",VALID)
            ev=dataset(seed,mode,i,f"evaluation:{turn}",TEST)
            protected=probe(seed,mode,i)
            prior_other={k:e for k,e in active.items() if k[0]==i and k[1]!=mode}
            row={"seed":seed,"turn":turn,"mode":mode,"node":i,"examples_per_node":sum(local.counts),
                "verified":len(peers),"bytes":BUDGET-q.remaining,"rejected":rejected,
                "packet_ids":[p[0] for p in packets],"core_hash":h,"core_snapshot":snapshot(base),
                "local_cumulative":correct(local,ev),"local_latest":correct(s,ev),
                "ancestral":correct(base,ev),"arms":{}}
            for kind in ARMS:
                if kind=="latest":train,source=s,peers
                elif kind=="central":train,source=central_acc[mode,i],{j:central_acc[mode,j] for j in peers}
                else:train,source=local,pastpeers
                _,lib=propose(train,source,kind)
                k=(i,mode,kind);old=active.get(k)
                incumbent=old.model if old else base
                prev_score=correct(incumbent,ev)
                m,chosen,rank,confirmation=gate(incumbent,lib,val,conf)
                e,lineage=transition(old,m,chosen,seed,i,mode,turn,kind,row["packet_ids"])
                active[k]=e
                after=correct(m,ev)
                row["arms"][kind]={"previous_correct":prev_score,"correct":after,
                    "regressed":after<prev_score,"activated":chosen is not None,
                    "lineage":lineage,"rank":rank,"confirmation":confirmation,
                    "proposal_count":len(lib),"validation_model_calls":len(lib)*len(val),
                    "candidates":{key:{**r,"snapshot":snapshot(c),"selected":key==chosen}
                                  for key,(c,r) in lib.items()},
                    "retention_correct":correct(m,protected),"prior_retention_correct":correct(incumbent,protected)}
            a,b=row["arms"]["continual"],row["arms"]["central"]
            assert all(a[k]==b[k] for k in ("correct","activated","rank","confirmation","candidates"))
            assert all(active[k]==e for k,e in prior_other.items())
            row["other_contexts_preserved"]=len(prior_other)
            row["core_unchanged"]=base.fingerprint()==h
            row["protected_predictions_equal"]=all(base.predict(x)==ancestral[i,mode].predict(x) for x,_ in protected)
            records.append(row)
    return records

def summarize(rows):
    out=Counter()
    for r in rows:
        out.update(nodes=1,test_n=TEST,local_cumulative=r["local_cumulative"],local_latest=r["local_latest"],
                   ancestral=r["ancestral"],verified=r["verified"],bytes=r["bytes"],
                   core_unchanged=int(r["core_unchanged"]),protected_equal=int(r["protected_predictions_equal"]),
                   other_contexts_preserved=r["other_contexts_preserved"])
        for kind,a in r["arms"].items():
            out.update({kind:a["correct"],kind+"_previous":a["previous_correct"],
                kind+"_harm":int(a["regressed"]),kind+"_admitted":int(a["activated"]),
                kind+"_proposals":a["proposal_count"],kind+"_validation_calls":a["validation_model_calls"],
                kind+"_retention_delta":a["retention_correct"]-a["prior_retention_correct"]})
    return dict(out)

def benchmark(path):
    start=time.monotonic()
    with tempfile.TemporaryDirectory() as d:
        p,q=keys(d);rows=[]
        for seed in SEEDS:rows.extend(run_seed(seed,p,q))
        overall=summarize(rows)
        repeat=[r for r in rows if r["turn"]>=len(MODES)]
        revisits=summarize(repeat)
        modes={m:summarize([r for r in repeat if r["mode"]==m]) for m in MODES}
        result={"schema":"janus.swarm.r1.9.result","seeds":list(SEEDS),"schedule":list(SCHEDULE),
            "overall":overall,"revisits":revisits,"modes":modes,
            "core_objective":overall["core_unchanged"]==overall["nodes"]==overall["protected_equal"],
            "learning_objective":revisits["continual_admitted"]>0 and revisits["continual"]>revisits["latest"]
                and revisits["continual"]>=revisits["local_cumulative"]
                and revisits["continual_harm"]<=revisits["latest_harm"]
                and revisits["continual_retention_delta"]>=0
                and all(v["continual"]>=v["latest"] for v in modes.values()),
            "central_equivalent":overall["continual"]==overall["central"],
            "wall_seconds":round(time.monotonic()-start,3),
            "scope":"synthetic known contexts, one runner, six finite turns; no native AUTODIDACT or live quota",
            "budget":"same batch history available to arms; latest discards old stats by design; equal candidate cap eight, validation calls counted, no matched CPU"}
        return write_evidence(path,rows,result)

class Snap(unittest.TestCase):
    def setUp(self):
        self.s=Stats([12,12],[[2]*DIM,[10]*DIM])
        self.b=core(self.s)
    def test_new_seeds(self):self.assertFalse(set(SEEDS)&set(range(372)))
    def test_schedule(self):self.assertEqual(tuple(SCHEDULE),MODES*2)
    def test_merge(self):
        self.assertEqual(self.s.merge(self.s).counts,[24,24]);self.assertEqual(self.s.counts,[12,12])
    def test_cap(self):
        for k in ARMS:self.assertLessEqual(len(propose(self.s,{1:self.s,2:self.s,3:self.s},k)[1]),8)
    def test_gate_empty(self):self.assertEqual(gate(self.b,{},[],[])[0],self.b)
    def test_gate_no_gain(self):
        _,lib=propose(self.s,{},"continual")
        v=[((0,)*DIM,0)]*VALID
        self.assertIsNone(gate(self.b,lib,v,v)[1])
    def test_lineage(self):
        a,r=transition(None,self.b,None,372,0,"aligned",0,"continual",[])
        b,s=transition(a,self.b,None,372,0,"aligned",3,"continual",[])
        self.assertEqual(s["parent"],a.identity)
        self.assertNotEqual(a.identity,b.identity)
        self.assertEqual(r["id"],digest(encode({k:v for k,v in r.items() if k!="id"})))
    def test_immutable(self):
        h=self.b.fingerprint();self.s.learn((1,)*DIM,1);self.assertEqual(h,self.b.fingerprint())
    def test_probe_disjoint(self):
        self.assertNotEqual(probe(372,"aligned",0),dataset(372,"aligned",0,"evaluation:0",TEST))
    def test_sequential(self):
        with tempfile.TemporaryDirectory() as d:
            p,q=keys(d);rows=run_seed(372,p,q)
        self.assertEqual(len(rows),24)
        self.assertTrue(all(r["examples_per_node"]==(TRAIN if r["turn"]<3 else 2*TRAIN) for r in rows))
        self.assertTrue(all(r["core_unchanged"] for r in rows))
        self.assertGreater(sum(r["other_contexts_preserved"] for r in rows),0)
        self.assertTrue(all(r["arms"]["continual"]["correct"]==r["arms"]["central"]["correct"] for r in rows))
        for r in rows:
            if r["turn"]>=3:
                self.assertTrue(all(a["lineage"]["parent"] for a in r["arms"].values()))

if __name__=="__main__":
    import os
    run=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Snap))
    if not run.wasSuccessful():raise SystemExit(1)
    result=benchmark(os.environ.get("SWARM_EVIDENCE_R19","swarm-r1-9-evidence"))
    print("SWARM_R1_9_RESULT="+json.dumps(result,sort_keys=True),flush=True)
