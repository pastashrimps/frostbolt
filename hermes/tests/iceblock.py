"""A real mapped feature, with Frostbolt's own isolated synthetic CSV registry. No user approvals."""
from pathlib import Path
import os,sys,tempfile,json
sys.path.insert(0,str(Path(__file__).resolve().parent))
from exercise import Fixture, Flow, Store
from frostbolt.kit import prepare
def main():
    home=Path.home()/".hermes";home.mkdir()
    db=Store(home)
    template=prepare(db.root)
    sys.path.insert(0,str(template/"frostbolt/lib"))
    from demo import stage
    demo=Path.home()/"Documents"/"Practice"
    demo.mkdir(parents=True)
    root,runner,ice,args,fixtures=stage(demo)
    assert root.is_relative_to(demo) and runner.is_relative_to(demo) and ice.is_relative_to(demo)
    source=root/"calculate.py"
    faulty=source.read_text()
    name,fixed=fixtures.script(fixtures.CATALOG["columns"],"alternative")
    source.write_text("print('[]')\n")
    class Practice(Flow):
        def ready(self,job,assignment):
            packet=super().ready(job,assignment)
            if assignment["role"] in ("design","review") and packet.get("details_available"):
                cursor={"op":"details"}
                while cursor:
                    cursor=self.access.call(cursor)["continue_with"]
                assert not self.access.missing("verification_procedure","test_examples","generated_results")
            return packet
        def connect(self):
            super().connect()
            # Exactly the CLI pair and registry the upstream disposable demo staged.
            self.core.kit=runner.parents[2]
    f=Fixture()
    f.answers.update(research=dict(plan="Parse a single row. Preserve quoted commas and run all five cases.",markers=["run"]),
        design=dict(review="The independent case with commas is required.",counterexample="Splitting at all commas loses quoting.",blocking=False),
        build=faulty,repair=fixed)
    def call(msg,phase):
        flow=Practice(home,"csv",f)
        result=flow.command(msg)
        v,s=db.load("csv")
        assert v and v["phase"]==phase and not v["attention"],result[:750]
        print(phase, v.get("result",{}).get("outcome"),v["choices"])
        return v
    registration,_=fixtures.execute(ice,"scope",str(root),"--feature",args[-1],"--json")
    initial="start "+registration["behavior"]+"\nWorkspace: "+str(root)+"\nFiles: calculate.py\nFeature: "+args[-1]
    (root/"styles.css").write_text("body {color: red}")
    wrong=Practice(home,"different",f).command("qa Check CSS color.\nWorkspace: "+str(root)+"\nFiles: styles.css\nFeature: "+args[-1])
    assert "does not cover every selected file" in wrong and not db.load("different")[0],wrong
    v=call(initial,"approval")
    assert v["featureScope"]["behavior"]
    v=call("approve "+v["code"],"decision")
    assert v["result"]["outcome"]=="VIOLATION" and "repair" in v["choices"] and v["witness"]
    assert "unavailable" in Practice(home,"csv",f).command("approve "+v["code"])
    v=call("repair "+v["code"]+" "+v["witness"],"decision")
    assert v["result"]["outcome"]=="TESTED" and "repair" not in v["choices"]
    assert v["reports"][0]["outcome"]["outcome"]=="VIOLATION"
    assert v["reports"][0]["feature"]["run"]!=v["reports"][-1]["feature"]["run"]
    assert len({w["host"] for w in v["workers"]})==7
    v=call("accept "+v["code"],"closed")
    over=Practice(home,"different",f).command("qa Verify multiline records and TSV export.\nWorkspace: "+str(root)+"\nFiles: calculate.py\nFeature: "+args[-1])
    other=db.load("different")[0]
    assert other["phase"]=="decision" and other["feature"] is None and "public-output" in other["result"]["claims"]
    assert "accept" not in other["choices"]
    Practice(home,"different",f).command("stop "+other["code"])
    print("PASS · genuine VIOLATION, one approved repair, different reviewer, TESTED, both reports preserved")
if __name__=="__main__":
    with tempfile.TemporaryDirectory(prefix="fb-recheck-") as d:
        os.environ["HOME"]=str(Path(d).resolve())
        main()
