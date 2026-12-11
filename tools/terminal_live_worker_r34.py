"""Bounded early artifact snapshots of the original training process.

The runner owns the child; no privilege change or remote dispatch.
The original command, model, seed and optimizer are unchanged. Official
Actions upload-artifact steps transmit data-only snapshots while it runs.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(os.environ["RUNNER_TEMP"])/"janus-terminal-r34-live"
TRACE=Path(os.environ["RUNNER_TEMP"])/"janus-terminal-r33"/"agent-steps.jsonl"
STATUS=ROOT/"exit.json"
LOG=ROOT/"training.log"

def atomic(path,value):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value,sort_keys=True,allow_nan=False)+"\n",encoding="utf-8")
    os.replace(tmp,path)

def child(command):
    rc=1
    try:
        # No new credential is passed to the trainer.
        env=dict(os.environ)
        env.pop("GH_TOKEN",None)
        rc=subprocess.run(command,env=env).returncode
        if rc<0:rc=128-rc
    finally:
        atomic(STATUS,{"exit_code":rc,"finished_utc_ns":time.time_ns()})
    return rc

def launch(command):
    ROOT.mkdir(parents=True,exist_ok=False)
    with LOG.open("wb") as fp:
        proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),"child","--",*command],
                              stdin=subprocess.DEVNULL,stdout=fp,stderr=subprocess.STDOUT,start_new_session=True)
    print("R34_TRAINER_STARTED",proc.pid,flush=True)

def read_rows():
    if not TRACE.is_file() or TRACE.stat().st_size>8_000_000:return []
    data=TRACE.read_bytes()
    # The writer may be in the middle of appending a final line.
    lines=data.split(b"\n")[:-1]
    return [json.loads(line) for line in lines if line.strip()]

def snapshot(slot,min_rows,wait):
    deadline=time.monotonic()+wait
    rows=[]
    while time.monotonic()<deadline:
        rows=read_rows()
        if len(rows)>=min_rows or STATUS.is_file():break
        time.sleep(.25)
    rows=read_rows()
    if not rows:
        print("R34_LIVE_SNAPSHOT_HOLD",slot,flush=True)
        return
    last=rows[-1]
    cohort=[r for r in rows if all(r[k]==last[k] for k in ("experiment","seed","arm"))]
    latest={}
    for row in cohort:latest[row["agent_id"]]=row
    exit_before=STATUS.is_file()
    captured=time.time_ns()
    d={"schema":"janus.terminal.agent_live_snapshot.r34.v1",
       "repository":os.environ["GITHUB_REPOSITORY"],"run_id":os.environ["GITHUB_RUN_ID"],
       "run_attempt":os.environ["GITHUB_RUN_ATTEMPT"],"event_sha":os.environ["GITHUB_SHA"],
       "job":os.environ["GITHUB_JOB"],"slot":slot,"captured_utc_ns":captured,
       "completed_rows_observed":len(rows),"worker_exit_known_at_capture":exit_before,
       "rows":list(latest.values()),"authority_delta":0}
    atomic(ROOT/f"snapshot-{slot}.json",d)
    print("R34_LIVE_SNAPSHOT",slot,"steps",len(rows),"worker_exit_known",exit_before,flush=True)

def finish():
    deadline=time.monotonic()+15*60
    while not STATUS.is_file() and time.monotonic()<deadline:
        time.sleep(.5)
    if LOG.is_file():
        with LOG.open("r",encoding="utf-8",errors="replace") as fp:
            for line in fp:print(line,end="",flush=True)
    if not STATUS.is_file():
        print("R34_TRAINER_EXIT_UNKNOWN",flush=True)
        return 1
    d=json.loads(STATUS.read_text())
    print("R34_TRAINER_EXIT",d["exit_code"],"finished_utc_ns",d["finished_utc_ns"],flush=True)
    return d["exit_code"]

if __name__=="__main__":
    mode=sys.argv[1]
    if mode in ("launch","child"):
        if len(sys.argv)<4 or sys.argv[2]!="--":raise SystemExit("command required")
        if mode=="launch":launch(sys.argv[3:])
        else:sys.exit(child(sys.argv[3:]))
    elif mode=="snapshot":
        snapshot(int(sys.argv[2]),int(sys.argv[3]),int(sys.argv[4]))
    elif mode=="finish":sys.exit(finish())
    else:raise SystemExit("unknown mode")
