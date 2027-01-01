"""Use the real worker loop with a virtual clock and a deterministic lifecycle service."""
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch
import sys, threading, itertools, tempfile, os
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from frostbolt import bridge, roles, store

serial=itertools.count()
class Timeline:
    def __init__(self):
        self.t=0.0
    def monotonic(self):
        return self.t
    def now(self):
        return 1800000000000+int(self.t*1000)

class Local:
    def __init__(self,clock,role,scenario):
        self.clock=clock
        self.scenario=scenario
        self.worker=dict(role=role,job=f"{next(serial):048x}",label=roles.LABELS[role],status="active")
        self.s=dict(active={})
        self.view=dict(files=["scores.py"],inplace=False,form="files",kind="change")
        self.service=NS(lock=threading.RLock(),life=self,launches={},children={})
        self.count=0
        self.stops=[]
        self.pending=True
        self.events=[]
    def launch(self,request):
        assert request["role"]=="leaf" and request["allowed_toolsets"]==["frostbolt"]
        assert request["correlation_id"]==self.worker["job"]
        rec=self.service.launches["parent","turn"]
        self.rec=rec
        tag="fresh-"+self.worker["job"]
        rec.update(identity=tag,child=tag)
        self.service.children[tag]=rec
        return NS(subagent_id=tag,provider="omlx",model="local")
    def attach(self,worker,ident,model,provider):
        worker.update(host=ident,model=model,provider=provider)
        self.s["active"]["attached"]=True
    def ready(self,job,assignment):
        # Preflight time is separate. It cannot spend the worker's working time.
        self.clock.t+=77
        self.zero=self.clock.t
        return dict(job=job,role=self.worker["role"],objective="Check 2 × 4")
    def save(self):
        return
    def log(self,*args):
        self.events.append(args)
    def cancel(self,handle,reason):
        self.stops.append((self.clock.t-self.zero,reason))
    def handle_controls(self,job,steer,cancel,timing):
        if self.scenario=="owner" and self.pending:
            self.pending=False
            cancel()
        if self.scenario=="extended" and self.pending:
            self.pending=False
            assert timing("extend")
    def wait(self,handle,timeout_seconds):
        assert self.rec["signal"].is_set()
        assert self.worker["briefChars"]==len(self.rec["packet"])>0
        assert self.worker["limitMinutes"]==60
        assert self.worker["limitStarted"]==1800000000000+int(self.zero*1000)
        self.count+=1
        if self.stops:
            if self.scenario=="stalled":
                self.clock.t+=76
                return NS(completed=False)
            return NS(completed=True)
        self.rec.update(delivered=True,fetched=True,ended=True)
        ticks={"quick":[2],"full":[901,1801,3599],"extended":[81,901,3599],"expire":[1801,3600],
               "stalled":[3601],"lastpoll":[3599.9,3600.1],"exact":[3599.9,3600]}
        steps=ticks[self.scenario]
        self.clock.t=self.zero+steps[self.count-1]
        return NS(completed=self.count==len(steps) and self.scenario not in ("stalled","expire"))
    def result(self,handle):
        return NS(ready=True,terminal_state=NS(value="SUCCEEDED"),result_hash="hash",
                  usage_metadata={},tool_execution_summary={},summary="completed")

def exercise(clock,role,scenario):
    flow=Local(clock,role,scenario)
    runner=bridge.Runner(flow.service,"parent","turn",desktop=True)
    try:
        result=runner.run(flow,dict(role=role),flow.worker)
    except store.Refused as e:
        msg=str(e)
        if scenario=="owner":assert "Owner requested stop" in msg and "discarded" in msg
        elif scenario=="stalled":assert "not confirmed" in msg and "60-minute" in msg
        else:assert scenario in ("lastpoll","exact","expire") and "60-minute" in msg and "discarded" in msg,(scenario,msg)
    else:
        assert scenario in ("quick","full","extended") and result=="completed"
    assert not flow.service.launches
    if scenario=="stalled":
        assert flow.rec["denied"] and "packet" not in flow.rec and len(flow.stops)==1
    else:assert not flow.service.children and flow.s["active"]["terminal"]
    if scenario=="expire":assert flow.stops==[(3600,"Worker reached the 60-minute limit")]
    elif scenario=="owner":assert flow.stops==[(0.0,"Owner requested stop")]
    elif scenario!="stalled":assert not flow.stops
    return flow.worker["host"]

def main():
    assert bridge.DEADLINE==3600 and store.WORKER_LIMIT_MINUTES==60
    assert bridge.STEER_SECONDS==10 and bridge.EXTEND_SECONDS==80
    assert bridge.STOP_GRACE==75
    with tempfile.TemporaryDirectory(prefix="fb-clock-") as d:
        with patch.dict(os.environ,HOME=str(Path(d).resolve())):
            home=Path.home()/".hermes";home.mkdir()
            assert store.Store(home).snapshot("client")["workerLimitMinutes"]==60
    clock=Timeline()
    ids=set()
    with patch.object(bridge,"time",clock),patch.object(bridge,"now",clock.now):
        for role in roles.LABELS:
            for scenario in ("quick","full","extended","expire","lastpoll","exact","owner","stalled"):
                ident=exercise(clock,role,scenario)
                assert ident not in ids
                ids.add(ident)
    assert len(ids)==72
    print("PASS · nine roles, 72 virtual assignments with independent clocks, early finish and steering")
    print("PASS · passed 15 and 30 minutes, finished at 59:59, exact and late replies rejected, owner stop and unconfirmed stop protected")
if __name__=="__main__":main()
