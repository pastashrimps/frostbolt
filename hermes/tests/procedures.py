"""Full private procedures. Real upstream registration, controls, replay and drift checks."""
from pathlib import Path
import os, sys, json, tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from generated import Tester, GOAL, RIGHT, WRONG, CASES
from exercise import Flow,Store,Refused
from frostbolt import trials,procedures,project

GO="Keep a responsive list with a keyboard input. Save a trimmed title on Enter. Reject blank input. Allow duplicate titles. Only enable Clear after adding. Persist the list on reload."
START='''<!doctype html><html><head><title>Titles</title></head>
<body><label for="title">Title</label><input id="title">
<button id="clear" disabled>Clear</button><ol id="list"></ol>
<script>
let names=JSON.parse(localStorage.getItem("names")||"[]");
function render(){
  const list=document.querySelector("ol");
  list.replaceChildren();
  for(const n of names){
    const item=document.createElement("li");
    item.textContent=n; list.append(item);
  }
  document.querySelector("#clear").disabled=names.length===0;
  localStorage.setItem("names",JSON.stringify(names));
}
document.querySelector("input").onkeydown=e=>{
  if(e.key!=="Enter")return;
  if(e.target.value.trim())names.push(e.target.value.trim());
  e.target.value="";
  render();
};
document.querySelector("#clear").onclick=()=>{names=[];render()};
render();
</script></body></html>'''
ADD=[["fill","#title","  Elm "],["press","#title","Enter"]]
TESTS=[dict(basis=anchor,file="index.html",steps=steps,check=check,expect=value)
    for anchor,steps,check,value in [
        ("trimmed title",ADD,["rawText","li"],"Elm"),
        ("blank input",[["fill","#title","   "],["press","#title","Enter"]],["count","li"],0),
        ("duplicate titles",ADD+ADD,["count","li"],2),
        ("after adding",[],["disabled","#clear"],True),
        ("after adding",ADD,["disabled","#clear"],False),
        ("Persist",ADD+[["reload"]],["text","li"],"Elm"),
        ("responsive",[["viewport",320,686],*ADD],["fits","body"],True),
        ("keyboard",ADD,["focused","#title"],True),
        ("after adding",ADD+[["click","@Clear"]],["count","li"],0),
        ("Persist",ADD+[["reload"]],["contains","#list"],"El")]]


class Reader(Tester):
    """A deterministic worker that retrieves the entire paged test plan."""
    def run(self, flow, assignment, worker):
        if worker["role"] not in ("design","review","correct","repair"):return super().run(flow,assignment,worker)
        ready=flow.ready
        def inspect(job, packet):
            data=ready(job, packet)
            if data.get("details_available"):
                cursor={"op":"details"}
                while cursor:
                    cursor=flow.access.call(cursor)["continue_with"]
            assert not flow.access.missing("test_examples","verification_procedure","generated_results")
            if worker["role"]=="repair":
                for name in sorted(flow.access.allowed):
                    offset=0
                    while offset is not None:
                        page=flow.access.call(dict(op="read",path=name,offset=offset))
                        offset=page["next"]
                    assert name in flow.access.seen
            return data
        flow.ready=inspect
        try:return super().run(flow,assignment,worker)
        finally:flow.ready=ready


def main(home):
    h=home/".hermes"
    h.mkdir()
    db=Store(h)
    f=Reader()
    def send(session,cmd,phase):
        result=Flow(h,session,f).command(cmd)
        v,s=db.load(session)
        assert v and v["phase"]==phase and not v.get("attention") and "Frostbolt paused" not in result,(
            v and v["phase"],v and v.get("attention"),result[:880])
        return v,s
    def stop(session,v):
        send(session,"stop "+v["code"],"closed")
    for invalid in ([["reload","url"]],[["reload","data:"]],[["viewport",True,400]],
                    [["viewport",5000,800]],[["viewport",390,820.5]],[["open","file.js"]]):
        try:trials.validate(dict(TESTS[0],steps=invalid),GO,{"index.html"},[])
        except Refused:pass
        else:raise AssertionError(invalid)
    def inspect(entries):
        return trials.inspect_examples(dict(goal=GOAL,files=["main.py"]),{},["main.py"],dict(tests=entries))
    cases=[dict(CASES[0],args=[x],expect=x) for x in range(1,trials.LIMIT+2)]
    rows,issues=inspect([{},*cases[:12],*cases[:12],cases[12]])
    assert len(rows)==13 and rows[-1]["args"]==[13] and issues
    rows,issues=inspect([*cases,dict(cases[0],expect=404)])
    assert len(rows)==trials.LIMIT and all(r["args"]!=[1] for r in rows) and "Conflicting" in issues[0]
    rows,issues=inspect(cases)
    assert len(rows)==trials.LIMIT and "budget" in issues[0]
    single=dict(TESTS[0],kind="web",steps=[["fill","#title","  Elm "],["click","@Add"]])
    rows,derived=trials.complete_journeys(GO,"Use Add.",[single])
    assert len(derived)==2 and rows[1]["check"]==["fits","body"] and rows[2]["expect"]=="Elm"
    assert rows[2]["steps"][-1]==["press","@Add","Enter"]
    assert trials.complete_journeys("Do not add keyboard or responsive checks.","",[single])==([single],[])
    assert len(trials.complete_journeys(GO,"Use Add.",rows)[0])==3
    print("PASS · complete proposal, bounded distinct cases, conflicts across retries and grounded narrow and keyboard checks",flush=True)
    f.answers.update(research=dict(plan="Record a list of titles using the named controls.",markers=["Clear"]),
        tests=dict(tests=TESTS,limits=[]),build=START)
    v,s=send("mobile","autopilot web "+GO,"decision")
    assert v["procedure"]["mode"]=="generated" and v["testSuite"]["cases"][5]["steps"][-1]==["reload"]
    rep=v["reports"][-1]
    print("browser",rep["features"],rep["examples"]["outcome"],v["procedure"]["limits"],flush=True)
    assert v["result"]["outcome"]=="TESTED" and v["result"]["overall"]=="clean"
    assert rep["features"][0]["native"]["passed"]==len(TESTS) and rep["features"][0]["controls"]=="TESTED"
    assert "accept" in v["choices"] and not rep["incomplete"]
    assert rep["features"][0]["run"] in Flow(h,"mobile",f).command("procedure")
    v,s=send("mobile","accept "+v["code"],"closed")
    assert sorted(p.name for p in Path(v["exported"]).iterdir())==["index.html"]
    print("PASS · state, duplicates, keyboard, reload, disabled controls and phone width, clean acceptance and no test scaffolding exported",flush=True)
    f.answers.update(build=START.replace('localStorage.setItem("names",JSON.stringify(names));',''),
        repair=START)
    v,s=send("lost","autopilot web "+GO+"\nRepairs: manual","decision")
    failed=v["reports"][0]["features"][0]
    assert failed["outcome"]=="VIOLATION" and (failed.get("witness_id") or failed["witness"]["id"])=="case-6" and "accept" not in v["choices"],failed
    assert "disappeared" in v["proof"][-1]["examples"]["checks"][5]["reason"]
    v,s=send("lost","repair "+v["code"]+" "+v["witness"],"decision")
    assert v["result"]["outcome"]=="TESTED" and v["reports"][-1]["features"][0]["run"]!=failed["run"]
    assert v["reports"][0]["features"][0]["outcome"]=="VIOLATION" and "repair" not in v["choices"]
    stop("lost",v)
    print("PASS · lost state produces a witness. One approved repair flows to a fresh clean review",flush=True)
    f=Reader()
    f.answers.update(tests=dict(tests=CASES,limits=[]),build=RIGHT)
    v,s=send("revised","start python "+GOAL,"approval")
    initial=v["feature"]
    assert initial and v["procedure"]["generated"]==[initial]
    v,s=send("revised","revise "+v["code"]+" "+GOAL+" Keep it synchronous.","approval")
    assert v["feature"]!=initial and len(s["bindings"])==len(v["features"])==1
    assert v["procedure"]["round"]==2 and initial not in v["procedure"]["generated"]
    v,s=send("revised","approve "+v["code"],"decision")
    assert v["result"]["outcome"]=="TESTED" and v["reports"][-1]["features"][0]["feature"]==v["feature"]
    state=db.load("revised")
    verb="accept-gaps" if "accept-gaps" in v["choices"] else "accept"
    assert verb in v["choices"],v["choices"]
    v["procedure"]["summary"]="changed"
    db.save("revised",v,s)
    refused=Flow(h,"revised",f).command(verb+" "+v["code"])
    assert "procedure changed" in refused,refused[:420]
    db.save("revised",*state)
    v,s=db.load("revised")
    v["reports"][-1]["features"][0]["native"]["passed"]+=1
    db.save("revised",v,s)
    refused=Flow(h,"revised",f).command(verb+" "+v["code"])
    assert "feature evidence changed" in refused,refused[:420]
    db.save("revised",*state)
    folder=Path(s["path"])/s["procedureFolder"]
    path=folder/"checks.py"
    path.write_text(path.read_text()+"\n")
    blocked=Flow(h,"revised",f).command(verb+" "+v["code"])
    current=db.load("revised")[0]
    assert "Accepted" not in blocked and not current.get("exported") and current["phase"]!="closed",blocked[:400]
    print("PASS · fresh procedure on revision, changed procedure summary and changed launcher denied",flush=True)


if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-procedures-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        main(Path.home())
