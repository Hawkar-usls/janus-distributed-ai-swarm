"""One-shot SWARM reflex pilot: authenticated GitHub run metadata, pinned bytes.
No arbitrary operation, agent state mutation, or external command execution."""
import hashlib,json,os,pathlib,sys,time
from demiurge_spiral_swarm import SwarmSpiralController
SOURCE="Hawkar-usls/Janus-Demiurge"
DEST="Hawkar-usls/janus-distributed-ai-swarm"
RUN=48272714336
HEAD="c8a809d806876c6a51052c3e4be6661e54dd0877"
MERGE="8c6de57cf9d188dc3c395e8fcb42b549ba2f95fc"
DIGEST="f90622e76b5db228a0deb0e32cfe2745da21a8d144e80405e8d52cdfc813b235"
CID="28ea04dd7e64400a298d7925421198edab2bb9cc61bd7aaed5f9715d2d872e21"
AGENT="c53c11e1-f561-42c0-a2bb-109ec689d441"
KEYS=set("schema source_repo source_run source_commit source_attempt destination_repo agent_id operation issued expires max_updates reference_only p_vs_np authority_delta command_id".split())
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def sha(b):return hashlib.sha256(b).hexdigest()
def require(ok,msg):
    if not ok:raise ValueError(msg)
def validate(raw,m,now):
    require(len(raw)<=25000 and sha(raw)==DIGEST,"command digest")
    c=json.loads(raw)
    require(set(c)==KEYS,"closed schema")
    require(m["id"]==RUN and m["head_sha"]==HEAD and m["head_repository"]["full_name"]==SOURCE,"origin")
    require(m["path"]==".github/workflows/organ-reflex-r16.yml" and m["event"]=="pull_request","workflow")
    require(m["run_attempt"]==1 and m["status"]=="completed" and m["conclusion"]=="success","terminal run")
    require(c["command_id"]==CID==sha(canon({k:v for k,v in c.items() if k!="command_id"})),"identity")
    require(c["schema"]=="janus.organ.reflex.r16" and c["source_repo"]==SOURCE and c["source_run"]==str(RUN) and c["source_commit"]==MERGE and c["source_attempt"]=="1","source binding")
    require(c["destination_repo"]==DEST and c["agent_id"]==AGENT,"destination")
    require(c["operation"]=="VERIFY_SWARM_SPIRAL_CONTRACT" and c["max_updates"]==0 and c["reference_only"] is True,"operation")
    require(c["p_vs_np"]=="OPEN" and c["authority_delta"]==0,"authority")
    require(type(c["issued"]) is int and type(c["expires"]) is int and c["expires"]-c["issued"]==86400 and c["issued"]<=now<c["expires"],"deadline")
    return c
def execute(c):
    # Original local SWARM implementation, isolated reference state only.
    s=SwarmSpiralController(working_window=2)
    s.integrate(AGENT,{"status":"REFERENCE","score":1})
    s.record_failure(AGENT,{"status":"REJECTED","score":0},"R1.6 negative control")
    require(s.ledger(AGENT).active_state=={"status":"REFERENCE","score":1},"regression")
    s.validate()
    return {"turns":len(s.ledger(AGENT).turns),"genome_nodes":len(s.genome.nodes),"preserved_best":True}
def main():
    p=pathlib.Path(sys.argv[1]);output=pathlib.Path(sys.argv[2])
    raw=(p/"reflex-command.json").read_bytes();m=json.loads((p/"source-run.json").read_bytes())
    c=validate(raw,m,int(time.time()))
    mode=os.environ["GITHUB_EVENT_NAME"]
    require(mode in ("pull_request","schedule"),"event")
    # Negative controls run on the real command and metadata, not on invented evidence.
    for data,meta,now in [(raw+b" ",m,c["issued"]),(raw,dict(m,run_attempt=2),c["issued"]),(raw,m,c["expires"])]:
        try:validate(data,meta,now)
        except ValueError:pass
        else:raise ValueError("negative control accepted")
    proof=execute(c)
    r={"schema":"janus.organ.reflex.receipt.r16","status":"PASS_REFERENCE_REFLEX","command_id":CID,
       "source_run":RUN,"target_repo":DEST,"target_run":os.environ["GITHUB_RUN_ID"],"target_commit":os.environ["GITHUB_SHA"],
       "trigger":mode,"autonomous_schedule":mode=="schedule","proof":proof,"agent_wake":False,
       "learning_updates":0,"p_vs_np":"OPEN","production_admission":"HOLD","negative_controls":3}
    output.write_bytes(canon(r))
    print("REFLEX_R16_RESULT",json.dumps(r))
if __name__=="__main__":main()
