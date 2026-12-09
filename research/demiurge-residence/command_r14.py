"""Read-only R1.4 reference command receiver. No general command interpreter."""
import hashlib,json,pathlib,sys,time
ROOT=pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
from residence import restore,CACHE
SRC="Hawkar-usls/Janus-Demiurge"
DST="Hawkar-usls/janus-distributed-ai-swarm"
RUN=48267975910
HEAD="e983582d7aa7179e818d0b2d4b9e82cbf392ea05"
MERGE="964e04d7115469dc7606120b3168c58db5dbc7fe"
DIGEST="530bf9ac45a3e624962dcf19006c8593ffe1fe9301a4fd13f67ebb19808f6749"
CID="7d70ef399636e7b181eba436783e4f828840d9b8a7c7da01c463b205f822d92c"
AGENT="c53c11e1-f561-42c0-a2bb-109ec689d441"
CACHE_SHA="7d014cda87f24a97ef01c409ffe2c1912af84fa3b9a0dec7dfa94a6c1a0c44e9"
def canon(d):return json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def validate(raw,metadata,now):
    assert len(raw)<=25000 and sha(raw)==DIGEST
    c=json.loads(raw)
    assert metadata["id"]==RUN and metadata["head_sha"]==HEAD
    assert metadata["head_repository"]["full_name"]==SRC
    assert metadata["path"]==".github/workflows/organ-command-r14.yml"
    assert metadata["event"]=="pull_request" and metadata["run_attempt"]==1
    assert metadata["status"]=="completed" and metadata["conclusion"]=="success"
    assert c["command_id"]==CID==sha(canon({k:v for k,v in c.items() if k!="command_id"}))
    assert c["schema"]=="janus.organ.command.reference.r14"
    assert c["source_repo"]==SRC and c["source_run"]==str(RUN) and c["source_commit"]==MERGE and c["source_attempt"]=="1"
    assert c["destination_repo"]==DST and c["agent_id"]==AGENT
    assert c["operation"]=="VERIFY_EXISTING_SPIRAL_RESIDENCE" and c["max_updates"]==0
    assert c["reference_only"] is True and c["p_vs_np"]=="OPEN" and c["authority_delta"]==0
    t=c["task"]
    assert t["repo"]==DST and t["agent_id"]==AGENT and t["parent_cache_sha256"]==CACHE_SHA
    assert t["mission"]=="SPIRAL_LINEAGE_RESEARCH" and t["generation"]==0
    assert t["dispatch_allowed"] is False and t["mode"]=="REFERENCE_PLAN_ONLY"
    assert t["expires"]-900<=now<t["expires"]
    return c
def main():
    p=pathlib.Path(sys.argv[1])
    raw=(p/"organ-command.json").read_bytes()
    meta=json.loads((p/"source-run.json").read_bytes())
    c=validate(raw,meta,int(time.time()))
    assert sha(CACHE.read_bytes())==CACHE_SHA
    assert json.loads(CACHE.read_bytes())["genome"]["agent_id"]==AGENT
    # Replay real existing spiral-contract computation. No state mutation or new learning.
    restore(CACHE_SHA)
    assert sha(CACHE.read_bytes())==CACHE_SHA
    report={"status":"PASS_CROSS_REPO_COMMAND_REFERENCE","command_id":CID,
       "source_run":RUN,"source_commit":MERGE,"destination":DST,"agent_id":AGENT,
       "cache_from_prior_run":48265814306,"same_cache_sha256":CACHE_SHA,
       "operation":c["operation"],"executed":True,"learning_updates":0,
       "automatic_artifact_pull":True,"autonomous_trigger":False,
       "exactly_once_distributed":False,"production_admission":"HOLD","p_vs_np":"OPEN"}
    (ROOT/"command-r14-receipt.json").write_bytes(canon(report))
    print("ORGAN_COMMAND_R14_RESULT",json.dumps(report))
if __name__=="__main__":main()
