"""An invalid direct argument can prompt a retry without weakening valid predictions."""
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from copy import deepcopy
import sys
sys.path[:0]=[str(Path(__file__).resolve().parents[i]) for i in (0,1)]
from precision_cases import FILES,GOAL,PROPS,ROWS
from frostbolt import assist,procedures,trials
v=dict(files=FILES,goal=GOAL,form="project",mode="auto",features=[],sourceOnly=False)
raw=[{k:x for k,x in c.items() if k not in ("kind","id")} for c in ROWS]
first=dict(tests=[*raw[:3],dict(raw[-1],args=[2**53,1],expect=2**53+1)],properties=PROPS,limits=["Partial."])
def retry(p=first,view=v,s=None):
    rows,issues=trials.inspect_examples(view,s or {},FILES,p)
    return assist.integer_retry(view,s or {},FILES,p,rows,issues)
assert retry()==raw[:3],trials.inspect_examples(v,{},FILES,first)
assert retry(view=dict(v,inplace=True)) is None
assert retry(view=dict(v,form="files")) is None
assert retry(view=dict(v,goal="Add two numbers")) is None
assert retry(s={"answer":"Exact"}) is None
assert retry(dict(tests=[*raw[:3],dict(raw[-1],expect=2**53+1)])) is None
assert retry(dict(tests=[*first["tests"],dict(raw[1],expect=9)])) is None
assert retry(dict(tests=[*raw[:3],dict(first["tests"][-1],call="other")])) is None
def design(additions):
    flow=SimpleNamespace(view=deepcopy(v),s={},pause_after=False,log=lambda *a:None)
    with patch.object(assist,"available",return_value=True),patch.object(assist,"prior_examples",return_value=None), \
         patch.object(assist,"consult",side_effect=[deepcopy(first),dict(tests=additions)]) as consult, \
         patch.object(trials,"freeze") as freeze,patch.object(procedures,"prepare"):
        assist.design(flow,FILES,"Two matching functions.",[])
        assert consult.call_count==2 and "unsafe integer input" in str(consult.call_args.args[2]["test_feedback"])
        return freeze.call_args.args[2]
correct=design(raw[3:])
assert correct["tests"]==raw and correct["properties"]==PROPS
assert "outside the safe integer" in correct["limits"][0] and "Partial." in correct["limits"]
rows,issues=trials.inspect_examples(v,{},FILES,correct)
assert not issues and len(rows)==4
rules,_=trials.designer_rules(v,FILES,GOAL,ROWS,correct,share=True)
assert len(rules)==2
for bad in [[],[raw[0]],[dict(raw[0],expect=0)], [dict(raw[3],args=[2**54,1])]]:
    result=design(bad)
    assert first["tests"][-1] in result["tests"]
    assert trials.inspect_examples(v,{},FILES,result)[1]
print("PASS · rejected integer input retried once, distinct examples retained, two rules validated, conflicts visible")

# A pre-build revision must regenerate any host-owned return marker and precision
# witnesses from the validated rules. A designer can never assert the marker.
from tempfile import TemporaryDirectory
from hashlib import sha256
with TemporaryDirectory() as d:
    view=dict(v,id="fresh",kind="change",inplace=False,autopilot=True,round=1,targets=FILES,
              proof=[],trialDrafts=[],plans=[],reports=[],excluded={})
    private=dict(review=str(Path(d).resolve()),newFiles=FILES,bindings=[],
                 stamp={k:sha256(b"\n").hexdigest() for k in FILES})
    flow=SimpleNamespace(view=view,s=private,log=lambda *args:None)
    trials.freeze(flow,FILES,correct,"Test designer")
    suite=trials.verify(view,private)
    assert len(suite["obligations"])==2 and all(r.get("precision_examples") for r in suite["obligations"]),suite["limits"]
    assert sum(bool(c.get("integer_return")) for c in suite["cases"])>=2
    saved=view.pop("testSuite")
    view.update(round=2,plans=[dict(blocked=True,goal=GOAL,testSuite=saved)])
    private.update(reviewFeedback="Please add another case",priorTestPlan=private.pop("suite"))
    old=assist.prior_examples(view,private,FILES)
    assert old and old["tests"]==raw and not any('integer_return' in item for item in old["tests"])
    assert assist.prior_examples(view,dict(private,answer="Changed terms"),FILES) is None
    assert assist.prior_examples(dict(view,trialDrafts=[True]),private,FILES) is None
    assert trials.inspect_examples(view,private,FILES,dict(tests=[dict(raw[2],integer_return=True)]))[1]
    nxt=assist.extend_examples(view,private,FILES,old,dict(extend_prior=True,tests=[dict(raw[2],args=[8,9],expect=17)]))
    trials.freeze(flow,FILES,nxt,"Test designer",previous_rules=suite["obligations"])
    assist.confirm_extension(flow)
    assert all(c.get("integer_return") for c in view["testSuite"]["cases"] if c["kind"]=="js")
print("PASS · verified pre-build revision preserved prior calls and rules, then regenerated integer returns")
