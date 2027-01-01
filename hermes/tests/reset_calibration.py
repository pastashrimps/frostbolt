"""Offline Chromium controls for visible empty fields and text in generated procedures."""
from pathlib import Path
import tempfile,sys
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root),str(root/'frostbolt')]
import procedure_runtime as rt
from frostbolt import trials,procedures

def main():
    rows=[dict(kind="web",id="case-"+str(i),file="index.html",steps=[],check=[method,"#out"],expect="")
          for i,method in enumerate(("text","rawText","value"),1)]
    assert "nonzero width and height" in trials.browser_terms(dict(cases=rows),["index.html"])
    assert not trials.browser_terms(dict(cases=rows),[])
    catalog,healthy,faults,fixtures=procedures.compile_cases(rows)
    files,tests,wanted={},[],{}
    for variant,goals in [("reference",{q["id"]:q["expected"] for q in healthy}),("regression",faults)]:
        for c in catalog:
            k=c["id"]
            sample,source=rt.control(dict(c,id=variant+k),fixtures[variant][k])
            files[sample["file"]]=source
            tests.append(sample)
            wanted[sample["id"]]=goals[k]
    for label,html in [("visible",'<output style="display:block;min-height:2em" id="out"></output>'),
                       ("stale",'<output id="out">55</output>'),("collapsed",'<span id="out"></span>'),
                       ("hidden",'<output id="out" hidden>55</output>')]:
        name=label+".html"
        files[name]="<!doctype html><title>Probe</title><body>"+html
        for method in ["text","rawText"]:
            key=label+method
            tests.append(dict(id=key,file=name,steps=[],assets=[name],kind="web",check=[method,"#out"]))
            wanted[key]={"value":""} if label=="visible" else {"value":"55"} if label=="stale" else {"gap":True}
    tools=rt.runner.browser_tools()
    with tempfile.TemporaryDirectory() as t:
        env=dict(PATH="/usr/bin:/bin",HOME=t,TMPDIR=t,LANG="en_US.UTF-8",LC_ALL="en_US.UTF-8")
        a,b=[rt.runner.collect("web",tests,files,tools,env) for _ in range(2)]
        assert a==b and a["valid"]["value"]=="Quartz" and a["fault"]["value"]=="Wrong"
        for k,expect in wanted.items():
            if "gap" in expect:assert a[k].get("gap") and "value" not in a[k],k
            else:assert a[k]["value"]==expect["value"],k
    print("PASS · generated controls for empty text and values, stale output, hidden and collapsed target checks twice")

if __name__=="__main__":main()
