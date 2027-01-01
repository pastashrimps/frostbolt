"""Exercise model-side formatting with the real Hermes types. Never grant or execute an extra tool."""
import json,os,sys,tempfile,threading,copy
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

def run():
    from frostbolt import roles
    from frostbolt.bridge import Bridge
    bridge=Bridge(SimpleNamespace(subagent_lifecycle=None))
    args=dict(op="details",offset=82)
    only=dict(name="frostbolt_brief",arguments=args)
    wrapper=json.dumps({"calls":[only]})
    original=[dict(role="user",content="Literal tool_call in user message"),
        dict(role="assistant",tool_calls=[dict(id="k1",type="function",function=dict(name="tool_call",arguments=wrapper))]),
        dict(role="tool",name="tool_call",content="packet-one",tool_call_id="k1"),
        dict(role="assistant",tool_calls=[dict(id="k2",type="function",function=dict(name="frostbolt_brief",arguments="{}"))]),
        dict(role="tool",content="next-part",tool_call_id="k2")]
    initial=copy.deepcopy(original)
    sent=roles.worker_history(original)
    assert original==initial and sent[0]==original[0] and sent[3:]==original[3:]
    first=sent[1]["tool_calls"][0]
    assert first["id"]=="k1" and first["function"]["name"]==sent[2]["name"]=="frostbolt_brief"
    assert json.loads(first["function"]["arguments"])==args and sent[2]["content"]=="packet-one"
    assert roles.worker_history(sent)==sent
    for altered in ["{}",wrapper[:-1],"[1]",'{"calls":[],"calls":[{"name":"frostbolt_brief","arguments":{}}]}',
            json.dumps(dict(calls=[only,only])),json.dumps(dict(calls=[dict(only,name="other")])),
            json.dumps(dict(calls=[dict(only,arguments=[])])),json.dumps(dict(calls=[only],extra=[])),
            json.dumps(dict(calls=[dict(only,extra=True)]))]:
        probe=copy.deepcopy(original)
        probe[1]["tool_calls"][0]["function"]["arguments"]=altered
        assert roles.worker_history(probe)==probe
    for k,v in [("name","other"),("tool_call_id","not-the-same"),("role","user")]:
        probe=copy.deepcopy(original)
        probe[2][k]=v
        assert roles.worker_history(probe)==probe
    signal=threading.Event()
    signal.set()
    record=dict(signal=signal,packet="packet-one",fetched=True,worker=dict(role="review"),io=threading.Lock(),
                outputs=["next-part"],next_page=args)
    request=dict(messages=original,tools=[],tool_choice="auto")
    out=[]
    def relay(req):
        out.append(req)
        return SimpleNamespace(choices=[])
    bridge.child_request(record,"local",relay,request)
    assert request["messages"]==initial and request["tools"]==[]
    assert out[-1]["messages"]==sent
    assert out[-1]["tool_choice"]["function"]["name"]=="frostbolt_brief"
    assert len(out[-1]["tools"])==1
    schema=out[-1]["tools"][0]["function"]["parameters"]
    assert schema["properties"]["offset"]["enum"]==[82] and schema["properties"]["op"]["enum"]==["details"]
    assert schema["required"]==["op","offset"] and not schema["additionalProperties"]
    bridge.child_request(record,"local",relay,request)
    assert "tool_choice" not in out[-1] and len(out)==2
    assert "stage" not in out[-1]["tools"][0]["function"]["parameters"]["properties"]["op"]["enum"]
    bridge.children["bound"]=record
    assert bridge.pretool(session_id="bound",tool_name="frostbolt_brief") is None
    assert bridge.pretool(session_id="bound",tool_name="tool_call")["action"]=="block"
    assert bridge.pretool(session_id="bound",tool_name="frostbolt_brief")["action"]=="block"
    assert record["denied"] and "outside" in record["reason"]
    bridge.child_request(record,"local",relay,request)
    assert len(out)==2
    blocked=dict(record,denied=False,outputs=["lost-page"])
    bridge.child_request(blocked,"local",relay,request)
    assert blocked["denied"] and len(out)==2
    print("PASS exact single tool history, immutable transcript, continued evidence, unknown and blocked tools, missing pages held")

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as d:
        os.environ.update(HOME=d,HERMES_HOME=str(Path(d)/".hermes"))
        run()
