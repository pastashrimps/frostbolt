"""One private suite across tools, 121 data files, and isolated evidence for an original."""
from pathlib import Path
from hashlib import sha256
import json,os,sys,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from procedures import Reader
from generated import GOAL,CASES,RIGHT,WRONG
from exercise import Flow,Store


def run(home):
    h=home/".hermes"
    h.mkdir()
    db=Store(h)
    f=Reader()
    def send(name,command,phase):
        reply=Flow(h,name,f).command(command)
        v,s=db.load(name)
        assert v and v["phase"]==phase and not v["attention"] and "Frostbolt paused" not in reply,(name,v and v.get("phase"),reply[:1000])
        return v,s
    def end(name,v):
        return send(name,"stop "+v["code"],"closed")
    base=home/"Documents"
    target=base/"Workspace"
    target.mkdir(parents=True)
    (target/"main.py").write_text(RIGHT)
    (target/".env").write_text("DO_NOT_COPY=dummy")
    files={n.name:n.read_bytes() for n in target.iterdir()}
    f.answers.update(tests=dict(tests=CASES,limits=[]))
    for label,body,outcome in [("snapshot",RIGHT,"TESTED"),("regression",WRONG,"VIOLATION")]:
        (target/"main.py").write_text(body)
        v,s=send(label,"qa "+GOAL+"\nWorkspace: "+str(target),"decision")
        assert v["procedure"]["mode"]=="snapshot" and v["result"]["outcome"]=="UNTESTED"
        assert not v["features"] and s["receipts"]=={} and not s["bindings"]
        rec=v["reports"][-1]["features"][0]
        assert rec["snapshot"] and rec["outcome"]==outcome and "repair" not in v["choices"] and "accept" not in v["choices"],rec
        assert "Snapshot · " in Flow(h,label,f).command("procedure")
        prior=rec["run"]
        key=sha256(os.fsencode(target)).hexdigest()
        for kind in ("approvals","procedures","profiles"):
            assert not (db.root/"kit/iceblock"/kind/key).exists()
        copy=Path(s["copyAudit"]["root"])
        assert not (copy/".env").exists() and (copy/"main.py").read_text()==body and not copy.is_relative_to(target)
        if label=="snapshot":
            (copy/"main.py").write_text(WRONG)
            assert "verification snapshot changed" in Flow(h,label,f).command("accept-gaps "+v["code"])
            v,s=send(label,"retest "+v["code"],"decision")
            assert v["reports"][-1]["features"][0]["run"]!=prior and s["copyAudit"]["root"]!=str(copy)
            send(label,"accept-gaps "+v["code"],"closed")
        else:end(label,v)
        assert {p.name:p.read_bytes() for p in target.iterdir()}=={**files,"main.py":body.encode()}
    print("PASS · snapshot, failure, stale-copy refusal and fresh retest, no registration or changes in the original",flush=True)

    target=base/"Tools"
    target.mkdir()
    data={"inc.py":"def inc(x): return x+1\n","inc.js":"function inc(x){return x+1;}",
          "inc.ts":"function inc(x:number):number{return x+1;}",
          "states.json":'{"values":[false,3]}',"names.jsonl":'{"name":"Clay"}\n{"name":"Blue"}',
          "prefs.toml":'[app]\nmode = "dark"\n',
          "colors.tsv":"id\tname\n17\tBlue\n","rows.csv":'code,name\n6,"Clay, Blue"\n',"README.md":"# Review\nCheck each handoff."}
    for name,body in data.items():(target/name).write_text(body)
    tests=[dict(file=n,call="inc",args=[i],expect=i+1) for n in ["inc.py","inc.js","inc.ts"] for i in [-2,3]]
    tests.extend([dict(file="states.json",pointer="/values/0",expect=False),dict(file="names.jsonl",pointer="/1/name",expect="Blue"),
        dict(file="prefs.toml",pointer="/app/mode",expect="dark"),dict(file="colors.tsv",row=0,column="name",expect="Blue"),
        dict(file="rows.csv",row=0,column="name",expect="Clay, Blue"),dict(file="README.md",heading="Review")])
    f.answers["tests"]=dict(tests=[dict(t,basis="Check the interfaces") for t in tests],limits=[])
    v,s=send("types","qa Check the interfaces against the data and increment functions.\nCopy from: "+str(target),"decision")
    rec=v["reports"][-1]["features"][0]
    print("Types",rec,v["testSuite"]["limits"],flush=True)
    assert v["result"]["outcome"]=="TESTED" and rec["coverage"]==dict(required=12,observed=12,replays=2) and rec["native"]["passed"]==12
    end("types",v)
    print("PASS · three isolated function languages, JSON, JSONL, TOML, CSV, TSV and Markdown in one sealed procedure",flush=True)
    f.answers.update(research=dict(plan="Generate each status field.",markers=["Pending"]),
        tests=dict(tests=[dict(file="@targets",basis="Pending",pointer="/status",expect="Pending")],limits=[]))
    items=["items/r"+str(i)+".json" for i in range(121)]
    f.answers["build"]=dict(files={n:'{"status":"Pending"}' for n in items})
    v,s=send("many","autopilot Generate 121 data files with status Pending.\nFiles: "+", ".join(items),"decision")
    assert len(v["features"])==2 and v["procedure"]["examples"]==121 and v["result"]["outcome"]=="TESTED",v.get("result")
    assert sum(x["coverage"]["observed"] for x in v["reports"][-1]["features"])==121
    end("many",v)
    print("PASS · 121 file targets, two genuine upstream profiles and independent complete records for both",flush=True)


if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-types-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        run(Path.home())
