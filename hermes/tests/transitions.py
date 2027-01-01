"""An unlocked control must not complete the transition or forget the unlocked state."""
from pathlib import Path
import os,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from procedures import Reader
from exercise import Flow,Store

GOAL="Create starts a Draft. Allow Publish only after Check, then clicking Publish shows Posted. Persist item states on reload."
ADD=[["click","@Create"]]
UNLOCK=ADD+[["click","@Check"]]
FINISH=UNLOCK+[["click","@Publish"]]
CASES=[dict(file="index.html",basis=basis,steps=steps,check=check,expect=expected)
    for basis,steps,check,expected in [
        ("starts a Draft",ADD,["text","#status"],"Draft"),
        ("only after Check",ADD,["disabled","#publish"],True),
        ("only after Check",UNLOCK,["disabled","#publish"],False),
        ("clicking Publish shows Posted",FINISH,["text","#status"],"Posted"),
        ("Persist item states",FINISH+[["reload"]],["text","#status"],"Posted")]]
RIGHT="""<!doctype html><html><head><title>Publish</title></head><body>
<button id="create">Create</button><button id="check">Check</button><button id="publish">Publish</button>
<p id="status"></p><script>
const get=id=>document.getElementById(id);
function paint(state) {
  get("status").textContent=state;
  get("publish").disabled=state==="Draft";
  localStorage.setItem("item",state);
}
get("create").onclick=()=>paint("Draft");
get("check").onclick=()=>paint("Ready");
get("publish").onclick=()=>paint("Posted");
paint(localStorage.getItem("item")||"Draft");
</script></body></html>"""
def run(home):
    h=home/".hermes"
    h.mkdir()
    db=Store(h)
    f=Reader()
    f.answers.update(research=dict(plan="Use Create, Check, then Publish with a disabled Publish until Check.",markers=["Publish"]),
                     tests=dict(tests=CASES,limits=[]),build=RIGHT.replace('paint("Ready")','paint("Posted")'),
                     correct=dict(files={"index.html":RIGHT}))
    first=Flow(h,"unlock",f).command("autopilot web "+GOAL)
    v,s=db.load("unlock")
    assert v and v["phase"]=="decision" and not v["attention"],(v and v["phase"],first[:600])
    rows=v["testSuite"]["cases"]
    assert len(rows)==8 and rows[-1]["check"]==["disabled","#publish"] and rows[-1]["steps"]==UNLOCK+[["reload"]]
    changes=[n for n in rows if n.get("excludeText")]
    assert len(changes)==2 and all(n["excludeText"]=="Posted" for n in changes)
    assert v["trialDrafts"][0]["examples"]["failed"]==[n["id"] for n in changes]
    assert v["reports"][-1]["examples"]["passed"]==8
    receipt=v["reports"][-1]["features"][0]
    assert receipt["outcome"]=="TESTED" and receipt["controls"]=="TESTED" and receipt["coverage"]["observed"]==8,receipt
    assert Path(v["project"],"index.html").read_text().strip()==RIGHT.strip()
    print("PASS · immediate and restored premature completion detected, distinct valid intermediate label accepted and full procedure replayed.")
if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="gate-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        run(Path.home())
