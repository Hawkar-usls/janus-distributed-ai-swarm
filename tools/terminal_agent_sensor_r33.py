"""Passive per-agent operation sensor for original KENSHI training.
No new optimizer, model, data, credentials, or training authority.
Only completed resident steps, not disposable probes, enter this stream.
"""
import hashlib
import json
import math
import os
from pathlib import Path
import time
import sys

SCHEMA="janus.terminal.agent_step.r33.v1"
REPO="Hawkar-usls/janus-distributed-ai-swarm"
def seal(d):
    return hashlib.sha256(json.dumps(d,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def begin():
    return time.time_ns(),time.monotonic_ns(),time.process_time_ns()

def observe(start, *, experiment, seed, arm, agent, step, loss, gradient, gradient_kind, parameters, parent, handoff):
    if os.environ.get("GITHUB_REPOSITORY")!=REPO or os.environ.get("GITHUB_REF")!="refs/heads/main":
        return
    try:
        wall1,mono1,cpu1=begin()
        wall0,mono0,cpu0=start
        if not 0<wall0<wall1 or not mono1>mono0 or cpu1<cpu0:
            return
        if not math.isfinite(loss) or loss<0 or (gradient is not None and (not math.isfinite(gradient) or gradient<0)):
            return
        row={"schema":SCHEMA,"repository":REPO,"run_id":os.environ["GITHUB_RUN_ID"],
             "run_attempt":os.environ["GITHUB_RUN_ATTEMPT"],"event_sha":os.environ["GITHUB_SHA"],"job":os.environ["GITHUB_JOB"],
             "experiment":experiment,"seed":seed,"arm":arm,"agent_id":agent,"step":step,"operation":"TRAIN_STEP",
             "model_id":"OCEAN_METADATA_TRANSFORMER","objective":"SUPERVISED_CE_PLUS_HALF_PEER_KL",
             "parent_tensor_sha256":parent,"handoff_id":handoff,"train_loss":loss,"gradient_norm":gradient,
             "gradient_kind":gradient_kind,"trainable_parameters":parameters,"process_id":os.getpid(),
             "start_utc_ns":wall0,"end_utc_ns":wall1,"elapsed_monotonic_ns":mono1-mono0,"process_cpu_ns":cpu1-cpu0,
             "clock_cross_runner_verified":False,"production_admitted":False,"authority_delta":0}
        row["sha256"]=seal(row)
        root=Path(os.environ["RUNNER_TEMP"])/"janus-terminal-r33"
        root.mkdir(exist_ok=True)
        with (root/"agent-steps.jsonl").open("a",encoding="utf-8") as fp:
            fp.write(json.dumps(row,sort_keys=True,allow_nan=False)+"\n")
        # Bounded console samples during actual training; full trace in artifact.
        if step==1 or step%8==0:
            print("JANUS_AGENT_STEP_R33="+json.dumps(row,sort_keys=True),flush=True)
    except Exception as exc:
        print("JANUS_AGENT_SENSOR_HOLD="+type(exc).__name__,file=sys.stderr)
