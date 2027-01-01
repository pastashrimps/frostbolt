"""Small explicit JSON/CSV fixtures, complete ordered reads and calibration."""
from pathlib import Path
import copy,json,sys,tempfile
from types import SimpleNamespace
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from frostbolt import procedures,requirements,trials,procedure_runtime as runtime

JSON='In config/palette.json store exactly the JSON object {"n":[1,true,null],"a/b":{"x~y":2}}.'
CSV='In list.csv use header “name,color” then three rows “oak,green”, “elm,brown”, “ash,red” in that order.'
FILES=['config/palette.json','list.csv']
VALUE={"n":[1,True,None],"a/b":{"x~y":2}}
MATRIX=[["name","color"],["oak","green"],["elm","brown"],["ash","red"]]
GOOD={FILES[0]:'{\n "a/b":{"x~y":2}, "n":[1,true,null]}',
      FILES[1]:'"name",color\r\noak,green\r\n"elm",brown\r\nash,red\r\n'}
RAW=[dict(file=FILES[0],basis=FILES[0],pointer="/a~1b/x~0y",expect=2),
     dict(file=FILES[0],basis=FILES[0],pointer="/n/1",expect=True),
     dict(file=FILES[1],basis=FILES[1],row=0,column="name",expect="oak"),
     dict(file=FILES[1],basis=FILES[1],row=1,column="color",expect="brown")]


def plan(goal,items,files=FILES,grow=True):
    rows=[dict(trials.validate(r,goal,set(files),files),id="case-"+str(i)) for i,r in enumerate(items,1)]
    originals=copy.deepcopy(rows)
    links,_,gaps=requirements.freeze(goal,files,rows,[],permit_growth=grow)
    assert rows[:len(items)]==originals
    assert all(c.get("derived") and c["basis"] in goal for c in rows[len(items):])
    return rows,links,gaps


def planning():
    goal=JSON+"\n"+CSV
    rows,links,gaps=plan(goal,RAW)
    assert not gaps and len(rows)==6
    assert rows[-2]["pointer"]=="" and rows[-2]["expect"]==VALUE
    assert rows[-1]["op"]=="records" and rows[-1]["expect"]==MATRIX
    assert "CSV header" in trials.label(rows[-1])
    assert [q["ids"] for q in links]==[["case-5"],["case-6"]]
    assert [q["cases"][-1] for q in procedures.citations(goal,rows,[],links)]==["case-5","case-6"]
    assert len(plan(goal,RAW,grow=False)[0])==len(RAW)
    for only in [RAW[:2],RAW[2:]]:
        partial,_,_=plan(goal,only)
        assert len(partial)==3 and partial[-1]["file"]==only[0]["file"]
    whole=dict(RAW[0],pointer="",expect=VALUE)
    reused,lp,_=plan(JSON,[whole])
    assert len(reused)==1 and lp[0]["ids"]==["case-1"]
    array=JSON.split("object")[0]+'array [3,false].'
    assert plan(array,[dict(RAW[1],pointer="/0",expect=3)])[0][-1]["expect"]==[3,False]
    ascii_csv=CSV.replace("“",'"').replace("”",'"').replace("three rows","3 data rows").replace('", "ash','", and "ash')
    assert plan(ascii_csv,RAW[2:])[0][-1]["expect"]==MATRIX
    for case in (dict(RAW[1],expect=1),dict(RAW[1],pointer="/n/0",expect=1.0),dict(whole,expect={}),
                 dict(RAW[3],row=9),dict(RAW[3],column="colour"),dict(RAW[3],expect="green")):
        unchanged,refs,limits=plan(goal,[case])
        assert len(unchanged)==1 and not refs and any("conflicting" in s for s in limits)
    for s in [JSON.replace("exactly ",""), JSON.replace("store","do not store"), JSON+" "+JSON,
              JSON.replace("null","NaN"), JSON.replace("null","1e400"), JSON.replace("null","1.2"),
              JSON.replace("null","9007199254740992"), JSON.replace("null","[[[[[[[[2]]]]]]]]"),
              JSON.replace('{"n"', '{"n":3,"n"'), JSON.replace("object","array"),
              JSON+" Extra keys are permitted.", "For example. "+JSON,"Optional.\n"+JSON,
              "Only for staging:\n"+JSON,
              JSON.replace('null','"sk-'+'X'*31+'"')]:
        assert len(plan(s,RAW[:2])[0])==2,s
    for s in [CSV.replace("in that order","in any order"),CSV.replace("three","two"),
              CSV.replace("name,color","name,Name"),CSV.replace("oak,green","oak,green,fine"),
              CSV.replace("oak,green","oak, green"),CSV.replace("use header","may use header"),
              CSV.replace("oak,green","oak,"),CSV.replace("ash,red","ash,=12"),
              CSV.replace("“","'"),CSV+" Additional rows are allowed.",CSV+" "+CSV]:
        assert len(plan(s,RAW[2:])[0])==2,s
    other=dict(RAW[1],file="@targets")
    assert len(plan(JSON,[other],FILES[:1])[0])==1
    for attempt in (dict(RAW[2],op="records",expect=MATRIX),dict(file=FILES[1],basis=FILES[1],op="records",expect=MATRIX)):
        try:trials.validate(attempt,goal,set(FILES),FILES)
        except trials.Refused:pass
        else:raise AssertionError("A proposed table operation bypassed the cell-only policy.")
    names=["q"+str(i)+".json" for i in range(32)]
    text="\n".join("In "+p+' write exactly JSON object {"x":1}.' for p in names)
    filled,lk,gaps=plan(text,[dict(file=p,basis=p,pointer="/x",expect=1) for p in names],names)
    assert len(filled)==56 and len(lk)==24 and any("budget" in s for s in gaps)
    print("PASS · explicit complete files, matching pointers, ambiguity, conflicts, host-only checks and unchanged budget")
    return rows


def sealed():
    with tempfile.TemporaryDirectory() as d:
        def freeze(tests,origin="Test designer"):
            v=dict(goal=JSON+"\n"+CSV,files=FILES,targets=FILES,id="f"*24,sourceOnly=False,
                   round=1,proof=[],kind="change",form="project")
            flow=SimpleNamespace(view=v,s=dict(review=str(Path(d).resolve())),log=lambda *a:None)
            trials.freeze(flow,FILES,dict(tests=tests),origin)
            return flow,trials.verify(v,flow.s)
        flow,suite=freeze(RAW)
        assert len(suite["cases"])==6 and len(suite["references"])==2
        assert len(freeze(RAW,"Planner")[1]["cases"])==4
        _,ambiguous=freeze([*RAW,dict(RAW[0],expect=98)])
        assert not any(c.get("derived") for c in ambiguous["cases"])
        assert any("Conflicting expectations" in s for s in ambiguous["limits"])
        flow.view["testSuite"]["cases"][-1]["expect"].pop()
        try:trials.verify(flow.view,flow.s)
        except trials.Refused:pass
        else:raise AssertionError("A changed document expectation passed the frozen suite check.")
    print("PASS · sealed planner provenance, conflicting submissions and altered expectations")


def measurement(rows):
    run=runtime.runner
    def observe(src):
        report=run.verify(dict(kit=str(ROOT/"frostbolt/engine"),cases=rows,files=src,
                               suite=trials.digest(rows),manifest=trials.digest(src)))
        assert len(report["controls"])==2
        assert all(c["outcome"]=="TESTED" and len({a["id"] for a in c["attempts"]})==2 for c in report["controls"])
        return [c["status"] for c in report["checks"]]
    assert observe(GOOD)==["TESTED"]*6
    for body in [json.dumps(dict(VALUE,extra=9)),json.dumps(dict(VALUE,n=[1.0,True,None])),
                 json.dumps(dict(VALUE,n=[1,True])),json.dumps(dict(VALUE,n=[None,True,1]))]:
        scores=observe({**GOOD,FILES[0]:body})
        assert scores==["TESTED"]*4+["VIOLATION","TESTED"],scores
    for body in ["color,name\ngreen,oak\nbrown,elm\nred,ash",GOOD[FILES[1]]+"ash,red\n",
                 "name,color\noak,green\nelm,brown",GOOD[FILES[1]].replace("green","blue"),
                 "name,color\noak,green\nelm,brown\nash,blue"]:
        scores=observe({**GOOD,FILES[1]:body})
        assert scores==["TESTED"]*5+["VIOLATION"],scores
    assert observe({**GOOD,FILES[0]:'{"n":1,"n":[1,true,null],"a/b":{"x~y":2}}'})[-2]=="VIOLATION"
    for body in ["a,a\nx,y", "a,b\nx", 'a,b\n"unfinished', "a,b\n"+"x,y\n"*80,"A"*51000]:
        assert "gap" in run.read_data(rows[-1],{FILES[1]:body})
    print("PASS · two calibrated reads detect extra keys, numeric types, changed arrays, reordered headers, missed cells and row counts")


def procedure(rows):
    cases,examples,faults,fixtures=procedures.compile_cases(rows)
    assert fixtures["regression"]["case-6"]==MATRIX+[MATRIX[-1]]
    with tempfile.TemporaryDirectory() as d:
        root=Path(d).resolve()
        for name,body in GOOD.items():
            target=root/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(body.encode())
        (root/"fixtures.json").write_text(json.dumps(fixtures))
        recipe=dict(root=str(root),sources=FILES,webTargets=[],cases=cases)
        expected={x["id"]:x["expected"] for x in examples}
        original=runtime.HERE
        try:
            runtime.HERE=root
            for _ in range(2):
                assert runtime.exercise(recipe,"reference",{})==expected
                assert runtime.exercise(recipe,"regression",{})==faults
                assert runtime.exercise(recipe,"native",{})==dict.fromkeys(expected,True)
                assert runtime.exercise(recipe,"subject",{})==expected
        finally:runtime.HERE=original
    print("PASS · procedure controls, native checks and complete subject agree in two isolated reads")


if __name__=="__main__":
    rows=planning()
    sealed()
    measurement(rows)
    procedure(rows)
