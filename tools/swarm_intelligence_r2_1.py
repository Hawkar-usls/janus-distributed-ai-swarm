"""R2.1: evidence-only binding to the existing SwarmSpiralController.
Never activates an organ, executes a provider, approves a cross-entity identity
parent, or mutates the production ledger. Receipts are scoped to one pinned run.
"""
import argparse,json,tempfile,unittest
from pathlib import Path
from swarm_intelligence_r1 import encode,digest
from swarm_intelligence_r2_0 import manifest,IDS,CAP,SEEDS,MODES,TEST
from demiurge_spiral_swarm import SwarmSpiralController

SCENARIOS={"loss-0":[1,2,3],"loss-1":[0,2,3],"loss-2":[0,1,3],"loss-3":[0,1,2],
           "loss-opposite":[0,2],"loss-adjacent":[2,3],"loss-all":[]}
SOURCE_RUN="47714281700"
SOURCE_SHA="04c73fc911e3bc2eae70dc009f3d4c746fab08a7"

def validate_run(run):
    if (str(run.get("id"))!=SOURCE_RUN or run.get("head_sha")!=SOURCE_SHA or
        run.get("head_branch")!="research/swarm-intelligence-r1" or
        run.get("event")!="push" or run.get("status")!="completed" or run.get("conclusion")!="success" or
        run.get("path","").split("@")[0]!=".github/workflows/swarm-r2-distributed.yml"):
        raise ValueError("source run not confirmed")
    return {"GITHUB_RUN_ID":SOURCE_RUN,"GITHUB_RUN_ATTEMPT":str(run["run_attempt"]),"GITHUB_SHA":SOURCE_SHA}

def validate_receipt(obj,name,ctx,expected):
    allowed=SCENARIOS[name]
    missing=[i for i in IDS if i not in allowed and (i+1)%4 not in allowed]
    if (obj.get("context")!=ctx or obj.get("manifest")!=expected or
        obj.get("allowed_replicas")!=allowed or obj.get("missing")!=missing or
        obj.get("expected_missing")!=missing or obj.get("status")!=("HOLD" if missing else "PASS")):
        raise ValueError("receipt context or result mismatch")
    sources=obj.get("sources")
    if not isinstance(sources,dict) or set(sources)!=set(map(str,set(IDS)-set(missing))):
        raise ValueError("source set mismatch")
    for i,j in sources.items():
        if type(j) is not int or j not in allowed or j not in (int(i),(int(i)+1)%4):
            raise ValueError("source outside allowed replica set")
    size=obj.get("payload_bytes")
    if type(size) is not int or not 0<=size<=CAP:
        raise ValueError("payload budget")
    ev=obj.get("evaluation")
    if missing:
        if ev is not None:raise ValueError("missing shards cannot be evaluated")
    elif (not isinstance(ev,dict) or ev.get("test_n")!=len(SEEDS)*len(MODES)*len(IDS)*TEST or
          ev.get("central_equivalent") is not True or ev.get("recovered_specialist")!=ev.get("central") or
          any(type(ev.get(k)) is not int or not 0<=ev[k]<=ev["test_n"]
              for k in ("isolated","recovered_specialist","central"))):
        raise ValueError("evaluation receipt mismatch")
    return obj

def bind(receipts,ctx,expected):
    if set(receipts)!=set(SCENARIOS):raise ValueError("incomplete receipt set")
    checked={k:validate_receipt(v,k,ctx,expected) for k,v in receipts.items()}
    complete=[v["evaluation"] for v in checked.values() if v["status"]=="PASS"]
    if not complete or any(v!=complete[0] for v in complete):
        raise ValueError("recovered evaluations disagree")
    # Explicitly use the existing repo adapter, never production state or
    # cross-entity derivation; its older cross-parent boundary is not adequate.
    controller=SwarmSpiralController(working_window=2)
    entity="SWARM_R21_EVIDENCE_ONLY:"+ctx["GITHUB_RUN_ID"]+":"+ctx["GITHUB_RUN_ATTEMPT"]
    initial={"status":"NATIVE_HOLD","execution_authority":False,"identity_derivation":False,
             "context":ctx,"manifest":expected}
    controller.integrate(entity,initial,promoted=True,outcome="RESEARCH_ARCHIVE_INITIALIZED")
    for name in SCENARIOS:
        evidence={"scenario":name,"receipt":checked[name],"receipt_sha256":digest(encode(checked[name])),
                  "execution_authority":False,"identity_derivation":False}
        controller.record_failure(entity,evidence,"Expected loss/negative recovery retained" if checked[name]["status"]=="HOLD"
            else "Verified recovery evidence retained; no promotion of runtime state",
            constraints=["EVIDENCE_ONLY","NO_CROSS_ENTITY_PARENT","NO_PROVIDER_CALL","NATIVE_HOLD"])
    controller.validate()
    assert controller.ledger(entity).active_state==initial
    result=controller.to_dict()
    assert len(result["chronicle"])==8 and len(result["genome"]["nodes"])==8
    assert len(result["frontier"]["archive"])==6
    return result,{"schema":"janus.swarm.r2.1.evidence_binding","source_context":ctx,
        "source_manifest":expected,"recovered":len(complete),"hold":len(checked)-len(complete),
        "evidence_turns":len(result["chronicle"]),"genome_nodes":len(result["genome"]["nodes"]),
        "archived_frontier":len(result["frontier"]["archive"]),"active_state_unchanged":True,
        "native_admission":"HOLD","execution_authority":False,"identity_derivation":False,
        "provider_calls":0,"gs_delta":None,"ledger_sha256":digest(encode(result))}

def write_archive(root,ledger,report):
    root=Path(root);root.mkdir(parents=True,exist_ok=False)
    for name,v in (("ledger.json",ledger),("receipt.json",report)):
        raw=encode(v);p=root/name;p.write_bytes(raw)
        assert p.read_bytes()==raw
    files={p.name:digest(p.read_bytes()) for p in root.iterdir()}
    (root/"manifest.json").write_bytes(encode(files))
    return files

class Snap(unittest.TestCase):
    def setUp(self):
        self.ctx={"GITHUB_RUN_ID":SOURCE_RUN,"GITHUB_RUN_ATTEMPT":"1","GITHUB_SHA":SOURCE_SHA}
        self.h="f"*64
        self.receipts={}
        for name,allowed in SCENARIOS.items():
            missing=[i for i in IDS if i not in allowed and (i+1)%4 not in allowed]
            self.receipts[name]={"context":self.ctx,"manifest":self.h,"allowed_replicas":allowed,
              "missing":missing,"expected_missing":missing,"status":"HOLD" if missing else "PASS",
              "sources":{str(i):i if i in allowed else (i+1)%4 for i in IDS if i not in missing},
              "payload_bytes":100 if allowed else 0,
              "evaluation":None if missing else {"test_n":len(SEEDS)*len(MODES)*len(IDS)*TEST,
                   "isolated":100,"recovered_specialist":101,"central":101,"central_equivalent":True}}
    def test_bind_existing(self):
        d,r=bind(self.receipts,self.ctx,self.h)
        self.assertEqual((r["recovered"],r["hold"],r["genome_nodes"]),(5,2,8))
        self.assertFalse(r["execution_authority"])
        self.assertTrue(all(len(n["parent_ids"])<=1 for n in d["genome"]["nodes"].values()))
    def test_incomplete(self):
        del self.receipts["loss-all"]
        with self.assertRaises(ValueError):bind(self.receipts,self.ctx,self.h)
    def test_stale(self):
        self.receipts["loss-0"]["context"]={}
        with self.assertRaises(ValueError):bind(self.receipts,self.ctx,self.h)
    def test_false_pass(self):
        self.receipts["loss-all"]["status"]="PASS"
        with self.assertRaises(ValueError):bind(self.receipts,self.ctx,self.h)
    def test_wrong_source(self):
        self.receipts["loss-0"]["sources"]["0"]=0
        with self.assertRaises(ValueError):bind(self.receipts,self.ctx,self.h)
    def test_disagreement(self):
        self.receipts["loss-0"]["evaluation"]["central"]=102
        with self.assertRaises(ValueError):bind(self.receipts,self.ctx,self.h)
    def test_over_budget(self):
        self.receipts["loss-0"]["payload_bytes"]=CAP+1
        with self.assertRaises(ValueError):bind(self.receipts,self.ctx,self.h)
    def test_source_run_gate(self):
        with self.assertRaises(ValueError):validate_run({"id":SOURCE_RUN,"status":"in_progress"})
    def test_archive(self):
        d,r=bind(self.receipts,self.ctx,self.h)
        with tempfile.TemporaryDirectory() as p:
            f=write_archive(Path(p)/"archive",d,r)
            self.assertEqual(f["ledger.json"],r["ledger_sha256"])

def main():
    a=argparse.ArgumentParser();a.add_argument("command",choices=["snap","bind"])
    a.add_argument("--run");a.add_argument("--manifest");a.add_argument("--expected");a.add_argument("--root");a.add_argument("--out")
    args=a.parse_args()
    if args.command=="snap":
        run=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Snap))
        raise SystemExit(0 if run.wasSuccessful() else 1)
    ctx=validate_run(json.loads(Path(args.run).read_bytes()))
    manifest(args.manifest,ctx,args.expected)
    rows={name:json.loads((Path(args.root)/("recovery-"+name)/"receipt.json").read_bytes()) for name in SCENARIOS}
    ledger,report=bind(rows,ctx,args.expected)
    write_archive(args.out,ledger,report)
    print("SWARM_R2_1_RESULT="+json.dumps(report,sort_keys=True),flush=True)

if __name__=="__main__":main()
