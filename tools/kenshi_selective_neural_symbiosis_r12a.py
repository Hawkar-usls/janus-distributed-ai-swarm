#!/usr/bin/env python3
"""R1.2A: matched, real-data peer-information intervention pilot.
Original MAAT numerical guard, KENSHI transport, NIMB research parent.
AKINATOR peer-domain inference and TACHYON calibrated predictor are HOLD;
analytic need and paired development probes are explicit non-neural controls.
No final evaluation if the new cohort fails the preregistered diversity gate.
"""
from __future__ import annotations
import argparse, copy, hashlib, json, os, random, sys, time
from collections import Counter
from pathlib import Path
import torch
import torch.nn.functional as F
from kenshi_swarm_runtime import KenshiSpiralSwarmRuntime
from terminal_agent_sensor_r33 import begin as sensor_begin, observe as sensor_observe
from kenshi_causal_collective_plasticity_r11 import (
    need, canon, sha, git, write, CUSTODY, ROOT_HEAD, GENESIS_HEAD, DEMI_HEAD)

REGISTRY_HEAD="d41c0c18a932503197a6a159c9002e9baa6d985b"
R11_HEAD="4f0d426d12d2a0971051d8ad520c95cf19622ee4"
MAAT_HEAD="62946134d4530a7a1724d8c180104fd22c7ec102"
ARMS=("self","fixed","shuffled","entropy_only","gradient","paired_probe")
SEEDS=(12041,12042,12043)
N=4
ROUNDS=8
BATCH=12
CPU_CAP=180

def entropy(p):
    return -(p*p.clamp_min(1e-12).log()).sum(-1)

def entropy_control(own, peer):
    # No peer class preference: preserve own top class, match peer entropy.
    target=entropy(peer)
    lo=torch.full_like(target,1/own.shape[1]); hi=torch.ones_like(lo)
    for _ in range(24):
        mid=(lo+hi)/2
        h=-mid*mid.clamp_min(1e-12).log()-(1-mid)*((1-mid)/(own.shape[1]-1)).clamp_min(1e-12).log()
        lo=torch.where(h>target,mid,lo); hi=torch.where(h>target,hi,mid)
    m=(lo+hi)/2
    out=((1-m)/(own.shape[1]-1))[:,None].expand_as(own).clone()
    out.scatter_(1,own.argmax(-1,keepdim=True),m[:,None])
    return out

def main():
    ap=argparse.ArgumentParser()
    for k in ("genesis","demihead","demiurge","registry","out"):
        ap.add_argument("--"+k,type=Path,required=True)
    a=ap.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    torch.set_num_threads(1)
    for p,h in ((a.genesis,GENESIS_HEAD),(a.demihead,DEMI_HEAD),(a.demiurge,MAAT_HEAD),(a.registry,REGISTRY_HEAD)):
        need(git(p,"rev-parse","HEAD").strip()==h,"SOURCE_PIN")
    root=a.genesis/CUSTODY
    manifest=json.loads((root/"manifest.json").read_bytes())
    for name,meta in manifest["files"].items():
        raw=(root/name).read_bytes()
        need(len(raw)==meta["bytes"] and sha(raw)==meta["sha256"],"CUSTODY_HASH")
    original=root/"recovery-code"
    need((original/"janus_model/model.py").read_bytes()==(a.demiurge/"janus_model/model.py").read_bytes(),"MODEL_COMPATIBILITY")
    sys.path.insert(0,str(original.resolve()))
    sys.path.insert(0,str(a.demiurge.resolve()))
    sys.path.append(str((a.demihead/"tools").resolve()))
    from experiments.ocean_transformer.meta_next_train import make_model, split, inputs, tensor_digest, classify, chronology_allowed, model_logits
    from janus_model.train_registry import maat_guarded_step
    from spawnch_poroelastic_r11 import current_rss, RSS
    snap=json.loads((root/"snapshot.json").read_bytes())
    need(snap["source_head"]==ROOT_HEAD,"SNAPSHOT_PIN")
    seq,tr,valid,oldtest=split(snap); c=len(snap["labels"])
    ck=torch.load(root/"weights.pt",map_location="cpu",weights_only=True)
    parent=ck["state"]; pd=tensor_digest(parent)
    need(pd==manifest["tensor_sha256"],"PARENT_TENSOR")
    # Parent already saw its old training data. This is development, not a fresh exam.
    fit=tr[:int(.65*len(tr))]
    probe=tr[int(.65*len(tr))+16:]
    by= {k:[i for i in probe if seq[i]==k] for k in sorted(set(seq[i] for i in probe))}
    eligible={k:v for k,v in by.items() if len(v)>=3}
    # Development probe is deliberately class balanced; never resample final cohort.
    need(len(eligible)>=2,"INSUFFICIENT_REAL_DEVELOPMENT_CLASSES")
    chain=git(a.registry,"rev-list","--first-parent",REGISTRY_HEAD).splitlines()
    need(ROOT_HEAD in chain and R11_HEAD in chain,"FIRST_PARENT_HISTORY")
    stream=git(a.registry,"log","--first-parent","--diff-filter=A","--format=%x1e%H%x1f%cI","--name-only",ROOT_HEAD+".."+REGISTRY_HEAD,"--","*.json")
    prior=set(git(a.registry,"rev-list",ROOT_HEAD+".."+R11_HEAD).splitlines())
    labels={v:i for i,v in enumerate(snap["labels"])}
    events=[]
    for block in stream.split("\x1e"):
        if not block.strip():continue
        rows=block.strip().splitlines(); h=rows[0].split("\x1f")
        if len(h)!=2:continue
        paths=sorted(set(s.strip() for s in rows[1:] if s.strip().lower().endswith(".json") and chronology_allowed(s.strip())))
        if paths:events.append({"commit":h[0],"time":h[1],"path":paths[0],"label":labels.get(classify(paths[0]),c-1)})
    events.reverse()
    full=list(seq)+[e["label"] for e in events]
    fresh=[len(seq)+i for i,e in enumerate(events) if e["commit"] not in prior]
    support=Counter(full[i] for i in fresh)
    diversity=len(fresh)>=30 and len(support)>=3 and sum(n>=5 for n in support.values())>=3
    plan={"schema":"janus.kenshi.r12a.plan.v1","parent_tensor":pd,"registry_head":REGISTRY_HEAD,
          "excluded_r11_head":R11_HEAD,"maat_head":MAAT_HEAD,"seeds":list(SEEDS),"arms":list(ARMS),
          "agents":N,"rounds":ROUNDS,"batch":BATCH,"fit_count":len(fit),
          "probe_support":{str(k):len(v) for k,v in eligible.items()},"new_support":dict(support),
          "new_events":[events[i-len(seq)] for i in fresh],"fresh_gate":diversity,
          "fresh_rule":"at least 30 new events and at least three labels with >=5 observations each",
          "training_scope":"historical parent-exposed development; no fresh labels used for selection",
          "retention":"old validation and test reused only as diagnostics; final candidate must not lose parent-correct items",
          "tachyon":"HOLD_NO_INDEPENDENT_PEER_UTILITY_TRAINING_GROUPS",
          "akinator":"HOLD_ORIGINAL_PEER_DOMAIN_NOT_ATTESTED; analytic class-balanced need probe only"}
    write(a.out/"plan.json",plan)
    def load():
        m=make_model();m.load_state_dict(parent,strict=True);return m
    def pred(m,ids):
        return torch.softmax(model_logits(m,full,ids)[:,:c],-1)
    def measure(p,ids):
        y=torch.tensor([full[i] for i in ids]); ok=p.argmax(-1)==y
        l=-p[torch.arange(len(ids)),y].clamp_min(1e-12).log()
        classes=sorted(set(y.tolist()))
        return {"n":len(ids),"nll":float(l.mean()),"macro_nll":sum(float(l[y==k].mean()) for k in classes)/len(classes),
                "accuracy":float(ok.float().mean()),"balanced_accuracy":sum(float(ok[y==k].float().mean()) for k in classes)/len(classes),
                "correct":ok.tolist()}
    def step(m,opt,sx,sy,x,t,ordinal):
        m.train()
        logits=m(sx)[0][:,-1,:c]
        shared=m(x)[0][:,-1,:c]
        loss=F.cross_entropy(logits,sy)+.5*F.kl_div(F.log_softmax(shared,-1),t,reduction="batchmean")
        return maat_guarded_step(m,opt,torch.cat((logits,shared)),loss,ordinal)
    def clone(m,opt):
        m2=load();m2.load_state_dict(m.state_dict(),strict=True)
        o2=torch.optim.AdamW(m2.parameters(),lr=.001)
        o2.load_state_dict(copy.deepcopy(opt.state_dict()))
        return m2,o2
    parent_model=load()
    retention=valid+oldtest
    pm=measure(pred(parent_model,retention),retention)
    rows=[]; all_labels=[]
    for seed in SEEDS:
        offset=SEEDS.index(seed)
        for arm in ARMS[offset:]+ARMS[:offset]:
            start=time.process_time()
            ms=[load() for _ in range(N)]
            opts=[torch.optim.AdamW(m.parameters(),lr=.001) for m in ms]
            rt=KenshiSpiralSwarmRuntime(blackboard_window=512,spiral_window=64)
            names=[f"agent-{i}" for i in range(N)]
            for i,n in enumerate(names):rt.register_agent(n,"NEURAL_RESEARCH",lineage_id=f"{seed}-{i}",local_state={"parent":pd})
            rng=random.Random(seed);shards=[fit[i::N] for i in range(N)]
            labels_run=[]; wire=actual=probes=0; selected=Counter()
            for rnd in range(ROUNDS):
                need(time.process_time()-start<CPU_CAP and current_rss()<RSS,"SPAWNCH_RESOURCE_GUARD")
                ix=rng.choices(fit,k=BATCH); x,_=inputs(full,ix)
                # Equal class-weighted development query, all arms use identical draws.
                q=[rng.choice(eligible[k]) for k in sorted(eligible) for _ in range(3)]
                px,py=inputs(full,q)
                with torch.no_grad():
                    ts=[torch.softmax(m(x)[0][:,-1,:c],-1) for m in ms]
                for i,m in enumerate(ms):
                    sx,sy=inputs(full,rng.choices(shards[i],k=BATCH))
                    candidates=[ts[i],ts[(i-1)%N],ts[(i-1)%N].roll(1,0),entropy_control(ts[i],ts[(i-1)%N])]
                    donors=[i,(i-1)%N,(i-1)%N,(i-1)%N]
                    # Candidate peer alternatives for analytic/probe selector.
                    for j in range(N):
                        if j!=i:
                            candidates.append(ts[j]);donors.append(j)
                    # Actual paired AdamW interventions on disposable clones.
                    # Every arm pays identical number of probes and gradient calculations.
                    with torch.enable_grad():
                        pg=torch.autograd.grad(F.cross_entropy(m(px)[0][:,-1,:c],py),tuple(m.parameters()))
                        shared=m(x)[0][:,-1,:c]
                        align=[]
                        for t in candidates:
                            g=torch.autograd.grad(F.kl_div(F.log_softmax(shared,-1),t,reduction="batchmean"),tuple(m.parameters()),retain_graph=True)
                            dot=sum(float((u*v).sum()) for u,v in zip(pg,g))
                            norm=(sum(float((u*u).sum()) for u in pg)*sum(float((v*v).sum()) for v in g))**.5
                            align.append(dot/max(norm,1e-12))
                    losses=[]
                    for t in candidates:
                        shadow,op=clone(m,opts[i])
                        step(shadow,op,sx,sy,x,t,probes+1);probes+=1
                        with torch.no_grad():losses.append(float(F.cross_entropy(shadow(px)[0][:,-1,:c],py)))
                    gains=[losses[0]-v for v in losses]
                    choices={"self":0,"fixed":1,"shuffled":2,"entropy_only":3,
                             "gradient":max([0]+list(range(4,len(candidates))),key=lambda z:align[z]),
                             "paired_probe":max([0]+list(range(4,len(candidates))),key=lambda z:gains[z])}
                    k=choices[arm]; selected[str(k)]+=1
                    # Evidence is only development intervention; no forecast label claimed independent.
                    labels_run.append({"round":rnd,"receiver":i,"candidate_donors":donors,"gradient_alignment":align,
                                       "paired_dev_gain":gains,"chosen":k,"query_indices":q})
                    payload={"round":rnd,"indices":ix,"probabilities":candidates[k].tolist(),"control_kind":arm,"source_agent":donors[k]}
                    ev=rt.handoff(names[donors[k]],[names[i]],payload);wire+=len(canon(payload))
                    need(ev.recipient_ids==[names[i]],"HANDOFF")
                    t=torch.tensor(ev.payload["probabilities"],dtype=torch.float32)
                    sensor_start=sensor_begin()
                    measured_loss=step(m,opts[i],sx,sy,x,t,actual+1);actual+=1
                    sensor_observe(sensor_start,experiment="KENSHI_R12A",seed=seed,arm=arm,agent=names[i],
                                   step=rnd+1,loss=measured_loss,gradient=None,gradient_kind="UNAVAILABLE_ORIGINAL_MAAT_RETURN",
                                   parameters=sum(p.numel() for p in m.parameters() if p.requires_grad),
                                   parent=pd,handoff=ev.event_id)
                    rt.commit_turn(names[i],{"role":"NEURAL_RESEARCH","status":"ACTIVE","local_state":{"round":rnd,"tensor":tensor_digest(m.state_dict())}},trigger_event_ids=[ev.event_id],promoted=False,outcome="UNADMITTED")
            rt.validate()
            need(actual==N*ROUNDS and probes==actual*7,"MATCHED_COUNTS")
            need(time.process_time()-start<=CPU_CAP and current_rss()<RSS,"FINAL_BUDGET")
            need(all(rt.blackboard.agents[n]["lineage_id"]==f"{seed}-{i}" for i,n in enumerate(names)),"IDENTITY")
            cpu=time.process_time()-start
            p=torch.stack([pred(m,retention) for m in ms]).mean(0)
            rm=measure(p,retention)
            losses=sum(x and not y for x,y in zip(pm["correct"],rm["correct"]))
            dev=measure(torch.stack([pred(m,probe) for m in ms]).mean(0),probe)
            fm=measure(torch.stack([pred(m,fresh) for m in ms]).mean(0),fresh) if diversity else None
            dest=a.out/f"{seed}-{arm}";dest.mkdir()
            states=[m.state_dict() for m in ms]
            torch.save({"state_list":states,"parent_tensor":pd,"research_only":True},dest/"weights.pt")
            rt.save(dest/"kenshi.json");write(dest/"paired-development.json",labels_run)
            row={"seed":seed,"arm":arm,"steps":actual,"disposable_probe_steps":probes,"cpu_seconds":cpu,
                 "wire_bytes":wire,"choices":dict(selected),"development":dev,"retention":rm,
                 "parent_correct_losses":losses,"fresh":fm,"checkpoint_sha256":sha((dest/"weights.pt").read_bytes()),
                 "tensor_digests":[tensor_digest(s) for s in states]}
            rows.append(row);all_labels.extend(labels_run)
            write(dest/"receipt.json",row)
            print("R12A_ARM",json.dumps({k:row[k] for k in ("seed","arm","steps","disposable_probe_steps","cpu_seconds","parent_correct_losses")}|{"dev_macro_nll":dev["macro_nll"]}),flush=True)
    report={"schema":"janus.kenshi.r12a.result.v1","status":"HOLD_NO_FRESH_DIVERSE_COHORT" if not diversity else "HOLD_INDEPENDENT_ATTESTATION_REQUIRED",
            "run":os.getenv("GITHUB_RUN_ID"),"plan_sha256":sha((a.out/"plan.json").read_bytes()),
            "fresh_count":len(fresh),"fresh_support":dict(support),"fresh_gate":diversity,
            "development_classes":len(eligible),"arms":rows,"parent_retention":pm,
            "actual_updates":sum(r["steps"] for r in rows),"disposable_probe_updates":sum(r["disposable_probe_steps"] for r in rows),
            "paired_development_rows":len(all_labels),"independent_parent_groups":1,
            "native_maat_numeric_guard":True,"native_akinator_peer_inference":False,"native_tachyon_peer_forecast":False,
            "native_autodidact_consumption":False,"native_nimb_new_custody":False,"production_admission":False,"gs_delta":0,"paid_api_calls":0}
    write(a.out/"result.json",report)
    print("R12A_RESULT",report["status"],"fresh",len(fresh),"classes",len(support),"updates",report["actual_updates"],"probes",report["disposable_probe_updates"],flush=True)

if __name__=="__main__":main()
