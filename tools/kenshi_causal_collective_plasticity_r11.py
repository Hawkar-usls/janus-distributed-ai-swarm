#!/usr/bin/env python3
"""R1.1 real-history paired neural collaboration exam; research only.

Reuses native Ocean transformer / NIMB checkpoint and original Kenshi runtime.
Equal model calls, optimizer steps, token budgets and CPU caps per arm. Actual
CPU includes messaging; prospective cohort is a pinned first-parent extension.
No production mutation, dispatch, external model calls, or automatic admission.
"""
from __future__ import annotations
import argparse, hashlib, json, os, random, subprocess, sys, time
from pathlib import Path
from collections import Counter, defaultdict
import torch
import torch.nn.functional as F
from kenshi_swarm_runtime import KenshiSpiralSwarmRuntime
from terminal_agent_sensor_r33 import begin as sensor_begin, observe as sensor_observe

ARMS = ("isolated", "cooperative", "shuffled")
SEEDS = (11041, 11042, 11043)
N = 4
STEPS = 24
BATCH = 16
CPU_CAP = 120
ROOT_HEAD = "73adbe4d5422703658927fc44f4f5929794fe0e4"
EXAM_HEAD = "4f0d426d12d2a0971051d8ad520c95cf19622ee4"
GENESIS_HEAD = "2d921e4658362b003f1cd238cebcdde209e2b10f"
DEMI_HEAD = "3ba3efc836679d62a3aa7e03fba6624e592b0900"
CUSTODY = "research/nimb_neural_population/river-r12a/48758456542"

def need(ok, message):
    if not ok:
        raise ValueError(message)

def canon(x):
    return json.dumps(x, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args], text=True, timeout=90)

def write(path, data):
    path.write_bytes(canon(data) + b"\n")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--genesis", type=Path, required=True)
    p.add_argument("--demihead", type=Path, required=True)
    p.add_argument("--registry", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a=p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(1)
    need(git(a.genesis,"rev-parse","HEAD").strip()==GENESIS_HEAD,"GENESIS_PIN")
    need(git(a.demihead,"rev-parse","HEAD").strip()==DEMI_HEAD,"DEMIHEAD_PIN")
    need(git(a.registry,"rev-parse","HEAD").strip()==EXAM_HEAD,"REGISTRY_PIN")
    root=a.genesis/CUSTODY
    manifest=json.loads((root/"manifest.json").read_bytes())
    for name, meta in manifest["files"].items():
        raw=(root/name).read_bytes()
        need(len(raw)==meta["bytes"] and sha(raw)==meta["sha256"],"CUSTODY_HASH_"+name)
    foundation=json.loads((a.genesis/".janus/KENSHI_SWARM_FOUNDATION.json").read_bytes())
    need("SYNC_STATE_NOT_IDENTITY" in foundation["canonical_laws"],"GENESIS_LAW")
    sys.path.insert(0,str(root/"recovery-code"))
    from experiments.ocean_transformer.meta_next_train import (
        make_model, split, inputs, tensor_digest, classify, chronology_allowed, model_logits, baseline)
    # SPAWNCH's existing resource guard, not a claim of native neural orchestration.
    sys.path.append(str(a.demihead/"tools"))
    from spawnch_poroelastic_r11 import current_rss, RSS
    snap=json.loads((root/"snapshot.json").read_bytes())
    need(snap["source_head"]==ROOT_HEAD,"SNAPSHOT_PIN")
    seq,tr,valid,oldtest=split(snap)
    c=len(snap["labels"])
    need(snap["labels"][-1]=="OTHER","LABEL_MAP")
    ck=torch.load(root/"weights.pt",map_location="cpu",weights_only=True)
    parent=ck["state"]
    need(tensor_digest(parent)==manifest["tensor_sha256"],"PARENT_TENSOR")
    chain=git(a.registry,"rev-list","--first-parent",EXAM_HEAD).splitlines()
    need(ROOT_HEAD in chain,"FIRST_PARENT_EXTENSION_UNAVAILABLE")
    stream=git(a.registry,"log","--first-parent","--diff-filter=A","--format=%x1e%H%x1f%cI","--name-only",ROOT_HEAD+".."+EXAM_HEAD,"--","*.json")
    seen={e["commit"] for e in snap["events"]}
    new=[]
    for block in stream.split("\x1e"):
        if not block.strip(): continue
        rows=block.strip().splitlines()
        h=rows[0].split("\x1f")
        if len(h)!=2: continue
        paths=sorted(set(s.strip() for s in rows[1:] if s.strip().lower().endswith(".json") and chronology_allowed(s.strip())))
        if not paths: continue
        need(h[0] not in seen,"PROSPECTIVE_OVERLAP")
        seen.add(h[0])
        new.append({"commit":h[0],"timestamp":h[1],"path":paths[0],"category":classify(paths[0])})
    new.reverse()
    labels={v:i for i,v in enumerate(snap["labels"])}
    full=list(seq)+[labels.get(e["category"],c-1) for e in new]
    future=list(range(len(seq),len(full)))
    plan={"schema":"janus.kenshi.causal_collective_plasticity.r11.plan","arms":list(ARMS),
          "seeds":list(SEEDS),"population":N,"steps_per_agent":STEPS,"batch":BATCH,
          "cpu_cap_per_arm_seconds":CPU_CAP,"rss_cap_kib":RSS,"parent_tensor_sha256":tensor_digest(parent),
          "snapshot_sha256":manifest["snapshot_sha256"],"genesis_head":GENESIS_HEAD,
          "demihead_head":DEMI_HEAD,"registry_parent":ROOT_HEAD,"registry_exam_head":EXAM_HEAD,
          "prospective_events":new,"training_indices_sha256":sha(canon(tr)),
          "scoring":"ensemble mean probabilities identical in all arms; lower NLL, accuracy nonregression, no parent-correct item lost; 3 seeds; min 30 prospective events; same fixed compute counts and <=10% realized CPU excess",
          "candidate_arm":"cooperative","no_production":True}
    write(a.out/"plan.json",plan)
    def load_model():
        m=make_model();m.load_state_dict(parent,strict=True);return m
    def probs(models, ids):
        with torch.no_grad():
            return torch.stack([torch.softmax(model_logits(m,full,ids)[:,:c],-1) for m in models]).mean(0)
    def measure(p, ids):
        y=torch.tensor([full[i] for i in ids])
        hit=p.argmax(-1)==y
        losses=-p[torch.arange(len(ids)),y].clamp_min(1e-12).log()
        return {"n":len(ids),"accuracy":float(hit.float().mean()),"nll":float(losses.mean()),
                "correct":hit.tolist(),"item_nll":losses.tolist()}
    parent_model=load_model()
    cohorts={"old_validation":valid,"old_test":oldtest}
    if future: cohorts["prospective"]=future
    parent_metrics={k:measure(probs([parent_model],ids),ids) for k,ids in cohorts.items()}
    arms=[]
    for seed in SEEDS:
        # rotate order to reduce systematic CPU-order effects
        order=ARMS[SEEDS.index(seed):]+ARMS[:SEEDS.index(seed)]
        for arm in order:
            start=time.process_time()
            models=[load_model() for _ in range(N)]
            opts=[torch.optim.AdamW(m.parameters(),lr=.001) for m in models]
            rt=KenshiSpiralSwarmRuntime(blackboard_window=512,spiral_window=64)
            names=["agent-"+str(i) for i in range(N)]
            for i,name in enumerate(names):
                rt.register_agent(name,"NEURAL_RESEARCH",lineage_id=f"seed-{seed}-lineage-{i}",local_state={"parent":plan["parent_tensor_sha256"]})
            rngs=[random.Random(seed+53*i) for i in range(N)]
            shared_rng=random.Random(seed+9000)
            steps=0; gradients=[]; wire=0
            for step in range(STEPS):
                need(time.process_time()-start<CPU_CAP and current_rss()<RSS,"SPAWNCH_RESOURCE_GUARD")
                picks=shared_rng.choices(tr,k=BATCH)
                x,_=inputs(full,picks)
                with torch.no_grad():
                    teachers=[torch.softmax(m(x)[0][:,-1,:c],-1) for m in models]
                events=[]
                for i in range(N):
                    sender=i if arm=="isolated" else (i-1)%N
                    teacher=teachers[sender]
                    if arm=="shuffled": teacher=teacher.roll(1,0)
                    payload={"step":step,"indices":picks,"probabilities":teacher.tolist(),
                             "teacher_mode":arm,"source_tensor":tensor_digest(models[sender].state_dict())}
                    e=rt.handoff(names[sender],[names[i]],payload)
                    wire+=len(canon(payload))
                    events.append(e)
                for i,m in enumerate(models):
                    e=events[i]
                    need(e.recipient_ids==[names[i]] and e.payload["indices"]==picks,"HANDOFF_BINDING")
                    teacher=torch.tensor(e.payload["probabilities"],dtype=torch.float32)
                    idx=rngs[i].choices(tr[i::N],k=BATCH)
                    sx,sy=inputs(full,idx)
                    sensor_start=sensor_begin()
                    m.train();opts[i].zero_grad(set_to_none=True)
                    supervised=F.cross_entropy(m(sx)[0][:,-1,:c],sy)
                    shared=m(x)[0][:,-1,:c]
                    loss=supervised+.5*F.kl_div(F.log_softmax(shared,-1),teacher,reduction="batchmean")
                    need(bool(torch.isfinite(loss)),"NONFINITE_LOSS")
                    loss.backward()
                    norm=torch.nn.utils.clip_grad_norm_(m.parameters(),1.,error_if_nonfinite=True)
                    gradients.append(float(norm))
                    opts[i].step()
                    sensor_observe(sensor_start,experiment="KENSHI_R11",seed=seed,arm=arm,agent=names[i],
                                   step=step+1,loss=float(loss.detach()),gradient=float(norm),gradient_kind="PRECLIP_L2",
                                   parameters=sum(p.numel() for p in m.parameters() if p.requires_grad),
                                   parent=plan["parent_tensor_sha256"],handoff=e.event_id)
                    rt.commit_turn(names[i],{"role":"NEURAL_RESEARCH","status":"ACTIVE",
                         "local_state":{"step":step,"tensor":tensor_digest(m.state_dict())}},
                         trigger_event_ids=[e.event_id],promoted=False,outcome="RESEARCH_UPDATE_UNADMITTED")
                    steps+=1
            rt.validate()
            need(steps==N*STEPS,"STEP_BUDGET")
            need(all(rt.blackboard.agents[n]["lineage_id"]==f"seed-{seed}-lineage-{i}" for i,n in enumerate(names)),"IDENTITY")
            cpu=time.process_time()-start
            need(cpu<=CPU_CAP and current_rss()<RSS,"FINAL_RESOURCE_GUARD")
            states=[m.state_dict() for m in models]
            digests=[tensor_digest(s) for s in states]
            need(all(d!=plan["parent_tensor_sha256"] for d in digests),"NO_NEURAL_UPDATE")
            metrics={k:measure(probs(models,ids),ids) for k,ids in cohorts.items()}
            row={"seed":seed,"arm":arm,"cpu_seconds":cpu,"wire_bytes":wire,
                 "optimizer_steps":steps,"model_forward_calls_training":steps*3,
                 "training_input_tokens":steps*3*BATCH*16,"gradient_norm_min":min(gradients),
                 "gradient_norm_max":max(gradients),"tensor_digests":digests,
                 "handoff_count":sum(e.kind=="HANDOFF" for e in rt.blackboard.events),
                 "metrics":metrics}
            path=a.out/f"{seed}-{arm}"
            path.mkdir()
            rt.save(path/"kenshi.json")
            torch.save({"state_list":states,"parent_tensor":plan["parent_tensor_sha256"],"research_only":True},path/"weights.pt")
            row["checkpoint_sha256"]=sha((path/"weights.pt").read_bytes())
            write(path/"receipt.json",row)
            arms.append(row)
            print("R11_ARM",seed,arm,cpu,metrics.get("prospective",{}).get("accuracy"),flush=True)
    checks=[]
    for seed in SEEDS:
        rows={r["arm"]:r for r in arms if r["seed"]==seed}
        co=rows["cooperative"]
        for arm in ("isolated","shuffled"):
            control=rows[arm]
            checks.append({"seed":seed,"control":arm,"compute_counts_equal":all(co[k]==control[k] for k in ("optimizer_steps","model_forward_calls_training","training_input_tokens")),
                "cpu_ratio":co["cpu_seconds"]/max(control["cpu_seconds"],1e-9),
                "prospective_nll_gain":control["metrics"]["prospective"]["nll"]-co["metrics"]["prospective"]["nll"] if future else None,
                "prospective_accuracy_gain":co["metrics"]["prospective"]["accuracy"]-control["metrics"]["prospective"]["accuracy"] if future else None,
                "old_parent_correct_losses":sum(a and not b for k in ("old_validation","old_test") for a,b in zip(parent_metrics[k]["correct"],co["metrics"][k]["correct"]))})
    evidence_ok=len(future)>=30 and all(x["compute_counts_equal"] and x["cpu_ratio"]<=1.1 and x["prospective_nll_gain"]>0 and x["prospective_accuracy_gain"]>=0 and x["old_parent_correct_losses"]==0 for x in checks)
    report={"schema":"janus.kenshi.causal_collective_plasticity.r11.result","status":"LOCAL_CANDIDATE_PENDING_INDEPENDENT_EGO" if evidence_ok else "HOLD_NO_ADMISSIBLE_COLLECTIVE_GAIN",
            "plan_sha256":sha((a.out/"plan.json").read_bytes()),"run_id":os.getenv("GITHUB_RUN_ID"),
            "prospective_count":len(future),"parent_metrics":parent_metrics,"arms":arms,"comparisons":checks,
            "nonneural_baseline_prospective":baseline(full,tr,future,c) if future else None,
            "native_neural_updates":sum(r["optimizer_steps"] for r in arms),"local_candidate":evidence_ok,
            "independent_attestation":False,"native_spawnch_orchestration":False,
            "scope":"single runner, original neural model and Kenshi runtime, SPAWNCH resource guard only; historical metadata prediction, not general intelligence",
            "autodidact_admission":False,"nimb_production_admission":False,"gs_delta":0,"paid_api_calls":0}
    write(a.out/"result.json",report)
    print("R11_RESULT",report["status"],"prospective",len(future),flush=True)

if __name__=="__main__":
    main()
