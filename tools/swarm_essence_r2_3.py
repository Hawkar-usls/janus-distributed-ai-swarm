"""R2.3A: actual ESSENCE v54 adapter verification and SWARM evidence import
via canonical Demiurge lineage. No model inference, training or authority."""
import argparse,hashlib,json,sys,unittest,struct
from pathlib import Path
from collections import Counter
ESS="bc05f07916cab24ae4fe814971b1de7e4b60a948bad1e99df19bbad720b2ef8d"
LINE="9f8d54a6e3d497a46a12d3a27752caa710900e1c5b4a506f6477812d35162025"
LEDGER="b2fb9f066c30ce777e8e09c8919cc957bd328ff9b1ac711048851fa742c1720f"
BASE="06d7e6228ca9aef2dc58eb55fe1c805aa3b66e4f8fb90b0e946ce6af47b1a662"
PINS={"worker0":"ab955a0ffcada3372203b79a074de91a7547f43be1224712d9e4ad3890682560","worker1":"1d9b606b406601922a3e57ec7e052d004a00af67e5272371ecbefbc0c84d22a8"}
R22A="32a4298f86e4aedd1dd129b34f175ea6efe738d4cb5dd1a9a177c365035d2a12"
R22C="ad6ad1f965ad395d670f63e5d3b1871b02b4510d93cf4385a35384fd32847cdc"
def req(ok,msg):
    if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def canon(o):return json.dumps(o,sort_keys=True,separators=(",",":"),allow_nan=False).encode()
def load(p):return json.loads(Path(p).read_bytes())
def blob(p): 
    b=Path(p).read_bytes();return hashlib.sha1(b"blob "+str(len(b)).encode()+b"\x00"+b).hexdigest()
def evidence(folder,pin):
    p=Path(folder);r=load(p/"report.json")
    req(r["parent"]==BASE and r["records_sha256"]==pin and sha((p/"records.json").read_bytes())==pin,"SWARM_RECORD_BINDING")
    req(r["native_admission"]=="HOLD" and r["gs_delta"] is None and r["parent_unchanged"] is True,"SWARM_AUTHORITY")
    return r
def contract(a,c):
    req(a["schema"]=="janus.swarm.r2.2a.protected" and a["protected_specialization_objective"] is True
        and a["full_collective_objective"] is False and a["policy"]["comparison:free"]=="worker0"
        and a["policy"]["missing:free"]=="worker1","R22A_POLICY")
    req(c["schema"]=="janus.swarm.r2.2c.conflict" and c["projection_gate"] is True
        and c["full_objective"] is False and c["router_gain"] is False,"R22C_HOLD")
    return {"native_parent_sha256":BASE,"specialists":PINS,"r22a_records":R22A,"r22c_records":R22C,
            "admitted_scope":"RESEARCH_REFERENCE_ONLY","production_promotion":False}
def verify_adapter_header(path):
    raw=Path(path).read_bytes()
    req(8<len(raw)<=6000000 and sha(raw)==ESS,"ADAPTER_PIN")
    n=struct.unpack("<Q",raw[:8])[0]
    req(0<n<=len(raw)-8,"HEADER_SIZE")
    h=json.loads(raw[8:8+n]);count=0;spans=[]
    for k,v in h.items():
        if k=="__metadata__":continue
        req(v["dtype"] in ("F32","F16","BF16") and len(v["shape"])==2 and all(type(z) is int and z>0 for z in v["shape"]),"ADAPTER_TENSOR")
        start,end=v["data_offsets"];num=v["shape"][0]*v["shape"][1]
        req(0<=start<end<=len(raw)-8-n and end-start==num*(4 if v["dtype"]=="F32" else 2),"ADAPTER_OFFSETS")
        spans.append((start,end));count+=num
    req(count==270336 and all(x[1]<=y[0] for x,y in zip(sorted(spans),sorted(spans)[1:])),"ADAPTER_PARAMETERS")
    return count
def build(root,state,a_dir,c_dir,out):
    root=Path(root).resolve();state=Path(state).resolve();sys.path.insert(0,str(root))
    from tools import essence_v54_neural_loop as v54
    from tools import essence_v48_recurrent_state as v48
    from spiral_evolution import SpiralLedger
    from swarm_genome_ledger import SwarmGenomeLedger
    for path,pin in {"tools/essence_v54_neural_loop.py":"016d51394f06e0cc7718125679f1415e6bcdf774","tools/essence_v48_recurrent_state.py":"d5ffaeaa9c59f2576bd496742828b96229284f97","spiral_evolution.py":"c87417dc5d0f91f81103e946923b343fc3419812","swarm_genome_ledger.py":"c68a4284a3118918b12b53ad0a1d0e20facd50b6"}.items():
        req(blob(root/path)==pin,"CANONICAL_SOURCE_DRIFT")
    ledger=v54.ledger_at(state)
    req(ledger["sha256"]==LEDGER and ledger["current_generation"]==3 and ledger["current_adapter_sha256"]==ESS and ledger["current_lineage_sha256"]==LINE,"ESSENCE_STATE_PIN")
    model=state/"models/v54gen0003"
    lineage=v48.check_model(model,ESS,LINE)
    req(lineage["production_promotion"] is False and lineage["steps"]==96 and lineage["trainable_adapter_parameters"]==270336,"ESSENCE_LINEAGE")
    cfg=load(model/"adapter_config.json")
    req(blob(model/"adapter_config.json")=="060bbd6b46c8a8951971c993caf44e64e1398ece" and cfg["base_model_name_or_path"]=="Qwen/Qwen2.5-0.5B-Instruct","ESSENCE_CONFIG")
    n=verify_adapter_header(model/"adapter_model.safetensors")
    a=evidence(a_dir,R22A);c=evidence(c_dir,R22C);s=contract(a,c)
    e={"family":"Qwen2.5-0.5B-LoRA","adapter":ESS,"lineage":LINE,"generation":3,"parameters":n,"production_promotion":False}
    genome=SwarmGenomeLedger("R23_SHADOW_EVIDENCE")
    nodes=[]
    for name,identity,observations in [("ESSENCE",e,ledger["attempts"]),("SWARM",s,[{"r22a":a["protected_specialization_objective"]},{"r22c":c["full_objective"]}])]:
        spiral=SpiralLedger("R23:"+name)
        for obs in observations:
            t=spiral.ascend(state_before=identity,candidate_state=obs,active_state_after=identity,promoted=False,lessons=["Evidence retained; no production or identity authority"])
            node=genome.register_spiral_turn(t,source_class="JANUS_OWNED",lineage_id="JANUS:R23:"+name,approved_for_identity_derivation=False)
            nodes.append(node)
    genome.validate()
    req(len(nodes)==6 and all(not x.trusted_as_cross_entity_parent for x in nodes),"IDENTITY_AUTHORITY")
    probe=SpiralLedger("R23:PROBE").ascend(state_before={},candidate_state={},active_state_after={})
    try:genome.register_spiral_turn(probe,extra_parent_ids=[nodes[0].genome_id])
    except ValueError as exc:req("FOREIGN_OR_UNTRUSTED_IDENTITY_PARENT" in str(exc),"WRONG_REJECTION")
    else:raise ValueError("CROSS_PARENT_ACCEPTED")
    genome.validate()
    out=Path(out);out.mkdir()
    (out/"genome.json").write_bytes(canon(genome.to_dict()))
    report={"schema":"janus.swarm.essence.r2.3.compatibility","essence":e,"swarm":s,"canonical_ledger_nodes":len(nodes),"cross_identity_parent_rejected":True,"same_architecture":False,"direct_weight_merge_allowed":False,"neural_inference_executed":False,"new_gradient_steps":0,"production_promotion":False,"gs_delta":None,"genome_sha256":sha((out/"genome.json").read_bytes())}
    (out/"report.json").write_bytes(canon(report));print("SWARM_R23_RESULT="+json.dumps(report,sort_keys=True))
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for name in ("root","state","a","c","out"):p.add_argument("--"+name,required=True)
    x=p.parse_args();build(x.root,x.state,x.a,x.c,x.out)
