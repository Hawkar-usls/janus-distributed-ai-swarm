"""R2.0: separate GitHub-hosted jobs, signed training shards, artifact replication.
Trust root is the current workflow run and its named artifacts, not an external
authority or proof of distinct physical hosts. No production credentials.
"""
import argparse,json,os,shutil,tempfile,unittest
from pathlib import Path
from swarm_intelligence_r1 import encode,digest,Rowan
from swarm_intelligence_r1_1 import openssl,sign,verify
from swarm_intelligence_r1_2 import Stats,dataset,correct,NODES,DIM,TRAIN,TEST,MODES
from swarm_intelligence_r1_6 import core,specialist

SEEDS=tuple(range(396,404))
IDS=tuple(range(4))
CAP=262144
FILES=("body.json","signature.bin","public.pem")

def run_context():
    return {k:os.environ[k] for k in ("GITHUB_RUN_ID","GITHUB_RUN_ATTEMPT","GITHUB_SHA")}

def write(path,value):Path(path).write_bytes(encode(value))
def read(path):return json.loads(Path(path).read_bytes())
def shard(node,ctx):
    rows=[]
    for seed in SEEDS:
        for mode in MODES:
            s=Stats()
            for x,y in dataset(seed,mode,node,"r2.0:train",TRAIN):s.learn(x,y)
            rows.append({"seed":seed,"mode":mode,"counts":s.counts,"ones":s.ones})
    return {"schema":"janus.swarm.r2.0.shard","context":ctx,"node":node,"rows":rows}

def produce(node,path,ctx):
    path=Path(path);path.mkdir(parents=True,exist_ok=False)
    raw=encode(shard(node,ctx))
    with tempfile.TemporaryDirectory() as d:
        private=Path(d)/"private.pem"
        openssl("genpkey","-algorithm","ED25519","-out",private)
        openssl("pkey","-in",private,"-pubout","-out",path/"public.pem")
        (path/"signature.bin").write_bytes(sign(private,raw))
    (path/"body.json").write_bytes(raw)
    print("R20_PRODUCER="+json.dumps({"node":node,"digest":digest(raw),"context":ctx}))

def fingerprints(path):
    return {name:digest((Path(path)/name).read_bytes()) for name in FILES}

def verify_shard(path,node,ctx,expected=None):
    path=Path(path)
    try:
        raw=(path/"body.json").read_bytes()
        if expected is not None and fingerprints(path)!=expected:return None
        obj=json.loads(raw)
        if encode(obj)!=raw or set(obj)!={"schema","context","node","rows"}:return None
        if obj["schema"]!="janus.swarm.r2.0.shard" or obj["context"]!=ctx or type(obj["node"]) is not int or obj["node"]!=node:return None
        if not verify(path/"public.pem",raw,(path/"signature.bin").read_bytes()):return None
        rows=obj["rows"]
        if [(r["seed"],r["mode"]) for r in rows]!=[(s,m) for s in SEEDS for m in MODES]:return None
        for r in rows:
            c,o=r["counts"],r["ones"]
            if set(r)!={"seed","mode","counts","ones"} or len(c)!=2 or any(type(v) is not int or v<0 for v in c) or sum(c)!=TRAIN:return None
            if len(o)!=2 or any(len(row)!=DIM or any(type(v) is not int or not 0<=v<=c[y] for v in row) for y,row in enumerate(o)):return None
        return obj
    except (OSError,ValueError,TypeError,KeyError,IndexError):return None

def make_manifest(root,path,ctx):
    root=Path(root);path=Path(path);path.mkdir(parents=True,exist_ok=False)
    entries={}
    for i in IDS:
        p=root/f"origin-{i}"
        if verify_shard(p,i,ctx) is None:raise ValueError("invalid origin")
        entries[str(i)]=fingerprints(p)
    body=encode({"schema":"janus.swarm.r2.0.manifest","context":ctx,"entries":entries})
    with tempfile.TemporaryDirectory() as d:
        k=Path(d)/"private.pem"
        openssl("genpkey","-algorithm","ED25519","-out",k)
        openssl("pkey","-in",k,"-pubout","-out",path/"public.pem")
        (path/"signature.bin").write_bytes(sign(k,body))
    (path/"body.json").write_bytes(body)
    return digest(body)

def manifest(path,ctx,expected):
    path=Path(path);raw=(path/"body.json").read_bytes()
    if digest(raw)!=expected or not verify(path/"public.pem",raw,(path/"signature.bin").read_bytes()):
        raise ValueError("manifest integrity")
    obj=json.loads(raw)
    if encode(obj)!=raw or obj.get("schema")!="janus.swarm.r2.0.manifest" or obj.get("context")!=ctx or set(obj["entries"])!=set(map(str,IDS)):
        raise ValueError("manifest context")
    return obj["entries"]

def replica(node,root,manifest_dir,out,ctx,expected):
    entries=manifest(manifest_dir,ctx,expected)
    out=Path(out);out.mkdir(parents=True,exist_ok=False)
    for i in (node,(node-1)%4):
        p=Path(root)/f"origin-{i}"
        if verify_shard(p,i,ctx,entries[str(i)]) is None:raise ValueError("invalid replica input")
        shutil.copytree(p,out/f"origin-{i}")
    write(out/"receipt.json",{"replica":node,"origins":[node,(node-1)%4],"manifest":expected,"context":ctx})

def restore(root,manifest_dir,ctx,expected,allowed,budget=CAP):
    entries=manifest(manifest_dir,ctx,expected)
    quota=Rowan(budget);restored={};sources={}
    for i in IDS:
        for j in allowed:
            p=Path(root)/f"replica-{j}"/f"origin-{i}"
            if not p.is_dir():continue
            try:size=sum((p/f).stat().st_size for f in FILES)
            except OSError:continue
            if not quota.reserve(size):continue
            item=verify_shard(p,i,ctx,entries[str(i)])
            if item is not None:
                restored[i]=item;sources[i]=j;break
    missing=sorted(set(IDS)-set(restored))
    return restored,{"status":"HOLD" if missing else "PASS","missing":missing,"sources":sources,
                     "payload_bytes":budget-quota.remaining,"allowed_replicas":list(allowed)}

def evaluate_restored(shards,ctx):
    # Only after complete recovery. The central comparator is generated separately,
    # never used to repair missing data or authorize a shard.
    models={}
    for i,s in shards.items():
        for r in s["rows"]:models[i,r["seed"],r["mode"]]=Stats(r["counts"],r["ones"])
    n=local=shared=central=0
    for seed in SEEDS:
        for mode in MODES:
            direct={}
            for i in IDS:
                s=Stats()
                for x,y in dataset(seed,mode,i,"r2.0:train",TRAIN):s.learn(x,y)
                direct[i]=s
                assert s==models[i,seed,mode]
            for i in IDS:
                s=models[i,seed,mode]
                b=core(s);h=b.fingerprint()
                m=specialist(s,{j:models[j,seed,mode] for j in IDS if j!=i})
                c=specialist(direct[i],{j:direct[j] for j in IDS if j!=i})
                test=dataset(seed,mode,i,"r2.0:held",TEST)
                assert m==c and h==b.fingerprint()
                local+=correct(b,test);shared+=correct(m,test);central+=correct(c,test);n+=len(test)
    return {"test_n":n,"isolated":local,"recovered_specialist":shared,"central":central,
            "central_equivalent":shared==central}

def run_recovery(root,manifest_dir,out,ctx,expected,allowed):
    shards,r=restore(root,manifest_dir,ctx,expected,allowed)
    # 2 copies on adjacent replica slots; all single losses and opposite double loss
    # recover, adjacent double loss leaves an origin unavailable.
    expected_missing=[i for i in IDS if i not in allowed and (i+1)%4 not in allowed]
    assert r["missing"]==expected_missing
    if not expected_missing:r["evaluation"]=evaluate_restored(shards,ctx)
    else:r["evaluation"]=None
    r["context"]=ctx;r["manifest"]=expected;r["expected_missing"]=expected_missing
    path=Path(out);path.mkdir(parents=True,exist_ok=False);write(path/"receipt.json",r)
    print("R20_RECOVERY="+json.dumps(r,sort_keys=True))

class Snap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=tempfile.TemporaryDirectory()
        cls.root=Path(cls.tmp.name);cls.ctx={"GITHUB_RUN_ID":"fixture","GITHUB_RUN_ATTEMPT":"1","GITHUB_SHA":"fixture"}
        cls.orig=cls.root/"orig";cls.rep=cls.root/"rep";cls.m=cls.root/"manifest"
        for i in IDS:produce(i,cls.orig/f"origin-{i}",cls.ctx)
        cls.h=make_manifest(cls.orig,cls.m,cls.ctx)
        for i in IDS:replica(i,cls.orig,cls.m,cls.rep/f"replica-{i}",cls.ctx,cls.h)
    @classmethod
    def tearDownClass(cls):cls.tmp.cleanup()
    def recover(self,allowed,budget=CAP):return restore(self.rep,self.m,self.ctx,self.h,allowed,budget)[1]
    def test_single_losses(self):
        for i in IDS:self.assertEqual(self.recover([j for j in IDS if j!=i])["status"],"PASS")
    def test_double_opposite(self):self.assertEqual(self.recover([0,2])["status"],"PASS")
    def test_double_adjacent(self):self.assertEqual(self.recover([2,3])["missing"],[0])
    def test_all_lost(self):self.assertEqual(self.recover([])["missing"],list(IDS))
    def test_budget(self):self.assertEqual(self.recover(IDS,0)["status"],"HOLD")
    def test_context(self):
        self.assertIsNone(verify_shard(self.orig/"origin-0",0,{}))
    def test_manifest_pin(self):
        with self.assertRaises(ValueError):manifest(self.m,self.ctx,"0"*64)
    def test_origin_swap(self):
        self.assertIsNone(verify_shard(self.orig/"origin-0",1,self.ctx))
    def test_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"bad";shutil.copytree(self.orig/"origin-0",p)
            (p/"body.json").write_bytes((p/"body.json").read_bytes()+b" ")
            self.assertIsNone(verify_shard(p,0,self.ctx))
    def test_eval(self):
        shards,_=restore(self.rep,self.m,self.ctx,self.h,IDS)
        self.assertTrue(evaluate_restored(shards,self.ctx)["central_equivalent"])

def main():
    a=argparse.ArgumentParser();a.add_argument("command",choices=["snap","produce","manifest","replica","recover"])
    a.add_argument("--node",type=int,choices=IDS);a.add_argument("--root");a.add_argument("--manifest");a.add_argument("--out")
    a.add_argument("--expected");a.add_argument("--allowed",default="")
    args=a.parse_args()
    if args.command=="snap":
        run=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Snap))
        raise SystemExit(0 if run.wasSuccessful() else 1)
    ctx=run_context()
    if args.command=="produce":produce(args.node,args.out,ctx)
    elif args.command=="manifest":
        h=make_manifest(args.root,args.out,ctx)
        with open(os.environ["GITHUB_OUTPUT"],"a") as f:f.write("manifest_id="+h+"\n")
    elif args.command=="replica":replica(args.node,args.root,args.manifest,args.out,ctx,args.expected)
    else:run_recovery(args.root,args.manifest,args.out,ctx,args.expected,[int(x) for x in args.allowed.split(",") if x])

if __name__=="__main__":main()
